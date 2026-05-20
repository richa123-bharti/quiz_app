import csv
import datetime
import io

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils import timezone

from .forms import AdminCSVUploadForm, AdminUserForm, QuizAnswerForm, UserRegistrationForm
from .models import Answer, Attempt, Category, Quiz


def home(request):
    """Render the application landing page."""
    return render(request, 'core/home.html')


def register(request):
    """Handle new user registration with built-in form validation."""
    if request.user.is_authenticated:
        return redirect('home')

    if request.method == 'POST':
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.email = form.cleaned_data['email']
            user.save()
            messages.success(request, 'Registration successful. You can now log in.')
            return redirect('login')
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        form = UserRegistrationForm()

    return render(request, 'core/register.html', {'form': form})


def login_view(request):
    """Authenticate existing users and create a session."""
    if request.user.is_authenticated:
        return redirect('home')

    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            username = form.cleaned_data.get('username')
            password = form.cleaned_data.get('password')
            user = authenticate(request, username=username, password=password)
            if user is not None:
                login(request, user)
                messages.success(request, f'Welcome back, {user.username}!')
                return redirect('home')
        messages.error(request, 'Invalid username or password.')
    else:
        form = AuthenticationForm()

    return render(request, 'core/login.html', {'form': form})


def logout_view(request):
    """Log out authenticated users and redirect to home."""
    logout(request)
    messages.success(request, 'You have successfully logged out.')
    return redirect('home')


def categories(request):
    """Display all quiz categories for the user to select."""
    category_list = Category.objects.prefetch_related('quizzes').all()
    return render(request, 'core/quizzes_by_category.html', {
        'categories': category_list,
        'selected_category': None,
    })


def category_detail(request, slug):
    """Display quizzes for a selected category."""
    category = get_object_or_404(Category, slug=slug)
    quizzes = category.quizzes.all()
    return render(request, 'core/quizzes_by_category.html', {
        'categories': Category.objects.all(),
        'selected_category': category,
        'quizzes': quizzes,
    })


@login_required
def start_quiz(request, quiz_slug):
    """Initialize quiz attempt state in session and redirect to the first question."""
    quiz = get_object_or_404(Quiz, slug=quiz_slug)
    questions = list(quiz.questions.all())
    if not questions:
        messages.error(request, 'This quiz has no questions yet.')
        return redirect('category_detail', slug=quiz.category.slug)

    session_key = f'quiz_{quiz.id}_attempt'
    request.session[session_key] = {
        'quiz_id': quiz.id,
        'question_order': 1,
        'answers': {},
        'start_time': timezone.now().timestamp(),
        'duration': quiz.time_limit * 60,
    }
    request.session.modified = True
    return redirect('quiz_attempt', quiz_slug=quiz.slug, question_order=1)


@login_required
def quiz_attempt(request, quiz_slug, question_order):
    """Show one question at a time and save selected answers in the session."""
    quiz = get_object_or_404(Quiz, slug=quiz_slug)
    session_key = f'quiz_{quiz.id}_attempt'
    attempt_data = request.session.get(session_key)
    if not attempt_data or attempt_data.get('quiz_id') != quiz.id:
        return redirect('start_quiz', quiz_slug=quiz.slug)

    question_order = int(question_order)
    if question_order != attempt_data.get('question_order'):
        return redirect('quiz_attempt', quiz_slug=quiz.slug, question_order=attempt_data.get('question_order'))

    question = quiz.questions.filter(order=question_order).prefetch_related('options').first()
    if not question:
        return redirect('quiz_result', quiz_slug=quiz.slug)

    start_time = datetime.datetime.fromtimestamp(attempt_data['start_time'], tz=datetime.timezone.utc)
    elapsed_seconds = (timezone.now() - start_time).total_seconds()
    remaining_seconds = int(attempt_data['duration'] - elapsed_seconds)
    if remaining_seconds <= 0:
        return redirect('quiz_result', quiz_slug=quiz.slug)

    if request.method == 'POST':
        form = QuizAnswerForm(question, request.POST)
        if form.is_valid():
            selected_option_id = int(form.cleaned_data['choice'])
            answers = attempt_data.get('answers', {})
            answers[str(question.id)] = selected_option_id
            attempt_data['answers'] = answers
            next_order = question_order + 1
            if next_order > quiz.questions.count():
                request.session[session_key] = attempt_data
                request.session.modified = True
                return redirect('quiz_result', quiz_slug=quiz.slug)
            attempt_data['question_order'] = next_order
            request.session[session_key] = attempt_data
            request.session.modified = True
            return redirect('quiz_attempt', quiz_slug=quiz.slug, question_order=next_order)
        else:
            messages.error(request, 'Please select an answer before continuing.')
    else:
        form = QuizAnswerForm(question)

    total_questions = quiz.questions.count()
    progress_percentage = int((question_order / total_questions) * 100) if total_questions else 0
    return render(request, 'core/quiz_attempt.html', {
        'quiz': quiz,
        'question': question,
        'form': form,
        'remaining_seconds': remaining_seconds,
        'current_question': question_order,
        'total_questions': total_questions,
        'progress_percentage': progress_percentage,
    })


