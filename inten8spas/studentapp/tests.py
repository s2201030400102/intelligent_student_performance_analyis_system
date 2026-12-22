from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Attendance, AttendanceRecord, Marks, Student, Subject, Teacher, UserProfile
from .services import apply_attendance_status


class RoleBasedSystemTests(TestCase):
    def setUp(self):
        self.subject = Subject.objects.create(name="Mathematics")
        self.student_user, self.student_profile = self.create_user(
            username="student1",
            email="student1@example.com",
            password="TestPass123!",
            role=UserProfile.STUDENT,
            roll_number="S-101",
            department="Computer Science",
            year=2,
        )
        self.student = Student.objects.get(user_profile=self.student_profile)
        self.teacher_user, self.teacher_profile = self.create_user(
            username="teacher1",
            email="teacher1@example.com",
            password="TestPass123!",
            role=UserProfile.TEACHER,
            department="Computer Science",
        )
        self.teacher = Teacher.objects.get(user_profile=self.teacher_profile)

        Marks.objects.create(
            student=self.student,
            subject=self.subject,
            marks_obtained=82,
            max_marks=100,
        )
        Attendance.objects.create(
            student=self.student,
            total_classes=40,
            attended_classes=34,
        )

        self.admin_user = User.objects.create_superuser(
            username="principal",
            email="principal@example.com",
            password="AdminPass123!",
        )

    def create_user(self, username, email, password, role, **profile_data):
        user = User.objects.create_user(username=username, email=email, password=password)
        profile = UserProfile.objects.create(user=user, role=role, **profile_data)

        if role == UserProfile.STUDENT:
            Student.objects.create(user_profile=profile)
        elif role == UserProfile.TEACHER:
            Teacher.objects.create(user_profile=profile)

        return user, profile

    def test_student_registration_creates_profile_and_student_record(self):
        response = self.client.post(
            reverse("register"),
            {
                "username": "student2",
                "email": "student2@example.com",
                "password1": "TestPass123!",
                "password2": "TestPass123!",
                "role": UserProfile.STUDENT,
                "roll_number": "S-202",
                "department": "Information Technology",
                "year": 3,
            },
        )

        self.assertRedirects(response, reverse("login"))
        user = User.objects.get(username="student2")
        profile = UserProfile.objects.get(user=user)

        self.assertEqual(profile.role, UserProfile.STUDENT)
        self.assertTrue(Student.objects.filter(user_profile=profile).exists())

    def test_admin_registration_creates_admin_profile_and_staff_user(self):
        response = self.client.post(
            reverse("register"),
            {
                "username": "admin2",
                "email": "admin2@example.com",
                "password1": "AdminPass456!",
                "password2": "AdminPass456!",
                "role": UserProfile.ADMIN,
                "roll_number": "",
                "department": "",
                "year": "",
            },
        )

        self.assertRedirects(response, reverse("login"))
        user = User.objects.get(username="admin2")
        profile = UserProfile.objects.get(user=user)

        self.assertEqual(profile.role, UserProfile.ADMIN)
        self.assertTrue(user.is_staff)

    def test_login_routes_teacher_to_teacher_dashboard(self):
        response = self.client.post(
            reverse("login"),
            {
                "identifier": "teacher1",
                "password": "TestPass123!",
                "role": UserProfile.TEACHER,
            },
        )

        self.assertRedirects(response, reverse("teacher_dashboard"))

    def test_login_rejects_incorrect_role(self):
        response = self.client.post(
            reverse("login"),
            {
                "identifier": "teacher1",
                "password": "TestPass123!",
                "role": UserProfile.STUDENT,
            },
            follow=True,
        )

        self.assertContains(response, "registered as Teacher")

    def test_student_dashboard_shows_academic_summary(self):
        self.client.login(username="student1", password="TestPass123!")

        response = self.client.get(reverse("student_dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Mathematics")
        self.assertEqual(response.context["average_percentage"], 82.0)
        self.assertEqual(response.context["attendance_percentage"], 85.0)
        self.assertContains(response, "AI performance outlook")
        self.assertContains(response, "AI scenario simulator")
        self.assertIn("prediction_confidence", response.context)
        self.assertIn("prediction_summary", response.context)
        self.assertIn("prediction_inputs_json", response.context)

    def test_teacher_can_add_subject_marks_and_mark_daily_attendance(self):
        self.client.login(username="teacher1", password="TestPass123!")

        subject_response = self.client.post(
            reverse("add_subject"),
            {"name": "Physics"},
        )
        marks_response = self.client.post(
            reverse("add_marks"),
            {
                "student": self.student.id,
                "subject": self.subject.id,
                "marks_obtained": 90,
                "max_marks": 100,
            },
        )
        attendance_response = self.client.post(
            reverse("take_attendance"),
            {
                "attendance_date": "2026-04-06",
                f"status_{self.student.id}": AttendanceRecord.PRESENT,
            },
        )

        self.assertRedirects(
            subject_response,
            f"{reverse('teacher_dashboard')}#subject-management",
            fetch_redirect_response=False,
        )
        self.assertRedirects(marks_response, reverse("teacher_dashboard"))
        self.assertRedirects(
            attendance_response,
            f"{reverse('teacher_dashboard')}?attendance_date=2026-04-06",
        )
        self.assertTrue(Subject.objects.filter(name="Physics").exists())
        self.assertEqual(
            Marks.objects.get(student=self.student, subject=self.subject).marks_obtained,
            90,
        )
        self.assertTrue(
            AttendanceRecord.objects.filter(
                student=self.student,
                date="2026-04-06",
                status=AttendanceRecord.PRESENT,
            ).exists()
        )
        self.assertEqual(
            Attendance.objects.filter(student=self.student).order_by("-id").first().attended_classes,
            35,
        )
        self.assertEqual(
            Attendance.objects.filter(student=self.student).order_by("-id").first().total_classes,
            41,
        )

    def test_teacher_dashboard_shows_subject_list_with_actions(self):
        self.client.login(username="teacher1", password="TestPass123!")

        response = self.client.get(reverse("teacher_dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Subject list")
        self.assertContains(response, reverse("delete_subject", args=[self.subject.id]))
        self.assertContains(response, f"edit_subject={self.subject.id}#subject-management")

    def test_admin_dashboard_is_available_for_superuser(self):
        self.client.login(username="principal", password="AdminPass123!")

        response = self.client.get(reverse("admin_dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Project management workspace")
        self.assertContains(response, "Create managed user")
        self.assertContains(response, "Subject list")
        self.assertContains(response, "Select a user to edit")
        self.assertContains(response, f"edit_user={self.teacher_user.id}#user-edit-form")

    def test_student_dashboard_uses_daily_attendance_records_when_present(self):
        Attendance.objects.filter(student=self.student).update(total_classes=0, attended_classes=0)
        apply_attendance_status(self.student, "2026-04-05", AttendanceRecord.PRESENT)
        apply_attendance_status(self.student, "2026-04-06", AttendanceRecord.ABSENT)

        self.client.login(username="student1", password="TestPass123!")
        response = self.client.get(reverse("student_dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["attendance_percentage"], 50.0)

    def test_admin_can_create_managed_teacher_account(self):
        self.client.login(username="principal", password="AdminPass123!")

        response = self.client.post(
            reverse("admin_create_user"),
            {
                "username": "teacher2",
                "email": "teacher2@example.com",
                "password1": "TeacherPass123!",
                "password2": "TeacherPass123!",
                "role": UserProfile.TEACHER,
                "roll_number": "",
                "department": "Physics",
                "year": "",
            },
        )

        self.assertRedirects(response, reverse("admin_dashboard"))
        user = User.objects.get(username="teacher2")
        profile = UserProfile.objects.get(user=user)
        self.assertEqual(profile.role, UserProfile.TEACHER)
        self.assertTrue(Teacher.objects.filter(user_profile=profile).exists())

    def test_admin_can_record_attendance_from_admin_dashboard(self):
        self.client.login(username="principal", password="AdminPass123!")

        response = self.client.post(
            reverse("take_attendance"),
            {
                "attendance_date": "2026-04-07",
                f"status_{self.student.id}": AttendanceRecord.ABSENT,
            },
        )

        self.assertRedirects(
            response,
            f"{reverse('admin_dashboard')}?attendance_date=2026-04-07",
        )
        self.assertTrue(
            AttendanceRecord.objects.filter(
                student=self.student,
                date="2026-04-07",
                status=AttendanceRecord.ABSENT,
            ).exists()
        )

    def test_admin_dashboard_loads_edit_form_for_selected_user(self):
        self.client.login(username="principal", password="AdminPass123!")

        response = self.client.get(
            reverse("admin_dashboard"),
            {
                "attendance_date": "2026-04-08",
                "edit_user": self.teacher_user.id,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Update teacher1")
        self.assertContains(response, reverse("admin_update_user", args=[self.teacher_user.id]))
        self.assertContains(response, "teacher1@example.com")

    def test_teacher_can_edit_subject_from_dashboard(self):
        self.client.login(username="teacher1", password="TestPass123!")

        response = self.client.post(
            reverse("update_subject", args=[self.subject.id]),
            {
                "attendance_date": "2026-04-08",
                "name": "Advanced Mathematics",
            },
        )

        self.assertRedirects(
            response,
            f"{reverse('teacher_dashboard')}?attendance_date=2026-04-08#subject-management",
            fetch_redirect_response=False,
        )
        self.subject.refresh_from_db()
        self.assertEqual(self.subject.name, "Advanced Mathematics")

    def test_admin_can_delete_subject_without_marks_from_dashboard(self):
        extra_subject = Subject.objects.create(name="Physics")
        self.client.login(username="principal", password="AdminPass123!")

        response = self.client.post(
            reverse("delete_subject", args=[extra_subject.id]),
            {"attendance_date": "2026-04-08"},
        )

        self.assertRedirects(
            response,
            f"{reverse('admin_dashboard')}?attendance_date=2026-04-08#subject-management",
            fetch_redirect_response=False,
        )
        self.assertFalse(Subject.objects.filter(pk=extra_subject.id).exists())

    def test_subject_with_marks_cannot_be_deleted_from_dashboard(self):
        self.client.login(username="teacher1", password="TestPass123!")

        response = self.client.post(
            reverse("delete_subject", args=[self.subject.id]),
            {"attendance_date": "2026-04-08"},
        )

        self.assertRedirects(
            response,
            f"{reverse('teacher_dashboard')}?attendance_date=2026-04-08#subject-management",
            fetch_redirect_response=False,
        )
        self.assertTrue(Subject.objects.filter(pk=self.subject.id).exists())
        follow_response = self.client.get(f"{reverse('teacher_dashboard')}?attendance_date=2026-04-08")
        self.assertContains(follow_response, "Cannot delete Mathematics")

    def test_admin_can_edit_user_from_dashboard(self):
        self.client.login(username="principal", password="AdminPass123!")

        response = self.client.post(
            reverse("admin_update_user", args=[self.teacher_user.id]),
            {
                "attendance_date": "2026-04-08",
                "username": "teacher1_updated",
                "email": "teacher1_updated@example.com",
                "password1": "",
                "password2": "",
                "role": UserProfile.TEACHER,
                "roll_number": "",
                "department": "Mathematics",
                "year": "",
            },
        )

        self.assertRedirects(
            response,
            f"{reverse('admin_dashboard')}?attendance_date=2026-04-08",
        )
        self.teacher_user.refresh_from_db()
        self.teacher_profile.refresh_from_db()
        self.assertEqual(self.teacher_user.username, "teacher1_updated")
        self.assertEqual(self.teacher_user.email, "teacher1_updated@example.com")
        self.assertEqual(self.teacher_profile.department, "Mathematics")

    def test_admin_can_delete_user_from_dashboard(self):
        self.client.login(username="principal", password="AdminPass123!")

        response = self.client.post(
            reverse("admin_delete_user", args=[self.teacher_user.id]),
            {"attendance_date": "2026-04-08"},
        )

        self.assertRedirects(
            response,
            f"{reverse('admin_dashboard')}?attendance_date=2026-04-08",
        )
        self.assertFalse(User.objects.filter(pk=self.teacher_user.id).exists())
