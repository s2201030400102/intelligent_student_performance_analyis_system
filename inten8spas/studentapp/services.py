import json

from django.contrib.auth.models import User
from django.db.models import Count, Q
from django.utils import timezone
from django.utils.dateparse import parse_date

from .models import Attendance, AttendanceRecord, Marks, Student, Subject, Teacher, UserProfile


def resolve_user_role(user):
    if not user.is_authenticated:
        return None

    if user.is_superuser or user.is_staff:
        return UserProfile.ADMIN

    profile = UserProfile.objects.filter(user=user).first()
    if not profile:
        return None

    return profile.role


def get_or_create_profile(user):
    if user.is_superuser or user.is_staff:
        profile, _ = UserProfile.objects.get_or_create(
            user=user,
            defaults={"role": UserProfile.ADMIN},
        )
        return profile

    return UserProfile.objects.filter(user=user).first()


def ensure_role_record(profile):
    if not profile:
        return None

    if profile.role == UserProfile.STUDENT:
        return Student.objects.get_or_create(user_profile=profile)[0]

    if profile.role == UserProfile.TEACHER:
        return Teacher.objects.get_or_create(user_profile=profile)[0]

    if profile.role == UserProfile.ADMIN and not profile.user.is_staff:
        profile.user.is_staff = True
        profile.user.save(update_fields=["is_staff"])

    return None


def sync_user_account(user, role, roll_number=None, department=None, year=None):
    profile, _ = UserProfile.objects.get_or_create(
        user=user,
        defaults={"role": role},
    )
    previous_role = profile.role
    student_record = Student.objects.filter(user_profile=profile).first()
    teacher_record = Teacher.objects.filter(user_profile=profile).first()

    if previous_role == UserProfile.STUDENT and role != UserProfile.STUDENT and student_record:
        has_student_history = (
            Marks.objects.filter(student=student_record).exists()
            or Attendance.objects.filter(student=student_record).exists()
            or AttendanceRecord.objects.filter(student=student_record).exists()
        )
        if has_student_history:
            raise ValueError(
                "This student has academic records, so the role cannot be changed from Student."
            )

    profile.role = role
    profile.roll_number = roll_number if role == UserProfile.STUDENT else None
    profile.department = department or None
    profile.year = year if role == UserProfile.STUDENT else None
    profile.save()

    if role == UserProfile.STUDENT:
        Student.objects.get_or_create(user_profile=profile)
        Teacher.objects.filter(user_profile=profile).delete()
    elif role == UserProfile.TEACHER:
        Teacher.objects.get_or_create(user_profile=profile)
        if student_record:
            student_record.delete()
    else:
        if student_record:
            student_record.delete()
        if teacher_record:
            teacher_record.delete()

    user.is_staff = role == UserProfile.ADMIN or user.is_superuser
    user.save(update_fields=["is_staff"])
    return profile


def get_dashboard_name(role):
    if role == UserProfile.STUDENT:
        return "student_dashboard"
    if role == UserProfile.TEACHER:
        return "teacher_dashboard"
    if role == UserProfile.ADMIN:
        return "admin_dashboard"
    return "login"


def performance_band(score):
    if score >= 80:
        return "Excellent"
    if score >= 60:
        return "Good"
    if score >= 45:
        return "Needs Support"
    return "At Risk"


def prediction_score(average_score, attendance_score):
    score = (average_score * 0.75) + (attendance_score * 0.25)
    return round(min(max(score, 0), 100), 2)