@login_required
def quiz_result(request, quiz_slug):
    """Calculate quiz score from session answers and display the result."""
    quiz = get_object_or_404(Quiz, slug=quiz_slug)
    session_key = f'quiz_{quiz.id}_attempt'
    attempt_data = request.session.get(session_key)
    if not attempt_data or attempt_data.get('quiz_id') != quiz.id:
        return redirect('home')

    answers = attempt_data.get('answers', {})
    questions = quiz.questions.prefetch_related('options').all()
    total_questions = questions.count()
    score = 0
    results = []

    for question in questions:
        selected_id = answers.get(str(question.id))
        selected_option = question.options.filter(id=selected_id).first() if selected_id else None
        correct_option = question.options.filter(is_correct=True).first()
        is_correct = selected_option.is_correct if selected_option else False
        if is_correct:
            score += 1

        results.append({
            'question': question,
            'selected_option': selected_option,
            'correct_option': correct_option,
            'is_correct': is_correct,
        })

    percentage = int((score / total_questions) * 100) if total_questions else 0
    started_at = datetime.datetime.fromtimestamp(attempt_data['start_time'], tz=datetime.timezone.utc)
    completed_at = timezone.now()

    attempt = Attempt.objects.create(
        user=request.user,
        quiz=quiz,
        score=score,
        total_questions=total_questions,
        started_at=started_at,
        completed_at=completed_at,
        percentage=percentage,
    )

    for question in questions:
        selected_id = answers.get(str(question.id))
        selected_option = question.options.filter(id=selected_id).first() if selected_id else None
        is_correct = selected_option.is_correct if selected_option else False
        Answer.objects.create(
            attempt=attempt,
            question=question,
            selected_option=selected_option,
            is_correct=is_correct,
        )

    if session_key in request.session:
        del request.session[session_key]
        request.session.modified = True

    return render(request, 'core/quiz_result.html', {
        'quiz': quiz,
        'score': score,
        'total_questions': total_questions,
        'percentage': percentage,
        'results': results,
        'attempt': attempt,
    })


@login_required
def my_attempts(request):
    """Display quiz attempt history for authenticated users."""
    user_attempts = request.user.attempts.select_related('quiz__category').all()
    return render(request, 'core/my_attempts.html', {
        'attempts': user_attempts,
    })


@login_required
def admin_dashboard(request):
    """Display the custom admin dashboard for staff users."""
    if not request.user.is_staff:
        messages.error(request, 'Admin access is required to view the dashboard.')
        return redirect('home')

    total_users = User.objects.count()
    total_quizzes = Quiz.objects.count()
    total_attempts = Attempt.objects.count()
    top_quizzes = (
        Quiz.objects.annotate(attempt_count=Count('attempts'))
        .order_by('-attempt_count', 'title')[:5]
    )

    return render(request, 'core/admin_dashboard.html', {
        'total_users': total_users,
        'total_quizzes': total_quizzes,
        'total_attempts': total_attempts,
        'top_quizzes': top_quizzes,
    })


