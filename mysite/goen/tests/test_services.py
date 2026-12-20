from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

from django.contrib.auth.models import User
from django.test import TestCase, override_settings

from goen.models import Story, Word, WordLearned
from goen.services import (
    _delete_symbols,
    _increase_word_count,
    _translate_word,
    add_word_to_learn,
    check_exist_words_to_learn,
    get_ranking_list,
    get_words_to_learn,
    is_right_answer,
    right_answer,
    see_translate,
)


class AddWordToLearnTestCase(TestCase):
    def setUp(self):
        self.test_user = User.objects.create_user(username='TestUser')
        self.test_story = Story.objects.create(
            name='test_book',
            whole_text='test_text, test_text1',
            cover='test_cover',
        )

    @patch('goen.services._translate_word', return_value='тест')
    def test_add_word_to_learn(self, mock_translate):
        add_word_to_learn('test_text1', self.test_story, self.test_user)
        word = Word.objects.get(word_original='test_text', story=self.test_story)
        result_word_learned = WordLearned.objects.get(learn_word=word, learn_person=self.test_user)
        self.assertEqual('test_text', result_word_learned.learn_word.word_original)
        self.assertEqual('тест', result_word_learned.learn_word.word_translate)

    @patch('goen.services._translate_word')
    def test_add_empty_symbol_word_ignored(self, mock_translate):
        add_word_to_learn('!!!123', self.test_story, self.test_user)
        self.assertEqual(0, Word.objects.count())
        self.assertEqual(0, WordLearned.objects.count())
        mock_translate.assert_not_called()

    @patch('goen.services._translate_word', return_value='тест')
    def test_reuse_existing_word_without_retranslating(self, mock_translate):
        other_user = User.objects.create_user(username='OtherUser')
        add_word_to_learn('test_text', self.test_story, self.test_user)
        add_word_to_learn('test_text', self.test_story, other_user)
        self.assertEqual(1, Word.objects.count())
        self.assertEqual(2, WordLearned.objects.count())
        self.assertEqual(1, mock_translate.call_count)

    @override_settings(GEMINI_API_KEY='test-key', GEMINI_MODEL='gemini-2.5-flash')
    @patch('google.genai.Client')
    def test_translate_word_uses_gemini_with_context(self, mock_client_cls):
        mock_client = MagicMock()
        mock_client.models.generate_content.return_value = MagicMock(text=' Ночной ')
        mock_client_cls.return_value = mock_client

        result = _translate_word('overnight', 'They took an overnight train.')

        self.assertEqual('ночной', result)

    @override_settings(GEMINI_API_KEY='')
    def test_translate_word_raises_without_api_key(self):
        with self.assertRaises(ValueError):
            _translate_word('overnight', 'They took an overnight train.')


class GetWordsToLearnTestCase(TestCase):
    @patch('goen.services._translate_word', return_value='перевод')
    def test_get_words_to_learn(self, mock_translate):
        test_user = User.objects.create_user(username='TestUser')
        test_story = Story.objects.create(
            name='test_book',
            whole_text='test_first, test_second',
            cover='test_cover',
        )
        add_word_to_learn('test_first', test_story, test_user)
        add_word_to_learn('test_second', test_story, test_user)
        result = get_words_to_learn(test_user)
        self.assertEqual(2, len(result))


class CheckExistWordsToLearn(TestCase):
    def setUp(self):
        self.test_user = User.objects.create_user(username='TestUser')
        self.test_story = Story.objects.create(
            name='test_book',
            whole_text='test_first, test_second',
            cover='test_cover',
        )

    @patch('goen.services._translate_word', return_value='перевод')
    def test_get_words_to_learn_true(self, mock_translate):
        add_word_to_learn('test_first', self.test_story, self.test_user)
        add_word_to_learn('test_second', self.test_story, self.test_user)
        result = check_exist_words_to_learn(self.test_user)
        self.assertTrue(result)

    def test_get_words_to_learn_false(self):
        result = check_exist_words_to_learn(self.test_user)
        self.assertFalse(result)


class SeeTranslateTestCase(TestCase):
    @patch('goen.services._translate_word', return_value='перевод')
    def setUp(self, mock_translate):
        self.dict_vars = {'answer': '', 'progress': 0}
        self.right_result = {'answer': 'test_first', 'progress': 4}
        self.test_user = User.objects.create_user(username='TestUser')
        self.test_story = Story.objects.create(
            name='test_book',
            whole_text='test_first, test_second',
            cover='test_cover',
        )
        add_word_to_learn('test_first', self.test_story, self.test_user)
        add_word_to_learn('test_second', self.test_story, self.test_user)
        self.word = Word.objects.get(word_original='test_first')
        self.word_learned = WordLearned.objects.get(learn_word=self.word, learn_person=self.test_user)
        WordLearned.objects.filter(pk=self.word_learned.pk).update(progress=5)
        self.words_list = get_words_to_learn(self.test_user)

    def test_see_translate(self):
        see_translate(self.dict_vars, self.words_list, self.word, self.test_user)
        self.word_learned.refresh_from_db()
        self.assertEqual(4, self.word_learned.progress)
        self.assertEqual(self.right_result, self.dict_vars)


