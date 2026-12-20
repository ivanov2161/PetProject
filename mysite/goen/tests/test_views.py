from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from goen.models import Story, Word, WordLearned


class ViewsSecurityAndBehaviorTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='alice', password='Password123!')
        self.other_user = User.objects.create_user(username='bob', password='Password123!')
        self.staff_user = User.objects.create_user(username='staffuser', password='Password123!', is_staff=True)
        self.story = Story.objects.create(name='Short Story', whole_text='Hello world.')
        self.word = Word.objects.create(
            word_original='hello',
            word_translate='привет',
            word_description='***** world.',
            story=self.story,
        )
        self.alice_wl = WordLearned.objects.create(learn_person=self.user, learn_word=self.word)
        self.bob_wl = WordLearned.objects.create(learn_person=self.other_user, learn_word=self.word)

    def test_home_anonymous_and_authenticated(self):
        resp = self.client.get(reverse('home'))
        self.assertEqual(200, resp.status_code)
        self.assertEqual(0, resp.context['amount'])

        self.client.force_login(self.user)
        resp = self.client.get(reverse('home'))
        self.assertEqual(200, resp.status_code)
        self.assertEqual(1, resp.context['amount'])

    def test_ranking_hidden_from_anonymous(self):
        resp = self.client.get(reverse('home'))
        self.assertNotContains(resp, 'RANKING')
        self.assertNotContains(resp, 'bob')

        self.client.force_login(self.user)
        resp = self.client.get(reverse('home'))
        self.assertContains(resp, 'RANKING')
        self.assertContains(resp, 'bob')

    @patch('goen.services._generate_word_image', return_value=None)
    @patch('goen.services._translate_word', return_value='мир')
    def test_add_word_redirects_and_shows_status_once(self, mock_translate, mock_image):
        self.client.force_login(self.user)
        url = reverse('add_word', kwargs={'story': self.story.pk})
        resp = self.client.post(url, {'add': 'world.'}, follow=True)
        self.assertRedirects(resp, url)
        self.assertContains(resp, 'world — мир')
        self.assertContains(resp, 'added to your learning list!')
        self.assertEqual('success', resp.context['status_type'])

        resp = self.client.get(url)
        self.assertNotContains(resp, 'added to your learning list!')

    @patch('goen.services._translate_word', side_effect=OSError('network down'))
    def test_translation_failure_redirects_with_error(self, mock_translate):
        self.client.force_login(self.user)
        url = reverse('add_word', kwargs={'story': self.story.pk})
        resp = self.client.post(url, {'add': 'world.'}, follow=True)
        self.assertRedirects(resp, url)
        self.assertEqual('error', resp.context['status_type'])
        self.assertFalse(Word.objects.filter(word_original='world').exists())

    def test_protected_views_require_login(self):
        for url in [
            reverse('learningWords'),
            reverse('add_word', kwargs={'story': self.story.pk}),
            '/showMyWords/',
            '/uploadStory/',
        ]:
            resp = self.client.get(url)
            self.assertEqual(302, resp.status_code, f'Expected redirect for {url}')
            self.assertIn('/login/', resp['Location'])

    def test_cannot_delete_other_users_word(self):
        self.client.force_login(self.user)
        resp = self.client.post(
            reverse('add_word', kwargs={'story': self.story.pk}),
            {'delete': self.bob_wl.pk},
        )
        self.assertRedirects(resp, reverse('add_word', kwargs={'story': self.story.pk}))
        self.assertTrue(WordLearned.objects.filter(pk=self.bob_wl.pk).exists())

        # Can delete own word
        resp = self.client.post(
            reverse('add_word', kwargs={'story': self.story.pk}),
            {'delete': self.alice_wl.pk},
        )
        self.assertRedirects(resp, reverse('add_word', kwargs={'story': self.story.pk}))
        self.assertFalse(WordLearned.objects.filter(pk=self.alice_wl.pk).exists())

    def test_show_nonexistent_story_returns_404(self):
        self.client.force_login(self.user)
        resp = self.client.get(reverse('add_word', kwargs={'story': 99999}))
        self.assertEqual(404, resp.status_code)

    def test_upload_story_requires_staff(self):
        self.client.force_login(self.user)
        resp = self.client.get('/uploadStory/')
        self.assertEqual(403, resp.status_code)

        self.client.force_login(self.staff_user)
        resp = self.client.get('/uploadStory/')
        self.assertEqual(200, resp.status_code)

    def test_list_of_stories_handles_missing_cover(self):
        self.client.force_login(self.user)
        resp = self.client.get('/listOfStories/')
        self.assertEqual(200, resp.status_code)
        self.assertContains(resp, 'Short Story')

    def test_learning_words_right_answer_advances_immediately_to_next_word(self):
        second_word = Word.objects.create(
            word_original='world',
            word_translate='мир',
            word_description='Hello *****.',
            story=self.story,
        )
        second_wl = WordLearned.objects.create(learn_person=self.user, learn_word=second_word)

        self.client.force_login(self.user)
        next_page = self.client.post(
            reverse('learningWords'),
            {'answer': '  Hello  ', 'word_learned_id': self.alice_wl.pk},
            follow=True,
        )
        self.assertRedirects(next_page, reverse('learningWords'))

        self.alice_wl.refresh_from_db()
        self.assertEqual(1, self.alice_wl.progress)

        # Redirected page shows the next word immediately plus green feedback for the previous one
        self.assertEqual(200, next_page.status_code)
        self.assertTrue(next_page.context['has_words'])
        self.assertEqual(second_word.pk, next_page.context['word'].pk)
        self.assertEqual('hello', next_page.context['last_result']['word_original'])
        self.assertEqual(1, next_page.context['dict_vars']['amount_words_today'])

        # Answer second (last) word -> moves to completion screen
        resp2 = self.client.post(
            reverse('learningWords'),
            {'answer': 'world', 'word_learned_id': second_wl.pk},
            follow=True,
        )
        self.assertEqual(200, resp2.status_code)
        self.assertFalse(resp2.context['has_words'])
        self.assertEqual('world', resp2.context['last_result']['word_original'])
        self.assertContains(resp2, 'The words are over')

    def test_learning_words_wrong_answer_stays_on_same_word(self):
        self.client.force_login(self.user)
        resp = self.client.post(
            reverse('learningWords'),
            {'answer': 'wrong', 'word_learned_id': self.alice_wl.pk},
        )
        self.assertEqual(200, resp.status_code)
        self.assertEqual('wrong', resp.context['dict_vars']['status'])
        self.assertEqual('wrong', resp.context['dict_vars']['wrong_attempt'])
        self.assertEqual(self.word.pk, resp.context['word'].pk)
        self.alice_wl.refresh_from_db()
        self.assertEqual(0, self.alice_wl.progress)

    def test_learning_words_see_translate_shows_hint_and_decreases_progress(self):
        self.alice_wl.progress = 3
        self.alice_wl.save(update_fields=['progress'])
        self.client.force_login(self.user)

        resp = self.client.post(
            reverse('learningWords'),
            {'seeTranslate': 'seeTranslate', 'word_learned_id': self.alice_wl.pk},
        )
        self.assertEqual(200, resp.status_code)
        self.assertEqual('hint', resp.context['dict_vars']['status'])
        self.assertEqual('hello', resp.context['dict_vars']['answer'])
        self.alice_wl.refresh_from_db()
        self.assertEqual(2, self.alice_wl.progress)

    def test_learning_words_stale_word_id_redirects_without_penalty(self):
        second_word = Word.objects.create(
            word_original='world',
            word_translate='мир',
            word_description='Hello *****.',
            story=self.story,
        )
        second_wl = WordLearned.objects.create(learn_person=self.user, learn_word=second_word)
        self.client.force_login(self.user)

        # Answer first word
        self.client.post(reverse('learningWords'), {'answer': 'hello', 'word_learned_id': self.alice_wl.pk})
        # Re-submitting the already answered word_learned_id should redirect cleanly without marking second word wrong
        resp = self.client.post(reverse('learningWords'), {'answer': 'hello', 'word_learned_id': self.alice_wl.pk})
        self.assertRedirects(resp, reverse('learningWords'))
        second_wl.refresh_from_db()
        self.assertEqual(0, second_wl.progress)