@login_required
def admin_users(request):
    """Display the admin users management page for staff."""
    if not request.user.is_staff:
        messages.error(request, 'Admin access is required to manage users.')
        return redirect('home')

    users = User.objects.order_by('username')
    return render(request, 'core/admin_users.html', {
        'users': users,
    })


@login_required
def admin_add_user(request):
    """Create a new user from the admin user management section."""
    if not request.user.is_staff:
        messages.error(request, 'Admin access is required to create users.')
        return redirect('home')

    if request.method == 'POST':
        form = AdminUserForm(request.POST)
        if form.is_valid():
            user = form.save()
            messages.success(request, f'User {user.username} has been added successfully.')
            return redirect('admin_users')
    else:
        form = AdminUserForm()

    return render(request, 'core/admin_add_user.html', {
        'form': form,
    })


@staff_member_required(login_url=reverse_lazy('login'))
def admin_upload_users(request):
    """Upload multiple users using a CSV file."""
    created_count = 0
    errors = []
    if request.method == 'POST':
        form = AdminCSVUploadForm(request.POST, request.FILES)
        if form.is_valid():
            csv_file = form.cleaned_data['csv_file']
            try:
                text_file = io.TextIOWrapper(csv_file.file, encoding='utf-8', newline='')
                reader = csv.reader(text_file)
            except Exception:
                messages.error(request, 'Unable to read the CSV file. Please upload a UTF-8 encoded .csv file.')
                return render(request, 'core/admin_upload_users.html', {'form': form})

            for index, row in enumerate(reader, start=1):
                if not row or len(row) < 3:
                    errors.append(f'Row {index}: expected 3 values, got {len(row)}.')
                    continue

                username, email, password = [value.strip() for value in row[:3]]
                if not username or not email or not password:
                    errors.append(f'Row {index}: username, email, and password are required.')
                    continue

                if User.objects.filter(username=username).exists():
                    errors.append(f'Row {index}: username "{username}" already exists.')
                    continue
                if User.objects.filter(email=email).exists():
                    errors.append(f'Row {index}: email "{email}" already exists.')
                    continue

                user = User(username=username, email=email, is_active=True)
                user.set_password(password)
                user.save()
                created_count += 1

            if created_count and not errors:
                messages.success(request, f'Successfully uploaded {created_count} user(s).')
                return redirect('admin_users')
            if created_count:
                messages.success(request, f'{created_count} user(s) were created. Some rows were skipped.')
            if errors:
                messages.warning(request, 'Some rows were not imported. See details below.')
        else:
            messages.error(request, 'Please upload a valid CSV file.')
    else:
        form = AdminCSVUploadForm()

    return render(request, 'core/admin_upload_users.html', {
        'form': form,
        'created_count': created_count,
        'errors': errors,
    })


@login_required
def admin_edit_user(request, user_id):
    """Update an existing user from the admin section."""
    if not request.user.is_staff:
        messages.error(request, 'Admin access is required to edit users.')
        return redirect('home')

    user = get_object_or_404(User, id=user_id)
    if request.method == 'POST':
        form = AdminUserForm(request.POST, instance=user)
        if form.is_valid():
            form.save()
            messages.success(request, f'User {user.username} has been updated successfully.')
            return redirect('admin_users')
    else:
        form = AdminUserForm(instance=user)

    return render(request, 'core/admin_edit_user.html', {
        'form': form,
        'edit_user': user,
    })


@login_required
def admin_delete_user(request, user_id):
    """Delete a user from the admin section."""
    if not request.user.is_staff:
        messages.error(request, 'Admin access is required to delete users.')
        return redirect('home')

    user = get_object_or_404(User, id=user_id)
    if request.user == user:
        messages.error(request, 'You cannot delete your own account from this interface.')
    else:
        user.delete()
        messages.success(request, 'User has been deleted successfully.')
    return redirect('admin_users')
