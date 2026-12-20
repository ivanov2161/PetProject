from datetime import datetime, timedelta
import json
import logging
import re
from random import choice
from urllib.parse import quote_plus
from urllib.request import Request, urlopen

from django.conf import settings
from django.contrib.auth.models import User
from django.core.files.base import ContentFile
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


def _search_pixabay(query: str, api_key: str):
    """Search Pixabay for a query and return ContentFile of a random matching photo, or None."""
    url = f'https://pixabay.com/api/?key={api_key}&q={quote_plus(query)}&image_type=photo&per_page=10&safesearch=true'
    req = Request(url, headers={'User-Agent': 'GoEn/1.0'})
    with urlopen(req, timeout=8) as resp:
        data = json.loads(resp.read().decode('utf-8'))

    hits = data.get('hits') or []
    if not hits:
        return None

    picked = choice(hits)
    photo_url = picked.get('webformatURL') or picked.get('previewURL')
    if not photo_url:
        return None

    img_req = Request(photo_url, headers={'User-Agent': 'GoEn/1.0'})
    with urlopen(img_req, timeout=10) as img_resp:
        return ContentFile(img_resp.read())


def generate_story_cover(story: Story) -> None:
    """Analyze story text with Gemini and fetch a matching cover photo from Pixabay."""
    pixabay_key = getattr(settings, 'PIXABAY_API_KEY', '')
    if not pixabay_key:
        return

    try:
        query = story.name
        gemini_key = getattr(settings, 'GEMINI_API_KEY', '')
        if gemini_key:
            from google import genai

            client = genai.Client(api_key=gemini_key)
            excerpt = (story.whole_text or '')[:1500]
            prompt = (
                f'Analyze this story title and excerpt and give 2 or 3 concrete visual English keywords '
                f'for a stock photo cover (for example: "kyoto japan train").\n'
                f'Title: "{story.name}"\n'
                f'Excerpt: "{excerpt}"\n'
                'Return only the search keywords in lowercase, no punctuation.'
            )
            response = client.models.generate_content(
                model=getattr(settings, 'GEMINI_MODEL', 'gemini-3.5-flash-lite'),
                contents=prompt,
            )
            visual_query = (response.text or '').strip().strip('"\'.')
            if visual_query:
                query = visual_query

        image_file = _search_pixabay(query, pixabay_key)
        if image_file is None and query != story.name:
            image_file = _search_pixabay(story.name, pixabay_key)
        if image_file is not None:
            story.cover.save(f'story_{story.pk}.jpg', image_file, save=True)
    except Exception:
        logger.warning('Story cover generation failed for "%s"', story.name, exc_info=True)


def _generate_word_image(word: str, sentence: str):
    """Fetch a stock photo for a word via Pixabay API, using Gemini visual keywords for context."""
    api_key = getattr(settings, 'PIXABAY_API_KEY', '')
    if not api_key:
        return None

    try:
        gemini_key = getattr(settings, 'GEMINI_API_KEY', '')
        if gemini_key:
            from google import genai

            client = genai.Client(api_key=gemini_key)
            context_part = f' in the context of: "{sentence}"' if sentence else ''
            prompt = (
                f'Give 1 or 2 concrete visual English nouns for a stock photo search that best represent '
                f'the word "{word}"{context_part}. Return only the search words in lowercase, no punctuation.'
            )
            response = client.models.generate_content(
                model=getattr(settings, 'GEMINI_MODEL', 'gemini-3.5-flash-lite'),
                contents=prompt,
            )
            visual_query = (response.text or '').strip().strip('"\'.')
            if visual_query:
                image_file = _search_pixabay(visual_query, api_key)
                if image_file is not None:
                    return image_file

        return _search_pixabay(word, api_key)
    except Exception:
        logger.warning('Pixabay image fetch failed for "%s"', word, exc_info=True)

    return None


def preview_word_translation(word: str, story: Story) -> tuple[str, str]:
    """Return (cleaned_word, translation) for a word in a story without saving it to learning list."""
    cleaned = _delete_symbols(word)
    if not cleaned:
        return '', ''

    sentence = _get_sentence_by_word(story.whole_text, cleaned)
    word_obj = Word.objects.filter(
        word_original=cleaned,
        story=story,
        word_description=sentence,
    ).first()
    if word_obj is not None:
        return cleaned, word_obj.word_translate

    translation = _translate_word(cleaned, sentence)
    Word.objects.create(
        word_original=cleaned,
        word_translate=translation,
        word_description=sentence,
        story=story,
    )
    return cleaned, translation


def add_word_to_learn(word: str, story: Story, user: User) -> str:
    """Adds word from story to learn and returns status: 'added', 'already_exists', or 'invalid'."""

    word = _delete_symbols(word)
    if not word:
        return 'invalid'

    sentence = _get_sentence_by_word(story.whole_text, word)
    word_obj = Word.objects.filter(
        word_original=word,
        story=story,
        word_description=sentence,
    ).first()
    if word_obj is None:
        word_obj = Word.objects.create(
            word_original=word,
            word_translate=_translate_word(word, sentence),
            word_description=sentence,
            story=story,
        )
        image_file = _generate_word_image(word, sentence)
        if image_file is not None:
            word_obj.word_image.save(f'{word}.png', image_file, save=True)

    if WordLearned.objects.filter(learn_person=user, learn_word=word_obj).exists():
        return 'already_exists'

    WordLearned.objects.create(learn_person=user, learn_word=word_obj)
    return 'added'


def is_right_answer(answer: str, word: str) -> bool:
    """Compare answer with word ignoring case, outer spaces and apostrophe style"""

    return _normalize_answer(answer) == _normalize_answer(word)


def _normalize_answer(text: str) -> str:
    return text.strip().lower().replace('’', "'").replace('‘', "'")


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

    chars = '!@#$%^&*()[]{}<>1234567890":;,./?\\|~`\'-“”„‘’‚«»‹›…–—'
    return text.strip(chars)


def _date_update(count: int) -> datetime.date:
    """Update next day learn for word"""

    return datetime.now().date() + timedelta(days=count)


def mask_word_in_sentence(sentence: str, word: str) -> str:
    """Mask all occurrences of word in sentence with a styled blank span."""
    if not sentence or not word:
        return sentence
    from django.utils.html import escape
    from django.utils.safestring import mark_safe

    pattern = re.compile(
        r'<span\s+class="masked-word"[^>]*></span>|\b' + re.escape(word) + r'\b|\*{2,}',
        flags=re.IGNORECASE,
    )
    parts = []
    last_end = 0
    for match in pattern.finditer(sentence):
        parts.append(escape(sentence[last_end:match.start()]))
        matched = match.group(0)
        if matched.lower().startswith('<span'):
            parts.append(matched)
        else:
            width_ch = max(len(matched), 2)
            parts.append(f'<span class="masked-word" style="width: {width_ch}ch;" aria-hidden="true"></span>')
        last_end = match.end()
    parts.append(escape(sentence[last_end:]))
    return mark_safe(''.join(parts))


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
