from django.contrib import admin

from .models import Attendance, AttendanceRecord, Marks, Student, Subject, Teacher, UserProfile


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "roll_number", "department", "year")
    list_filter = ("role", "department", "year")
    search_fields = ("user__username", "user__email", "roll_number", "department")


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ("id", "user_profile")
    search_fields = ("user_profile__user__username", "user_profile__roll_number")


@admin.register(Teacher)
class TeacherAdmin(admin.ModelAdmin):
    list_display = ("id", "user_profile")
    search_fields = ("user_profile__user__username", "user_profile__department")


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ("id", "name")
    search_fields = ("name",)


@admin.register(Marks)
class MarksAdmin(admin.ModelAdmin):
    list_display = ("student", "subject", "marks_obtained", "max_marks")
    list_filter = ("subject",)
    search_fields = ("student__user_profile__user__username", "subject__name")


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ("student", "total_classes", "attended_classes", "updated_at")
    search_fields = ("student__user_profile__user__username",)


@admin.register(AttendanceRecord)
class AttendanceRecordAdmin(admin.ModelAdmin):
    list_display = ("student", "date", "status", "marked_at")
    list_filter = ("date", "status")
    search_fields = ("student__user_profile__user__username",)
