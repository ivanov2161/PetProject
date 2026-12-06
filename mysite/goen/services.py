from datetime import datetime, timedelta
import logging
import re
from random import choice

from django.conf import settings
from django.contrib.auth.models import User
from django.db.models import QuerySet
from goen.models import Word, WordLearned, Story

logger = logging.getLogger(__name__)

LEARNED_REPEAT_THRESHOLD = 7


def get_ranking_list(users):
    """Render ranking list for Home table """
    ranking_list = {}
    for user in users:
        count = 0
        words = WordLearned.objects.filter(learn_person=user)
        amount_learning_words = words.filter(is_learned=False).count()
        amount_learned_words = words.filter(is_learned=True).count()

        for word in words:
            count += word.progress
            count += word.is_learned * 100

        ranking_list[user.username + '_points'] = count
        ranking_list[user.username + '_amount_learning_words'] = amount_learning_words
        ranking_list[user.username + '_amount_learned_words'] = amount_learned_words

    return ranking_list


def _translate_word(word: str, sentence: str) -> str:
    """Translate word to Russian using sentence context via Gemini."""
    api_key = getattr(settings, 'GEMINI_API_KEY', '')
    if not api_key:
        raise ValueError('GEMINI_API_KEY is not configured')

    from google import genai

    client = genai.Client(api_key=api_key)
    context_part = f' in the context of this sentence:\n"{sentence}"' if sentence else ''
    prompt = (
        f'Translate the English word "{word}" into Russian{context_part}.\n'
        'Return only the translated word or short phrase in lowercase, without quotes or explanations.'
    )
    response = client.models.generate_content(
        model=getattr(settings, 'GEMINI_MODEL', 'gemini-3.5-flash-lite'),
        contents=prompt,
    )
    return (response.text or '').strip().strip('"\'').lower()


def add_word_to_learn(word: str, story: Story, user: User) -> None:
    """Adds word from story to learn """

    word = _delete_symbols(word)
    if not word:
        return

    if not WordLearned.objects.filter(learn_person=user,
                                      learn_word__word_original=word).exists():
        word_obj = Word.objects.filter(word_original=word, story=story).first()
        if word_obj is None:
            sentence = _get_sentence_by_word(story.whole_text, word)
            word_obj = Word.objects.create(
                word_original=word,
                word_translate=_translate_word(word, sentence),
                word_description=sentence,
                story=story,
            )
        WordLearned.objects.create(learn_person=user, learn_word=word_obj)


def get_words_to_learn(user: User) -> QuerySet:
    """Get words for study by date and repeat count"""
    return (
        WordLearned.objects.filter(learn_person=user, next_day_learn__lte=datetime.now().date())
        .exclude(is_learned=True)
        .select_related('learn_word')
        .order_by('pk')
    )


def check_exist_words_to_learn(user: User) -> bool:
    """Check if user has words to study today"""
    return get_words_to_learn(user).exists()


def see_translate(dict_vars, words_list, word, user):
    word_learned = words_list.first()
    _decrease_word_count(word_learned)
    dict_vars['answer'] = word.word_original
    dict_vars['progress'] = word_learned.progress


def right_answer(dict_vars, words_list, word, user):
    word_learned = words_list.first()
    _increase_word_count(word_learned)
    dict_vars['out'] = _out_compliment()
    dict_vars['out_color'] = '#7bad45'
    dict_vars['answer'] = word.word_original
    dict_vars['display_btn_next'] = ''
    dict_vars['progress'] = word_learned.progress


def wrong_answer(dict_vars):
    dict_vars['out'] = _out_disappointment()
    dict_vars['out_color'] = '#d6a445'


def _decrease_word_count(word_learned: WordLearned) -> None:
    """Decrease word counter after seeing translation"""

    if word_learned.progress > 0:
        word_learned.progress -= 1
    word_learned.next_day_learn = _date_update(0)
    word_learned.save(update_fields=['progress', 'next_day_learn'])


def _increase_word_count(word_learned: WordLearned) -> None:
    """Increase word counter after right answer"""

    word_learned.progress += 1
    word_learned.next_day_learn = _date_update(word_learned.progress)
    if word_learned.progress >= LEARNED_REPEAT_THRESHOLD:
        word_learned.is_learned = True
    word_learned.save(update_fields=['progress', 'next_day_learn', 'is_learned'])


def _out_compliment() -> str:
    """Generate compliment for right answer"""

    compliment = ['RIGHT!', 'OUTSTANDING!', 'SPECTACULAR!', 'EXCELLENT!', 'MAGNIFICENT!']
    return choice(compliment)


def _out_disappointment() -> str:
    """Generate disappointment for wrong answer"""

    disappointment = ['WRONG', 'INCORRECT', 'MISTAKE', 'FALSE', '=(']
    return choice(disappointment)


def _delete_symbols(text: str) -> str:
    """Delete symbols from adding word"""

    chars = ('!@#$%^&*()1234567890":;,./?\|~`\'')
    return text.strip(chars)


def _date_update(count: int) -> datetime.date:
    """Update next day learn for word"""

    return datetime.now().date() + timedelta(days=count)


def mask_word_in_sentence(sentence: str, word: str) -> str:
    """Mask all occurrences of word in sentence regardless of letter case."""
    if not sentence or not word:
        return sentence
    return re.sub(r'\b' + re.escape(word) + r'\b', '*' * len(word), sentence, flags=re.IGNORECASE)


def _get_sentence_by_word(story: str, word: str) -> str:
    story += '.'
    escaped_word = re.escape(word)
    patterns = [
        re.compile(r"([A-Z][^.!?]*\b{}\b[^.!?]*[.!?])".format(escaped_word), re.IGNORECASE),
        re.compile(r"(\b{}\b[^.!?]*[.!?]?)".format(escaped_word), re.IGNORECASE),
    ]
    for pattern in patterns:
        match = pattern.search(story)
        if match:
            return mask_word_in_sentence(match.group(1).strip(), word)
    return 'No sentence'
