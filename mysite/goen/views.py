from datetime import date

from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib.auth.views import LoginView
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views.generic import CreateView
from .forms import RegisterUserForm, LoginUserForm, UploadStory, Answer
from .models import Story, WordLearned
from .utils import DataMixin
from .services import (
    LEARNED_REPEAT_THRESHOLD,
    _generate_word_image,
    add_word_to_learn,
    check_exist_words_to_learn,
    generate_story_cover,
    get_ranking_list,
    get_words_to_learn,
    is_right_answer,
    mask_word_in_sentence,
    preview_word_translation,
    right_answer,
    see_translate,
    wrong_answer,
)


class RegisterUser(DataMixin, CreateView):
    form_class = RegisterUserForm
    template_name = 'register.html'
    success_url = reverse_lazy('login')

    def get_context_data(self, *, object_list=None, **kwargs):
        context = super().get_context_data(**kwargs)
        c_def = self.get_user_context(title="Sign Up")
        return dict(list(context.items()) + list(c_def.items()))


class LoginUser(DataMixin, LoginView):
    form_class = LoginUserForm
    template_name = 'login.html'

    def get_context_data(self, *, object_list=None, **kwargs):
        context = super().get_context_data(**kwargs)
        c_def = self.get_user_context(title='Authentication')
        return dict(list(context.items()) + list(c_def.items()))

    def get_success_url(self):
        return reverse_lazy('home')


def home(request):
    amount = 0
    users = User.objects.none()
    if request.user.is_authenticated:
        amount = get_words_to_learn(request.user).count()
        users = User.objects.all()
    ranking_list = get_ranking_list(users)

    return render(request, 'home.html',
                  {'amount': amount, 'ranking_list': ranking_list, 'users': users})


def about(request):
    return render(request, 'about.html')


def logout_user(request):
    logout(request)
    return redirect('login')


@login_required
def learning_words(request):
    user = request.user
    last_result = request.session.pop('learning_feedback', None)
    dict_vars = {
        'answer': '',
        'out': '',
        'out_color': '',
        'status': '',
        'wrong_attempt': '',
        'amount_words_today': 0,
        'progress': 0,
        'max_progress': LEARNED_REPEAT_THRESHOLD,
    }

    words_list = get_words_to_learn(user)
    active_wl = None

    if words_list.exists():
        if request.method == 'POST':
            word_learned_id = request.POST.get('word_learned_id')
            if word_learned_id and word_learned_id.isdigit():
                active_wl = words_list.filter(pk=int(word_learned_id)).first()
            else:
                active_wl = words_list.first()

            if active_wl is None:
                return redirect('learningWords')

            word = active_wl.learn_word
            target_qs = words_list.filter(pk=active_wl.pk)

            if request.POST.get('seeTranslate') == 'seeTranslate':
                see_translate(dict_vars, target_qs, word, user)
                dict_vars['status'] = 'hint'
                active_wl.refresh_from_db()
            elif is_right_answer(request.POST.get('answer', ''), word.word_original):
                right_answer(dict_vars, target_qs, word, user)
                request.session['learning_feedback'] = {
                    'compliment': dict_vars['out'],
                    'word_original': word.word_original,
                    'word_translate': word.word_translate,
                    'progress': dict_vars['progress'],
                    'is_learned': dict_vars['progress'] >= LEARNED_REPEAT_THRESHOLD,
                }
                return redirect('learningWords')
            else:
                wrong_answer(dict_vars)
                dict_vars['status'] = 'wrong'
                dict_vars['wrong_attempt'] = request.POST.get('answer', '').strip()
        else:
            active_wl = words_list.first()

        dict_vars['amount_words_today'] = words_list.count()
        dict_vars['progress'] = active_wl.progress
        dict_vars['masked_description'] = mask_word_in_sentence(
            active_wl.learn_word.word_description,
            active_wl.learn_word.word_original,
        )
        return render(
            request,
            'learningWords.html',
            {
                'has_words': True,
                'answerForm': Answer(),
                'word': active_wl.learn_word,
                'word_learned': active_wl,
                'dict_vars': dict_vars,
                'last_result': last_result,
            },
        )

    return render(
        request,
        'learningWords.html',
        {
            'has_words': False,
            'answerForm': Answer(),
            'word': None,
            'word_learned': None,
            'dict_vars': dict_vars,
            'last_result': last_result,
        },
    )


@login_required
def list_of_stories(request):
    stories = Story.objects.all()
    return render(request, 'listOfStories.html', {'stories': stories})


