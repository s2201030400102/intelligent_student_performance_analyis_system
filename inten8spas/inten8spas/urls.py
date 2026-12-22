"""inten8spas URL Configuration

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/3.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path

from studentapp import views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", views.home_page, name="welcome"),
    path("about/", views.about_page, name="about"),
    path("register/", views.register_user, name="register"),
    path("login/", views.login_user, name="login"),
    path("logout/", views.logout_user, name="logout"),
    path("dashboard/", views.dashboard_router, name="dashboard"),
    path("student/dashboard/", views.student_dashboard, name="student_dashboard"),
    path("teacher/dashboard/", views.teacher_dashboard, name="teacher_dashboard"),
    path("admin-dashboard/", views.admin_dashboard, name="admin_dashboard"),
    path("admin-dashboard/users/create/", views.admin_create_user, name="admin_create_user"),
    path("admin-dashboard/users/<int:user_id>/update/", views.admin_update_user, name="admin_update_user"),
    path("admin-dashboard/users/<int:user_id>/delete/", views.admin_delete_user, name="admin_delete_user"),
    path("teacher/subjects/add/", views.add_subject, name="add_subject"),
    path("teacher/subjects/<int:subject_id>/update/", views.update_subject, name="update_subject"),
    path("teacher/subjects/<int:subject_id>/delete/", views.delete_subject, name="delete_subject"),
    path("teacher/marks/add/", views.add_marks, name="add_marks"),
    path("teacher/attendance/update/", views.take_attendance, name="take_attendance"),
    path("prediction/", views.prediction_page, name="prediction_page"),
    path("predict/", views.predict_performance, name="predict"),
    path("register", views.register_user),
    path("login", views.login_user),
    path("logout", views.logout_user),
    path("createuser", views.register_user, name="createuser"),
    path("loginuser", views.login_user, name="loginuser"),
    path("admin_dashboard/", views.admin_dashboard),
]
