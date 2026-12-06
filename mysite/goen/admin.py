from django.contrib import admin
from django.shortcuts import get_object_or_404, redirect
from django.urls import path

from .models import Story, Word, WordLearned
from .services import generate_story_cover


@admin.register(Story)
class StoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'upload_date', 'has_cover')
    actions = ['generate_covers']

    @admin.display(boolean=True, description='Cover')
    def has_cover(self, obj):
        return bool(obj.cover)

    @admin.action(description='Generate cover via Gemini + Pixabay')
    def generate_covers(self, request, queryset):
        updated = 0
        for story in queryset:
            generate_story_cover(story)
            if story.cover:
                updated += 1
        self.message_user(request, f'Generated covers for {updated} of {queryset.count()} stories.')

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path(
                '<int:object_id>/generate-cover/',
                self.admin_site.admin_view(self.generate_cover_view),
                name='goen_story_generate_cover',
            ),
        ]
        return custom_urls + urls

    def generate_cover_view(self, request, object_id):
        story = get_object_or_404(Story, pk=object_id)
        generate_story_cover(story)
        self.message_user(request, f'Cover updated for "{story.name}".')
        return redirect('admin:goen_story_change', object_id)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if not obj.cover:
            generate_story_cover(obj)


admin.site.register(Word)
admin.site.register(WordLearned)