def build_ai_prediction_insight(subject_rows, average_percentage, attendance_percentage):
    subject_count = len(subject_rows)
    subject_percentages = [row["percentage"] for row in subject_rows]
    highest_score = max(subject_percentages, default=average_percentage)
    lowest_score = min(subject_percentages, default=average_percentage)
    score_gap = round(max(highest_score - lowest_score, 0), 2)

    if subject_count > 1:
        consistency_score = round(min(max(100 - (score_gap * 1.35), 45), 98), 2)
    elif average_percentage:
        consistency_score = round(min(max(average_percentage, 55), 92), 2)
    else:
        consistency_score = 52.0

    projected_score = round(
        min(
            max(
                (average_percentage * 0.55)
                + (attendance_percentage * 0.20)
                + (consistency_score * 0.15)
                + (prediction_score(average_percentage, attendance_percentage) * 0.10),
                0,
            ),
            100,
        ),
        2,
    )
    confidence = round(
        min(
            max(
                44
                + (subject_count * 6)
                + (attendance_percentage * 0.18)
                + (consistency_score * 0.12)
                - (score_gap * 0.20),
                35,
            ),
            98,
        ),
        2,
    )

    stability_signal = (attendance_percentage - 75) + ((consistency_score - 70) * 0.6)
    if stability_signal >= 12:
        trend = "Rising"
    elif stability_signal <= -8:
        trend = "Watchlist"
    else:
        trend = "Stable"

    if not subject_rows:
        summary = (
            "The AI forecast is provisional because marks are limited. Once teachers upload more subjects, "
            "the prediction will become more accurate."
        )
    elif projected_score >= 80 and attendance_percentage >= 80:
        summary = (
            "The AI forecast expects strong performance in the next assessment cycle if your current study "
            "rhythm and attendance stay consistent."
        )
    elif projected_score >= 60:
        summary = (
            "The AI forecast sees steady progress, but one or two focused improvements could still move you "
            "into a stronger scoring band."
        )
    else:
        summary = (
            "The AI forecast has flagged a support risk. Small weekly gains in attendance and your weakest "
            "subject should improve the next result fastest."
        )

    focus_points = []
    if attendance_percentage < 75:
        focus_points.append(
            f"Attendance is {attendance_percentage}%, so raising it above 75% should improve the forecast quickly."
        )
    if subject_rows and score_gap >= 15:
        focus_points.append(
            f"Your subject spread is {score_gap} points, which suggests uneven performance between subjects."
        )
    if lowest_score and lowest_score < 60 and subject_rows:
        weakest_subject = min(subject_rows, key=lambda item: item["percentage"])
        focus_points.append(
            f"{weakest_subject['subject']} is the main recovery area at {weakest_subject['percentage']}%."
        )
    if not focus_points:
        focus_points.append(
            "Your academic and attendance patterns are balanced, so consistent revision should sustain this forecast."
        )
    if subject_count < 3:
        focus_points.append(
            "More subject results will give the AI model a broader evidence base and a more stable confidence score."
        )

    if projected_score < 60:
        milestone_label = "Target for Good"
        milestone_score = 60
    elif projected_score < 80:
        milestone_label = "Target for Excellent"
        milestone_score = 80
    else:
        milestone_label = "Target for Distinction"
        milestone_score = 90

    return {
        "score": projected_score,
        "confidence": confidence,
        "band": performance_band(projected_score),
        "trend": trend,
        "consistency_score": consistency_score,
        "score_gap": score_gap,
        "summary": summary,
        "focus_points": focus_points[:3],
        "data_points": subject_count,
        "milestone_label": milestone_label,
        "milestone_score": milestone_score,
    }


def normalize_attendance_date(value=None):
    if value is None:
        return timezone.localdate()

    if hasattr(value, "isoformat"):
        return value

    parsed = parse_date(str(value))
    return parsed or timezone.localdate()


def get_student_attendance_snapshot(student):
    attendance = Attendance.objects.filter(student=student).order_by("-id").first()
    latest_record = (
        AttendanceRecord.objects.filter(student=student)
        .order_by("-date")
        .values_list("date", flat=True)
        .first()
    )

    if attendance:
        total_classes = attendance.total_classes
        attended_classes = attendance.attended_classes
    else:
        record_summary = AttendanceRecord.objects.filter(student=student).aggregate(
            total=Count("id"),
            attended=Count("id", filter=Q(status=AttendanceRecord.PRESENT)),
        )
        total_classes = record_summary["total"] or 0
        attended_classes = record_summary["attended"] or 0

    percentage = round((attended_classes / total_classes) * 100, 2) if total_classes else 0

    return {
        "total_classes": total_classes,
        "attended_classes": attended_classes,
        "attendance_percentage": percentage,
        "last_attendance_date": latest_record,
    }


