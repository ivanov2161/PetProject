from django.db import migrations

STORY_NAME = 'The Planned Shutdown (B1-B2)'

# Typographic quotes on purpose: straight ones show as &quot; on the learning page
STORY_TEXT = """\
It was half past six on Monday morning when Marta’s phone rang. “We have a fault message on the HMI screen,” said Tom, the production manager of a drinks plant. “The carbonation level is too low, and the whole line has stopped. Can you come?”

Marta worked for a company that upgrades old carbonation systems. Luckily, she was already in the city, so she was on-site before eight. Tom looked tired. “This is our third breakdown this month,” he said. “Every hour of downtime costs us thousands of bottles.”

Marta started to troubleshoot the system. First, she checked the pressure. It was very low. Then she walked slowly along the pipe and listened. Near the mixer she heard a quiet hiss. “Here is your leak,” she said. “The CO2 is escaping through this old valve.”

“So the valve caused the breakdown?” asked Tom.

“Yes, but the valve is not the root cause,” Marta answered. “The real problem is maintenance. Nobody has checked this unit for two years.”

Tom opened the cupboard with the spare parts, but it was empty. He called the supplier and his face turned red. “The lead time for a new valve is six weeks!” For a moment, Marta got stuck and did not know what to say. Then she remembered that she had the same valve in her van.

By noon the line was running again. Over coffee, Tom asked how he could avoid these problems in the future.

“You don’t need a complete overhaul,” said Marta. “We can retrofit your old mixer. The upgrade needs some mechanical work, but it makes it possible to control the CO2 more precisely. It also allows you to save money by reducing waste.”

“Will it increase our production rate?” asked Tom. “The line has a capacity of forty thousand bottles per hour, but our real throughput is only thirty thousand.”

Marta looked at the line for a few minutes. “The filler is fast enough. Your bottleneck is the mixer. After the upgrade, you can raise the line speed, and every changeover will be shorter too.”

“And how long is the shutdown?”

“Two weeks, and that includes commissioning. You also get a three-year warranty.”

Tom smiled for the first time that day. “Send me a quote by Friday. But if the line stops again, you will have to live here, next to the mixer.”

Marta stopped smiling and looked at the cold, noisy hall.

“Relax,” laughed Tom. “It was just a joke.”
"""


def add_story(apps, schema_editor):
    Story = apps.get_model('goen', 'Story')
    if not Story.objects.filter(name=STORY_NAME).exists():
        Story.objects.create(name=STORY_NAME, whole_text=STORY_TEXT)


class Migration(migrations.Migration):
    """Add a story with the words from the English lessons."""

    dependencies = [
        ('goen', '0008_word_word_image'),
    ]

    operations = [
        # Nothing on reverse: deleting the story would also delete users' words
        migrations.RunPython(add_story, migrations.RunPython.noop),
    ]
