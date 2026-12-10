from django.conf.urls.static import static
from django.urls import path, re_path
from django.views.static import serve
from goen.views import home, LoginUser, RegisterUser, logout_user, about, learning_words, upload_story, \
    list_of_stories, show_story_and_words, show_my_words, preview_word_translate, georgian_alphabet, georgian_tts
from mysite import settings

urlpatterns = [
    path('', home, name='home'),
    path('login/', LoginUser.as_view(), name='login'),
    path('register/', RegisterUser.as_view(), name='register'),
    path('logout/', logout_user, name='logout'),
    path('about/', about),
    path('learningWords/', learning_words, name='learningWords'),
    path('uploadStory/', upload_story),
    path('listOfStories/', list_of_stories),
    path('showStory/<int:story>', show_story_and_words, name='add_word'),
    path('showStory/<int:story>/preview/', preview_word_translate, name='preview_word_translate'),
    path('georgian/', georgian_alphabet, name='georgian_alphabet'),
    path('georgian/tts/', georgian_tts, name='georgian_tts'),
    path('showMyWords/', show_my_words),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
else:
    urlpatterns += [
        re_path(r'^media/(?P<path>.*)$', serve, {'document_root': settings.MEDIA_ROOT}),
    ]