def apply_attendance_status(student, attendance_date, status):
    attendance_date = normalize_attendance_date(attendance_date)
    record, created = AttendanceRecord.objects.get_or_create(
        student=student,
        date=attendance_date,
        defaults={"status": status},
    )
    attendance, _ = Attendance.objects.get_or_create(
        student=student,
        defaults={"total_classes": 0, "attended_classes": 0},
    )

    if created:
        attendance.total_classes += 1
        if status == AttendanceRecord.PRESENT:
            attendance.attended_classes += 1
        attendance.save(update_fields=["total_classes", "attended_classes"])
        return record

    previous_status = record.status
    if previous_status != status:
        if previous_status == AttendanceRecord.PRESENT and attendance.attended_classes > 0:
            attendance.attended_classes -= 1
        if status == AttendanceRecord.PRESENT:
            attendance.attended_classes += 1
        attendance.save(update_fields=["attended_classes"])
        record.status = status
        record.save(update_fields=["status"])

    return record


def build_student_summary(student):
    marks = list(
        Marks.objects.filter(student=student)
        .select_related("subject")
        .order_by("subject__name", "id")
    )
    attendance_snapshot = get_student_attendance_snapshot(student)

    subject_rows = []
    percentages = []

    for mark in marks:
        percentage = mark.percentage()
        percentages.append(percentage)
        subject_rows.append(
            {
                "subject": mark.subject.name,
                "marks_obtained": round(mark.marks_obtained, 2),
                "max_marks": round(mark.max_marks, 2),
                "percentage": percentage,
            }
        )

    average_percentage = round(sum(percentages) / len(percentages), 2) if percentages else 0
    attendance_percentage = attendance_snapshot["attendance_percentage"]
    prediction_inputs = {
        "theory": average_percentage,
        "practical": average_percentage,
        "extraActivity": round(min(max((average_percentage * 0.45) + (attendance_percentage * 0.55), 35), 100), 2),
        "attendance": attendance_percentage,
    }
    ai_prediction = build_ai_prediction_insight(subject_rows, average_percentage, attendance_percentage)
    predicted_score = ai_prediction["score"]
    top_subject = max(subject_rows, key=lambda item: item["percentage"], default=None)
    weakest_subject = min(subject_rows, key=lambda item: item["percentage"], default=None)
    risk_flag = average_percentage < 50 or attendance_percentage < 75

    recommendations = []
    if not subject_rows:
        recommendations.append("Ask your teacher to upload marks so your dashboard can start tracking progress.")
    if attendance_percentage and attendance_percentage < 75:
        recommendations.append("Attendance is below the safe threshold. Aim for at least 75 percent attendance.")
    if weakest_subject:
        recommendations.append(f"Spend extra revision time on {weakest_subject['subject']} this week.")
    if average_percentage >= 75:
        recommendations.append("You are performing well. Keep the same study rhythm and review before every assessment.")
    elif average_percentage:
        recommendations.append("Focus on short daily study sessions and track improvement subject by subject.")

    recommendations = recommendations[:3]

    return {
        "student": student,
        "subject_rows": subject_rows,
        "average_percentage": average_percentage,
        "attendance_percentage": attendance_percentage,
        "attendance_total_classes": attendance_snapshot["total_classes"],
        "attendance_attended_classes": attendance_snapshot["attended_classes"],
        "last_attendance_date": attendance_snapshot["last_attendance_date"],
        "predicted_score": predicted_score,
        "prediction_band": ai_prediction["band"],
        "prediction_confidence": ai_prediction["confidence"],
        "prediction_trend": ai_prediction["trend"],
        "prediction_consistency_score": ai_prediction["consistency_score"],
        "prediction_score_gap": ai_prediction["score_gap"],
        "prediction_summary": ai_prediction["summary"],
        "prediction_focus_points": ai_prediction["focus_points"],
        "prediction_data_points": ai_prediction["data_points"],
        "prediction_milestone_label": ai_prediction["milestone_label"],
        "prediction_milestone_score": ai_prediction["milestone_score"],
        "performance_label": performance_band(average_percentage),
        "risk_flag": risk_flag,
        "risk_label": "At Risk" if risk_flag else "On Track",
        "top_subject": top_subject,
        "weakest_subject": weakest_subject,
        "recommendations": recommendations,
        "prediction_inputs_json": json.dumps(prediction_inputs),
        "chart_labels": json.dumps([row["subject"] for row in subject_rows]),
        "chart_scores": json.dumps([row["percentage"] for row in subject_rows]),
    }


