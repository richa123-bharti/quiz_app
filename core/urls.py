from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('categories/', views.categories, name='categories'),
    path('categories/<slug:slug>/', views.category_detail, name='category_detail'),
    path('quiz/<slug:quiz_slug>/start/', views.start_quiz, name='start_quiz'),
    path('quiz/<slug:quiz_slug>/question/<int:question_order>/', views.quiz_attempt, name='quiz_attempt'),
    path('quiz/<slug:quiz_slug>/result/', views.quiz_result, name='quiz_result'),
    path('register/', views.register, name='register'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('attempts/', views.my_attempts, name='my_attempts'),
    path('admin-dashboard/', views.admin_dashboard, name='admin_dashboard'),
    path('admin-users/', views.admin_users, name='admin_users'),
    path('admin-users/add/', views.admin_add_user, name='admin_add_user'),
    path('admin-users/upload/', views.admin_upload_users, name='admin_upload_users'),
    path('admin-users/<int:user_id>/edit/', views.admin_edit_user, name='admin_edit_user'),
    path('admin-users/<int:user_id>/delete/', views.admin_delete_user, name='admin_delete_user'),
]
