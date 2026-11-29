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
        self.assertEqual(200, resp.status_code)
        self.assertTrue(WordLearned.objects.filter(pk=self.bob_wl.pk).exists())

        # Can delete own word
        resp = self.client.post(
            reverse('add_word', kwargs={'story': self.story.pk}),
            {'delete': self.alice_wl.pk},
        )
        self.assertEqual(200, resp.status_code)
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
        resp = self.client.get('/listOfStories/')
        self.assertEqual(200, resp.status_code)
        self.assertContains(resp, 'Short Story')

    def test_learning_words_post_right_answer_strips_whitespace(self):
        self.client.force_login(self.user)
        resp = self.client.post(reverse('learningWords'), {'answer': '  Hello  '})
        self.assertEqual(200, resp.status_code)
        self.alice_wl.refresh_from_db()
        self.assertEqual(1, self.alice_wl.progress)