def build_teacher_summary(selected_date=None):
    selected_date = normalize_attendance_date(selected_date)
    students = list(Student.objects.select_related("user_profile__user").order_by("user_profile__user__username"))
    subjects = list(Subject.objects.order_by("name"))
    attendance_status_map = dict(
        AttendanceRecord.objects.filter(date=selected_date).values_list("student_id", "status")
    )

    student_rows = []
    for student in students:
        summary = build_student_summary(student)
        profile = student.user_profile
        student_rows.append(
            {
                "id": student.id,
                "name": student.name,
                "roll_number": profile.roll_number or "N/A",
                "department": profile.department or "N/A",
                "year": profile.year or "N/A",
                "average_percentage": summary["average_percentage"],
                "attendance_percentage": summary["attendance_percentage"],
                "attendance_total_classes": summary["attendance_total_classes"],
                "attendance_attended_classes": summary["attendance_attended_classes"],
                "performance_label": summary["performance_label"],
                "risk_flag": summary["risk_flag"],
                "current_attendance_status": attendance_status_map.get(student.id, ""),
            }
        )

    tracked_students = [row for row in student_rows if row["average_percentage"] or row["attendance_percentage"]]
    class_average = (
        round(
            sum(row["average_percentage"] for row in tracked_students) / len(tracked_students),
            2,
        )
        if tracked_students
        else 0
    )
    class_attendance = (
        round(
            sum(row["attendance_percentage"] for row in tracked_students) / len(tracked_students),
            2,
        )
        if tracked_students
        else 0
    )
    at_risk_students = [row for row in student_rows if row["risk_flag"]]
    top_performer = max(student_rows, key=lambda row: row["average_percentage"], default=None)

    selected_date_records = AttendanceRecord.objects.filter(date=selected_date)
    present_count = selected_date_records.filter(status=AttendanceRecord.PRESENT).count()
    absent_count = selected_date_records.filter(status=AttendanceRecord.ABSENT).count()
    marked_count = present_count + absent_count
    attendance_completion = round((marked_count / len(students)) * 100, 2) if students else 0
    attendance_rate_for_day = round((present_count / marked_count) * 100, 2) if marked_count else 0

    recent_attendance_rows = []
    recent_attendance = (
        AttendanceRecord.objects.values("date")
        .annotate(
            total=Count("id"),
            present=Count("id", filter=Q(status=AttendanceRecord.PRESENT)),
            absent=Count("id", filter=Q(status=AttendanceRecord.ABSENT)),
        )
        .order_by("-date")[:7]
    )
    for row in recent_attendance:
        total = row["total"] or 0
        recent_attendance_rows.append(
            {
                "date": row["date"],
                "present": row["present"],
                "absent": row["absent"],
                "attendance_rate": round((row["present"] / total) * 100, 2) if total else 0,
            }
        )

    subject_rows = []
    for subject in subjects:
        subject_marks = list(Marks.objects.filter(subject=subject).select_related("student__user_profile__user"))
        percentages = [mark.percentage() for mark in subject_marks]
        subject_rows.append(
            {
                "id": subject.id,
                "name": subject.name,
                "average_percentage": round(sum(percentages) / len(percentages), 2) if percentages else 0,
                "entries": len(percentages),
            }
        )

    return {
        "students": student_rows,
        "subjects": subjects,
        "total_students": len(students),
        "total_subjects": len(subjects),
        "class_average": class_average,
        "class_attendance": class_attendance,
        "at_risk_count": len(at_risk_students),
        "at_risk_students": at_risk_students,
        "selected_attendance_date": selected_date,
        "attendance_present_count": present_count,
        "attendance_absent_count": absent_count,
        "attendance_marked_count": marked_count,
        "attendance_completion": attendance_completion,
        "attendance_rate_for_day": attendance_rate_for_day,
        "recent_attendance_rows": recent_attendance_rows,
        "top_performer": top_performer,
        "subject_rows": subject_rows,
        "subject_chart_labels": json.dumps([row["name"] for row in subject_rows]),
        "subject_chart_scores": json.dumps([row["average_percentage"] for row in subject_rows]),
    }


