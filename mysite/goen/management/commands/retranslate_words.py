from django.core.management.base import BaseCommand

from goen.models import Word
from goen.services import _translate_word


class Command(BaseCommand):
    help = 'Retranslate existing words for a user using contextual Gemini translation.'

    def add_arguments(self, parser):
        parser.add_argument('--username', type=str, required=True, help='Username whose words to retranslate')

    def handle(self, *args, **options):
        username = options['username']
        words = Word.objects.filter(wordlearned__learn_person__username=username).distinct()
        total = words.count()
        if not total:
            self.stdout.write(self.style.WARNING(f'No words found for user "{username}".'))
            return

        updated = 0
        for word in words:
            old_translate = word.word_translate
            new_translate = _translate_word(word.word_original, word.word_description)
            if new_translate and new_translate != old_translate:
                word.word_translate = new_translate
                word.save(update_fields=['word_translate'])
                updated += 1
                self.stdout.write(f'{word.word_original}: "{old_translate}" -> "{new_translate}"')
            else:
                self.stdout.write(f'{word.word_original}: kept "{old_translate}"')

        self.stdout.write(self.style.SUCCESS(f'Done. Updated {updated} of {total} words for "{username}".'))
