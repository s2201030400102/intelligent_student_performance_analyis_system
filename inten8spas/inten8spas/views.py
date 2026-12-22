import bcrypt
import httpagentparser
import jwt
import random
import smtplib
from datetime import datetime, timedelta
from django.contrib import messages
from django.forms import model_to_dict

from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from functools import wraps

from django.shortcuts import render, redirect
from django.contrib import messages
from django.contrib.auth.models import User
from studentapp.models import UserProfile
from .forms import RegisterForm
from django.contrib.auth import authenticate, login
from django.contrib.auth.decorators import login_required
from django.contrib.auth import logout
from studentapp.models import Student, Subject, Attendance , Marks , Teacher
from django.utils.timezone import now
from django.http import HttpResponse
import json
from django.http import JsonResponse

from inten8spas.settings import SECRET_KEY
# from inten8spas import config

def loadregister(request):
    try:
        return render(request,"register.html")
    except Exception as ex:
        print("Error", ex)

def loadlogin(request):
    try:
        return render(request,"login.html")
    except Exception as ex:
        print("Error", ex)

def about_page(request):
    try:
        return render(request,"about.html")
    except Exception as ex:
        print("Error", ex)




def register_user(request):

    if request.method == 'POST':
        form = RegisterForm(request.POST)

        if form.is_valid():
            username = form.cleaned_data['username']
            email = form.cleaned_data['email']
            password = form.cleaned_data['password']
            role = form.cleaned_data['role']
            roll_number = form.cleaned_data['roll_number']
            department = form.cleaned_data['department']
            year = form.cleaned_data['year']

            # Create User
            user = User.objects.create_user(
                username=username,
                email=email,
                password=password
            )

            # Create Profile
            user_profile=UserProfile.objects.create(
                user=user,
                role=role,
                roll_number=roll_number if role == 'student' else None,
                department=department if role == 'student' else None,
                year=year if role == 'student' else None
            )

            messages.success(request, "Registration Successful!")
            return redirect('login')

            # if role == "STUDENT":
            #     Student.objects.create(
            #         user=user )# 🔥 ForeignKey linking
            #
            #
            # return redirect('login')
            #
            # if role == "TEACHER":
            #     Teacher.objects.create(
            #         user_profile=user_profile )# 🔥 ForeignKey linking


            return redirect('login')



        else:
            messages.error(request, "Please correct the errors below.")

    else:
        form = RegisterForm()

    return render(request, 'register.html', {'form': form})


def login_user(request):

    if request.method == "POST":
        email = request.POST.get('email')
        password = request.POST.get('password')
        role = request.POST.get('role')

        try:
            user_obj = User.objects.get(email=email)
        except User.DoesNotExist:
            messages.error(request, "Invalid Email")
            return redirect('login')

        user = authenticate(request, username=user_obj.username, password=password)

        if user is not None:
            profile = UserProfile.objects.get(user=user)

            # Role verification
            if profile.role == role:
                login(request, user)

                if role == "student":
                    return redirect('student_dashboard')

                elif role == "teacher":
                    return redirect('teacher_dashboard')

                elif role == "admin":
                    return redirect('admin_dashboard')

            else:
                messages.error(request, "Role does not match!")

        else:
            messages.error(request, "Invalid Password")

    return render(request, "login.html")



def logout_user(request):
    logout(request)
    return redirect('login')   # redirect to login page after logout

@login_required
def student_dashboard(request):
    user_profile = UserProfile.objects.get(user=request.user)

    # Step 2: Get Student from UserProfile
    student = Student.objects.get(user_profile=user_profile)

    marks = Marks.objects.filter(student=student)

    subjects = []
    scores = []

    for m in marks:
        subjects.append(m.subject.name)  # assuming subject has 'name'
        percentage = (m.marks_obtained / m.max_marks) * 100
        scores.append(round(percentage, 2))

    context = {
        'percentage':percentage,
        'student': student,
        'subjects': subjects,
        'scores': scores
    }

    return render(request, 'student_dashboard.html', context)

@login_required
def teacher_dashboard(request):

    # ✅ Total Students
    students=Student.objects.all()
    total_students = Student.objects.count()

    # ✅ Total Subjects
    total_subjects = Subject.objects.count()

    # ✅ Attendance Today (calculate %)
    today = now().date()

    attendance_records = Attendance.objects.all()  # you can filter by date if you add date field

    total_classes = 0
    attended_classes = 0

    for record in attendance_records:
        total_classes += record.total_classes
        attended_classes += record.attended_classes

    if total_classes > 0:
        attendance_percentage = (attended_classes / total_classes) * 100
    else:
        attendance_percentage = 0

    context = {
        'students':students,
        'total_students': total_students,
        'total_subjects': total_subjects,
        'attendance_percentage': round(attendance_percentage, 2)
    }

    return render(request, 'teacher_dashboard.html', context)

@login_required
def admin_dashboard(request):
    return render(request, "admin_dashboard.html")



@login_required
def add_marks(request):
    if request.method == "POST":
        student_id = request.POST.get('student_id')
        subject = request.POST.get('subject')
        marks = float(request.POST.get('marks'))

        student = Student.objects.get(id=student_id)

        Marks.objects.create(
            student=student,
            subject=subject,
            internal_marks=marks / 2,
            external_marks=marks / 2,
            total_marks=marks
        )

    return redirect('teacher_dashboard')

def take_attendance(request):
    if request.method == "POST":
        # logic here
        pass

@login_required
def prediction_page(request):
    return render(request, 'prediction.html')

@login_required
def predict_performance(request):
    if request.method == "POST":
        data = json.loads(request.body)

        theory = float(data.get("theory", 0))
        practical = float(data.get("practical", 0))
        extraActivity = float(data.get("extraActivity", 0))
        attendance = float(data.get("attendance", 0))

        # 🎯 Prediction Logic
        avg_marks = (theory + practical + extraActivity) / 3

        # Weighted formula
        confidence = (avg_marks * 0.7) + (attendance * 0.3)

        confidence = round(min(confidence, 100), 2)

        return JsonResponse({
            "confidence": confidence
        })