def build_admin_summary(selected_date=None):
    teacher_summary = build_teacher_summary(selected_date)

    profiles = list(UserProfile.objects.select_related("user").order_by("user__username"))
    managed_user_ids = {profile.user_id for profile in profiles}
    staff_without_profiles = list(
        User.objects.filter(is_staff=True).exclude(id__in=managed_user_ids).order_by("username")
    )

    users = []
    for profile in profiles:
        users.append(
            {
                "id": profile.user.id,
                "name": profile.user.get_full_name() or profile.user.username,
                "username": profile.user.username,
                "email": profile.user.email or "N/A",
                "role": profile.get_role_display(),
                "role_value": profile.role,
                "department": profile.department or "N/A",
                "year": profile.year or "N/A",
                "is_superuser": profile.user.is_superuser,
            }
        )

    for user in staff_without_profiles:
        users.append(
            {
                "id": user.id,
                "name": user.get_full_name() or user.username,
                "username": user.username,
                "email": user.email or "N/A",
                "role": "Admin",
                "role_value": UserProfile.ADMIN,
                "department": "N/A",
                "year": "N/A",
                "is_superuser": user.is_superuser,
            }
        )

    role_counts = {
        "Students": UserProfile.objects.filter(role=UserProfile.STUDENT).count(),
        "Teachers": UserProfile.objects.filter(role=UserProfile.TEACHER).count(),
        "Admins": UserProfile.objects.filter(role=UserProfile.ADMIN).count() + len(staff_without_profiles),
    }

    return {
        "total_users": len(users),
        "student_count": role_counts["Students"],
        "teacher_count": role_counts["Teachers"],
        "admin_count": role_counts["Admins"],
        "average_score": teacher_summary["class_average"],
        "risk_students": teacher_summary["at_risk_count"],
        "at_risk_students": teacher_summary["at_risk_students"],
        "top_student": teacher_summary["top_performer"],
        "students": teacher_summary["students"],
        "total_students": teacher_summary["total_students"],
        "total_subjects": teacher_summary["total_subjects"],
        "class_average": teacher_summary["class_average"],
        "class_attendance": teacher_summary["class_attendance"],
        "selected_attendance_date": teacher_summary["selected_attendance_date"],
        "attendance_present_count": teacher_summary["attendance_present_count"],
        "attendance_absent_count": teacher_summary["attendance_absent_count"],
        "attendance_marked_count": teacher_summary["attendance_marked_count"],
        "attendance_completion": teacher_summary["attendance_completion"],
        "attendance_rate_for_day": teacher_summary["attendance_rate_for_day"],
        "recent_attendance_rows": teacher_summary["recent_attendance_rows"],
        "subjects": teacher_summary["subject_rows"],
        "subject_rows": teacher_summary["subject_rows"],
        "users": users,
        "role_chart_labels": json.dumps(list(role_counts.keys())),
        "role_chart_scores": json.dumps(list(role_counts.values())),
        "subject_chart_labels": teacher_summary["subject_chart_labels"],
        "subject_chart_scores": teacher_summary["subject_chart_scores"],
    }