class IncreaseWordCountTestCase(TestCase):
    def setUp(self):
        self.test_user = User.objects.create_user(username='Learner')
        self.test_story = Story.objects.create(name='Story', whole_text='Hello world.')
        self.word = Word.objects.create(
            word_original='hello',
            word_translate='привет',
            word_description='***** world.',
            story=self.test_story,
        )
        self.word_learned = WordLearned.objects.create(
            learn_person=self.test_user,
            learn_word=self.word,
            progress=0,
        )

    def test_word_marked_learned_on_seventh_repeat(self):
        for expected_progress in range(1, 7):
            _increase_word_count(self.word_learned)
            self.word_learned.refresh_from_db()
            self.assertEqual(expected_progress, self.word_learned.progress)
            self.assertEqual(
                datetime.now().date() + timedelta(days=expected_progress),
                self.word_learned.next_day_learn,
            )
            self.assertFalse(self.word_learned.is_learned)

        # 7th successful repeat should mark the word as learned
        _increase_word_count(self.word_learned)
        self.word_learned.refresh_from_db()
        self.assertEqual(7, self.word_learned.progress)
        self.assertTrue(self.word_learned.is_learned)

    def test_right_answer_updates_dict_vars_and_marks_learned_at_seven(self):
        self.word_learned.progress = 6
        self.word_learned.save(update_fields=['progress'])
        words_list = get_words_to_learn(self.test_user)
        dict_vars = {'answer': '', 'out': '', 'out_color': '', 'display_btn_next': 'none', 'progress': 6}
        right_answer(dict_vars, words_list, self.word, self.test_user)
        self.word_learned.refresh_from_db()
        self.assertTrue(self.word_learned.is_learned)
        self.assertEqual(7, dict_vars['progress'])
        self.assertEqual('', dict_vars['display_btn_next'])


class RankingListTestCase(TestCase):
    def test_get_ranking_list(self):
        user = User.objects.create_user(username='RankUser')
        story = Story.objects.create(name='Story', whole_text='One two.')
        w1 = Word.objects.create(word_original='one', word_translate='один', word_description='', story=story)
        w2 = Word.objects.create(word_original='two', word_translate='два', word_description='', story=story)
        WordLearned.objects.create(learn_person=user, learn_word=w1, progress=3, is_learned=False)
        WordLearned.objects.create(learn_person=user, learn_word=w2, progress=7, is_learned=True)

        ranking = get_ranking_list([user])
        self.assertEqual(110, ranking['RankUser_points'])
        self.assertEqual(1, ranking['RankUser_amount_learning_words'])
        self.assertEqual(1, ranking['RankUser_amount_learned_words'])


class DeleteSymbolsTestCases(TestCase):
    def test_delete_numbers(self):
        result = _delete_symbols('test1')
        self.assertEqual('test', result)

    def test_delete_symbols(self):
        result = _delete_symbols('test%#$')
        self.assertEqual('test', result)

    def test_delete_typographic_symbols(self):
        for raw in ['“hello', 'hello”', '‘hello’', '«hello»', 'hello…', '—hello—', '“hello,”']:
            self.assertEqual('hello', _delete_symbols(raw))
        self.assertEqual('', _delete_symbols('—'))

    def test_keep_symbols_inside_word(self):
        self.assertEqual('don’t', _delete_symbols('“don’t”'))
        self.assertEqual('well-known', _delete_symbols('well-known,'))


class IsRightAnswerTestCase(TestCase):
    def test_ignores_case_spaces_and_apostrophe_style(self):
        self.assertTrue(is_right_answer("  Don't ", 'don’t'))
        self.assertFalse(is_right_answer('dont', 'don’t'))


class MaskWordInSentenceTestCase(TestCase):
    def test_masks_lowercase_and_capitalized_occurrences(self):
        from goen.services import _get_sentence_by_word, mask_word_in_sentence

        masked = '<span class="masked-word" style="width: 7ch;" aria-hidden="true"></span>'
        self.assertEqual(f'{masked} Emma', mask_word_in_sentence('replied Emma', 'replied'))
        self.assertEqual(f'{masked} Emma.', _get_sentence_by_word('replied Emma', 'replied'))
        self.assertEqual(f'Emma {masked} loudly.', _get_sentence_by_word('Emma Replied loudly.', 'replied'))