@login_required
def show_story_and_words(request, story):
    story_obj = get_object_or_404(Story, pk=story)

    if request.method == 'POST':
        if request.POST.get('add'):
            raw_word = request.POST.get('add').lower()
            try:
                result = add_word_to_learn(raw_word, story_obj, request.user)
            except Exception:
                result = 'error'

            if result == 'added':
                status = f'Word "{raw_word}" added to your learning list!'
                status_type = 'success'
            elif result == 'already_exists':
                status = f'Word "{raw_word}" is already in your learning list.'
                status_type = 'info'
            elif result == 'invalid':
                status = 'Could not recognize a valid word.'
                status_type = 'warning'
            else:
                status = 'Translation error. Please check your Gemini API key or try again.'
                status_type = 'error'
            request.session['story_status'] = {'text': status, 'type': status_type}
        elif request.POST.get('delete'):
            WordLearned.objects.filter(
                pk=request.POST.get('delete'),
                learn_person=request.user,
            ).delete()
        # Redirect so that refreshing the page does not repeat the action
        return redirect('add_word', story=story_obj.pk)

    words = WordLearned.objects.filter(
        learn_person=request.user,
        learn_word__story=story_obj,
    ).order_by('pk')
    last_status = request.session.pop('story_status', None) or {}

    return render(request, 'showStory.html', {
        'words': words,
        'story_id': story_obj.pk,
        'name_story': story_obj.name,
        'story': story_obj.whole_text.split('\n'),
        'status': last_status.get('text', ''),
        'status_type': last_status.get('type', ''),
    })


@login_required
def preview_word_translate(request, story):
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)

    story_obj = get_object_or_404(Story, pk=story)
    raw_word = (request.POST.get('word') or '').lower()
    try:
        cleaned, translation = preview_word_translation(raw_word, story_obj)
    except Exception:
        return JsonResponse({'status': 'error', 'message': 'Translation error. Please check your Gemini API key or try again.'}, status=502)

    if not cleaned:
        return JsonResponse({'status': 'invalid', 'message': 'Could not recognize a valid word.'}, status=400)

    return JsonResponse({'status': 'ok', 'word': cleaned, 'translation': translation})


@login_required
def show_my_words(request):
    if request.method == 'POST':
        if request.POST.get('delete'):
            WordLearned.objects.filter(
                pk=request.POST.get('delete'),
                learn_person=request.user,
            ).delete()
        elif request.POST.get('reset'):
            WordLearned.objects.filter(
                pk=request.POST.get('reset'),
                learn_person=request.user,
            ).update(progress=0, is_learned=False, next_day_learn=date.today())
        elif request.POST.get('refresh_image'):
            word_learned = WordLearned.objects.filter(
                pk=request.POST.get('refresh_image'),
                learn_person=request.user,
            ).select_related('learn_word').first()
            if word_learned is not None:
                word_obj = word_learned.learn_word
                image_file = _generate_word_image(word_obj.word_original, word_obj.word_description)
                if image_file is not None:
                    word_obj.word_image.save(f'{word_obj.word_original}.jpg', image_file, save=True)
        return redirect(request.path)

    words = WordLearned.objects.filter(learn_person=request.user).select_related('learn_word').order_by('pk')
    return render(request, 'showMyWords.html', {'words': words})


@login_required
def georgian_alphabet(request):
    return render(request, 'georgian.html')


@login_required
def georgian_tts(request):
    import asyncio
    import hashlib
    import os
    import edge_tts
    from django.conf import settings
    from django.http import FileResponse, HttpResponseBadRequest

    text = (request.GET.get('text') or '').strip()
    if not text or len(text) > 100:
        return HttpResponseBadRequest('Invalid text')

    cache_dir = os.path.join(settings.MEDIA_ROOT, 'georgian')
    os.makedirs(cache_dir, exist_ok=True)
    filename = 'edge_' + hashlib.sha256(text.encode('utf-8')).hexdigest()[:16] + '.mp3'
    file_path = os.path.join(cache_dir, filename)

    if not os.path.exists(file_path):
        async def _generate():
            communicate = edge_tts.Communicate(text, 'ka-GE-EkaNeural')
            await communicate.save(file_path)

        asyncio.run(_generate())

    return FileResponse(open(file_path, 'rb'), content_type='audio/mpeg')


@login_required
def upload_story(request):
    if not request.user.is_staff:
        return HttpResponseForbidden('Access denied')

    if request.method == 'POST':
        form = UploadStory(request.POST, request.FILES)
        if form.is_valid():
            story = form.save()
            if not story.cover:
                generate_story_cover(story)
            return redirect('/')
    else:
        form = UploadStory()
    return render(request, 'uploadStory.html', {'form': form})
