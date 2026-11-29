from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib.auth.views import LoginView
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views.generic import CreateView
from .forms import RegisterUserForm, LoginUserForm, UploadStory, Answer
from .models import Story, WordLearned
from .utils import DataMixin
from .services import get_words_to_learn, add_word_to_learn, check_exist_words_to_learn, see_translate, right_answer, \
    wrong_answer, get_ranking_list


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
    amount = get_words_to_learn(request.user).count() if request.user.is_authenticated else 0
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
    dict_vars = {'answer': '...',
                 'out': '...',
                 'out_color': 'white',
                 'display_btn_next': 'none',
                 'amount_words_today': '0',
                 'progress': '0'}
    if check_exist_words_to_learn(user):
        words_list = get_words_to_learn(user)
        word = words_list.first().learn_word
        dict_vars['amount_words_today'] = words_list.count()
        dict_vars['progress'] = words_list.first().progress

        if request.method == 'POST':
            if request.POST.get('seeTranslate') == 'seeTranslate':
                see_translate(dict_vars, words_list, word, user)
            elif word.word_original == request.POST.get('answer', '').strip().lower():
                right_answer(dict_vars, words_list, word, user)
            else:
                wrong_answer(dict_vars)
    else:
        word = {'word_translate': 'The words are over'}
        dict_vars['answer'] = 'We are waiting for you tomorrow!'

    return render(request, 'learningWords.html', {'answerForm': Answer(), 'word': word,
                                                  'dict_vars': dict_vars})


def list_of_stories(request):
    stories = Story.objects.all()
    return render(request, 'listOfStories.html', {'stories': stories})


@login_required
def show_story_and_words(request, story):
    story_obj = get_object_or_404(Story, pk=story)

    if request.method == 'POST':
        if request.POST.get('add'):
            add_word_to_learn(request.POST.get('add').lower(), story_obj, request.user)
        elif request.POST.get('delete'):
            WordLearned.objects.filter(
                pk=request.POST.get('delete'),
                learn_person=request.user,
            ).delete()

    words = WordLearned.objects.filter(
        learn_person=request.user,
        learn_word__story=story_obj,
    ).order_by('pk')
    status = ''

    return render(request, 'showStory.html', {'words': words, 'name_story': story_obj.name,
                                              'story': story_obj.whole_text.split('\n'), 'status': status})


@login_required
def show_my_words(request):
    words = WordLearned.objects.filter(learn_person=request.user)
    return render(request, 'showMyWords.html', {'words': words})


@login_required
def upload_story(request):
    if not request.user.is_staff:
        return HttpResponseForbidden('Access denied')

    if request.method == 'POST':
        form = UploadStory(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            return redirect('/')
    else:
        form = UploadStory()
    return render(request, 'uploadStory.html', {'form': form})
