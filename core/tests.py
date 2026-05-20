import csv
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse

from .models import Answer, Attempt, Category, Option, Question, Quiz

User = get_user_model()


class QuizAppTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='testuser',
            email='testuser@example.com',
            password='safePassword123',
        )
        self.staff_user = User.objects.create_user(
            username='adminuser',
            email='admin@example.com',
            password='safeAdmin123',
            is_staff=True,
        )

        self.category = Category.objects.create(
            name='General Knowledge',
            description='Test category for general questions.',
        )
        self.quiz = Quiz.objects.create(
            category=self.category,
            title='Sample Quiz',
            description='A short sample quiz.',
            time_limit=5,
        )
        self.question = Question.objects.create(
            quiz=self.quiz,
            text='What is 2 + 2?',
            order=1,
        )
        self.correct_option = Option.objects.create(
            question=self.question,
            text='4',
            is_correct=True,
        )
        self.wrong_option = Option.objects.create(
            question=self.question,
            text='3',
            is_correct=False,
        )

    def test_register_login_logout_flow(self):
        response = self.client.get(reverse('register'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Register')

        response = self.client.post(reverse('register'), {
            'username': 'newuser',
            'email': 'newuser@example.com',
            'password1': 'StrongPass123',
            'password2': 'StrongPass123',
        })
        self.assertRedirects(response, reverse('login'))
        self.assertTrue(User.objects.filter(username='newuser').exists())

        response = self.client.post(reverse('login'), {
            'username': 'newuser',
            'password': 'StrongPass123',
        })
        self.assertRedirects(response, reverse('home'))

        response = self.client.get(reverse('logout'))
        self.assertRedirects(response, reverse('home'))

    def test_password_validation_rejects_weak_password(self):
        response = self.client.post(reverse('register'), {
            'username': 'weakpass',
            'email': 'weak@example.com',
            'password1': '123',
            'password2': '123',
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'This password is too short. It must contain at least 8 characters.')
        self.assertFalse(User.objects.filter(username='weakpass').exists())

    def test_quiz_flow_and_attempt_history(self):
        self.client.login(username='testuser', password='safePassword123')

        response = self.client.get(reverse('categories'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Quiz Categories')
        self.assertContains(response, 'General Knowledge')

        response = self.client.get(reverse('category_detail', args=[self.category.slug]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.quiz.title)

        response = self.client.get(reverse('start_quiz', args=[self.quiz.slug]))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], reverse('quiz_attempt', args=[self.quiz.slug, 1]))

        response = self.client.get(reverse('quiz_attempt', args=[self.quiz.slug, 1]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'What is 2 + 2?')

        response = self.client.post(reverse('quiz_attempt', args=[self.quiz.slug, 1]), {
            'choice': str(self.correct_option.id),
        }, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Results')
        self.assertContains(response, '100%')

        self.assertTrue(Attempt.objects.filter(user=self.user, quiz=self.quiz).exists())
        response = self.client.get(reverse('my_attempts'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.quiz.title)

    def test_admin_dashboard_and_user_pages(self):
        self.client.login(username='adminuser', password='safeAdmin123')

        response = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Admin Dashboard')
        self.assertContains(response, 'Total Users')

        response = self.client.get(reverse('admin_users'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Admin User Management')
        self.assertContains(response, self.user.username)

    def test_csv_bulk_upload_valid_and_duplicate_behaviour(self):
        self.client.login(username='adminuser', password='safeAdmin123')

        csv_text = 'john,john@example.com,pass1234\n'
        csv_text += 'testuser,duplicate@example.com,pass5678\n'
        csv_text += 'susan,susan@example.com,passabcd\n'
        uploaded = SimpleUploadedFile('users.csv', csv_text.encode('utf-8'), content_type='text/csv')

        response = self.client.post(reverse('admin_upload_users'), {'csv_file': uploaded}, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Successfully created 2 user(s).')
        self.assertContains(response, 'Some rows were not imported. See details below.')
        self.assertContains(response, 'Row 2: username &quot;testuser&quot; already exists.')
        self.assertTrue(User.objects.filter(username='john').exists())
        self.assertTrue(User.objects.filter(username='susan').exists())

    def test_navbar_links_change_for_authenticated_users(self):
        response = self.client.get(reverse('home'))
        self.assertContains(response, 'Login')
        self.assertContains(response, 'Register')

        self.client.login(username='testuser', password='safePassword123')
        response = self.client.get(reverse('home'))
        self.assertContains(response, 'Logout')
        self.assertContains(response, 'My Attempts')
        self.assertNotContains(response, 'Login')
