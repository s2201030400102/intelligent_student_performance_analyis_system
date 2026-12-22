from django.contrib.auth.models import User
from django.db import models


class UserProfile(models.Model):
    STUDENT = "student"
    TEACHER = "teacher"
    ADMIN = "admin"

    ROLE_CHOICES = (
        (STUDENT, "Student"),
        (TEACHER, "Teacher"),
        (ADMIN, "Admin"),
    )

    user = models.OneToOneField(User, on_delete=models.CASCADE)
    role = models.CharField(max_length=10, choices=ROLE_CHOICES)

    roll_number = models.CharField(max_length=20, null=True, blank=True)
    department = models.CharField(max_length=100, null=True, blank=True)
    year = models.IntegerField(null=True, blank=True)

    def __str__(self):
        return f"{self.user.username} - {self.get_role_display()}"


# ✅ Student Model
class Student(models.Model):
    user_profile = models.OneToOneField(UserProfile, on_delete=models.CASCADE)

    def __str__(self):
        return self.user_profile.user.get_full_name() or self.user_profile.user.username

    @property
    def name(self):
        return self.user_profile.user.get_full_name() or self.user_profile.user.username


# ✅ Teacher Model
class Teacher(models.Model):
    user_profile = models.OneToOneField(UserProfile, on_delete=models.CASCADE)

    def __str__(self):
        return self.user_profile.user.get_full_name() or self.user_profile.user.username

    @property
    def name(self):
        return self.user_profile.user.get_full_name() or self.user_profile.user.username


# ✅ Subject Model (5 subjects)
class Subject(models.Model):
    name = models.CharField(max_length=100)

    def __str__(self):
        return self.name


# ✅ Marks Model (linked to Student & Subject)
class Marks(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE)
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE)

    marks_obtained = models.FloatField()
    max_marks = models.FloatField(default=100)

    def __str__(self):
        return f"{self.student} - {self.subject} : {self.marks_obtained}"

    def percentage(self):
        if self.max_marks == 0:
            return 0
        return round((self.marks_obtained / self.max_marks) * 100, 2)


# ✅ Attendance Model
class Attendance(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE)
    total_classes = models.PositiveIntegerField(default=0)
    attended_classes = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    def attendance_percentage(self):
        if self.total_classes == 0:
            return 0
        return round((self.attended_classes / self.total_classes) * 100, 2)

    def __str__(self):
        return f"{self.student} - {self.attended_classes}/{self.total_classes}"


class AttendanceRecord(models.Model):
    PRESENT = "present"
    ABSENT = "absent"

    STATUS_CHOICES = (
        (PRESENT, "Present"),
        (ABSENT, "Absent"),
    )

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="attendance_records")
    date = models.DateField()
    status = models.CharField(max_length=10, choices=STATUS_CHOICES)
    marked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-date", "student__user_profile__user__username")
        unique_together = ("student", "date")

    def __str__(self):
        return f"{self.student} - {self.date} - {self.get_status_display()}"
