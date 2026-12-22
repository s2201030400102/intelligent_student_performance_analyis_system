import json
from functools import wraps
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from inten8spas.forms import (
    LoginForm,
    ManagedUserForm,
    ManagedUserUpdateForm,
    MarksEntryForm,
    RegisterForm,
    SubjectForm,
)

from .models import AttendanceRecord, Marks, Student, Subject, UserProfile
from .services import (
    apply_attendance_status,
    build_admin_summary,
    build_student_summary,
    build_teacher_summary,
    ensure_role_record,
    get_dashboard_name,
    get_or_create_profile,
    normalize_attendance_date,
    prediction_score,
    resolve_user_role,
    sync_user_account,
)


def redirect_to_dashboard(request, role=None, selected_date=None, fragment=None, **query_params):
    resolved_role = role or resolve_user_role(request.user)
    target = reverse(get_dashboard_name(resolved_role))
    params = {}

    if selected_date is not None and resolved_role in {UserProfile.TEACHER, UserProfile.ADMIN}:
        params["attendance_date"] = normalize_attendance_date(selected_date).isoformat()

    for key, value in query_params.items():
        if value not in (None, ""):
            params[key] = value

    if params:
        target = f"{target}?{urlencode(params)}"
    if fragment:
        target = f"{target}#{fragment}"
    return redirect(target)


def role_required(*allowed_roles):
    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def wrapped_view(request, *args, **kwargs):
            role = resolve_user_role(request.user)
            if role in allowed_roles:
                return view_func(request, *args, **kwargs)

            messages.error(request, "You do not have permission to open that page.")
            if role:
                return redirect(get_dashboard_name(role))
            return redirect("login")

        return wrapped_view

    return decorator


def home_page(request):
    if request.user.is_authenticated:
        return redirect_to_dashboard(request)
    return render(request, "landing.html")


def about_page(request):
    return render(request, "about_system.html")


def register_user(request):
    if request.user.is_authenticated:
        return redirect_to_dashboard(request)

    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                user = User.objects.create_user(
                    username=form.cleaned_data["username"],
                    email=form.cleaned_data["email"],
                    password=form.cleaned_data["password1"],
                )

                profile = UserProfile.objects.create(
                    user=user,
                    role=form.cleaned_data["role"],
                    roll_number=form.cleaned_data.get("roll_number") or None,
                    department=form.cleaned_data.get("department") or None,
                    year=form.cleaned_data.get("year") or None,
                )
                ensure_role_record(profile)

            messages.success(request, "Account created successfully. You can now sign in.")
            return redirect("login")
    else:
        form = RegisterForm()

    return render(request, "register.html", {"form": form})


def login_user(request):
    if request.user.is_authenticated:
        return redirect_to_dashboard(request)

    if request.method == "POST":
        form = LoginForm(request.POST)
        if form.is_valid():
            identifier = form.cleaned_data["identifier"].strip()
            password = form.cleaned_data["password"]
            selected_role = form.cleaned_data["role"]

            user_obj = (
                User.objects.filter(username__iexact=identifier).first()
                or User.objects.filter(email__iexact=identifier).first()
            )

            if not user_obj:
                messages.error(request, "No account matches that username or email.")
            else:
                user = authenticate(request, username=user_obj.username, password=password)
                if not user:
                    messages.error(request, "Invalid password.")
                else:
                    profile = get_or_create_profile(user)
                    actual_role = resolve_user_role(user)

                    if not actual_role or (profile is None and actual_role != UserProfile.ADMIN):
                        messages.error(request, "This account does not have a role assigned yet.")
                    elif actual_role != selected_role:
                        messages.error(
                            request,
                            f"This account is registered as {actual_role.title()}, not {selected_role.title()}.",
                        )
                    else:
                        ensure_role_record(profile)
                        login(request, user)
                        messages.success(request, f"Welcome back, {user.username}.")
                        return redirect(get_dashboard_name(actual_role))
    else:
        form = LoginForm()

    return render(request, "login.html", {"form": form})


@login_required
def logout_user(request):
    logout(request)
    messages.success(request, "You have been signed out.")
    return redirect("login")


@login_required
def dashboard_router(request):
    return redirect_to_dashboard(request)


def build_teacher_dashboard_context(request, selected_date=None, edit_subject=None, edit_subject_form=None):
    selected_date = normalize_attendance_date(selected_date)
    context = {
        **build_teacher_summary(selected_date),
        "marks_form": MarksEntryForm(),
        "subject_form": SubjectForm(),
        "edit_subject": edit_subject,
        "edit_subject_form": edit_subject_form,
        "editing_subject_id": edit_subject.id if edit_subject else None,
    }
    return context


def build_admin_dashboard_context(
    request,
    selected_date=None,
    edit_user=None,
    edit_user_form=None,
    edit_subject=None,
    edit_subject_form=None,
):
    selected_date = normalize_attendance_date(selected_date)
    context = {
        **build_admin_summary(selected_date),
        "managed_user_form": ManagedUserForm(),
        "marks_form": MarksEntryForm(),
        "subject_form": SubjectForm(),
        "edit_user": edit_user,
        "edit_user_form": edit_user_form,
        "editing_user_id": edit_user.id if edit_user else None,
        "edit_subject": edit_subject,
        "edit_subject_form": edit_subject_form,
        "editing_subject_id": edit_subject.id if edit_subject else None,
    }
    return context


def build_managed_user_initial(user):
    profile = UserProfile.objects.filter(user=user).first()
    return {
        "role": profile.role if profile else resolve_user_role(user),
        "roll_number": profile.roll_number if profile else "",
        "department": profile.department if profile else "",
        "year": profile.year if profile else "",
    }


def build_subject_edit_state(request, subject_id):
    if not subject_id:
        return None, None

    subject = Subject.objects.filter(pk=subject_id).first()
    if not subject:
        messages.error(request, "The selected subject could not be found.")
        return None, None

    return subject, SubjectForm(instance=subject)


@role_required(UserProfile.STUDENT)
def student_dashboard(request):
    profile = get_or_create_profile(request.user)
    student = ensure_role_record(profile)
    summary = build_student_summary(student)

    context = {
        "profile": profile,
        **summary,
    }
    return render(request, "student_portal.html", context)


@role_required(UserProfile.TEACHER)
def teacher_dashboard(request):
    selected_date = normalize_attendance_date(request.GET.get("attendance_date"))
    edit_subject, edit_subject_form = build_subject_edit_state(request, request.GET.get("edit_subject"))
    context = build_teacher_dashboard_context(
        request,
        selected_date=selected_date,
        edit_subject=edit_subject,
        edit_subject_form=edit_subject_form,
    )
    return render(request, "teacher_portal.html", context)


@role_required(UserProfile.ADMIN)
def admin_dashboard(request):
    selected_date = normalize_attendance_date(request.GET.get("attendance_date"))
    edit_user = None
    edit_user_form = None
    edit_user_id = request.GET.get("edit_user")
    if edit_user_id:
        edit_user = User.objects.filter(pk=edit_user_id).first()
        if edit_user:
            edit_user_form = ManagedUserUpdateForm(
                instance=edit_user,
                initial=build_managed_user_initial(edit_user),
            )
        else:
            messages.error(request, "The selected user could not be found.")
    edit_subject, edit_subject_form = build_subject_edit_state(request, request.GET.get("edit_subject"))

    context = build_admin_dashboard_context(
        request,
        selected_date=selected_date,
        edit_user=edit_user,
        edit_user_form=edit_user_form,
        edit_subject=edit_subject,
        edit_subject_form=edit_subject_form,
    )
    return render(request, "admin_portal.html", context)


@role_required(UserProfile.ADMIN)
def admin_create_user(request):
    if request.method != "POST":
        return redirect("admin_dashboard")

    form = ManagedUserForm(request.POST)
    if form.is_valid():
        with transaction.atomic():
            user = User.objects.create_user(
                username=form.cleaned_data["username"],
                email=form.cleaned_data["email"],
                password=form.cleaned_data["password1"],
            )
            profile = UserProfile.objects.create(
                user=user,
                role=form.cleaned_data["role"],
                roll_number=form.cleaned_data.get("roll_number") or None,
                department=form.cleaned_data.get("department") or None,
                year=form.cleaned_data.get("year") or None,
            )
            ensure_role_record(profile)
            if profile.role == UserProfile.ADMIN and not user.is_staff:
                user.is_staff = True
                user.save(update_fields=["is_staff"])

        messages.success(request, f"Account created for {user.username}.")
    else:
        for field_errors in form.errors.values():
            for error in field_errors:
                messages.error(request, error)

    return redirect("admin_dashboard")


@role_required(UserProfile.ADMIN)
def admin_update_user(request, user_id):
    if request.method != "POST":
        return redirect("admin_dashboard")

    user = get_object_or_404(User, pk=user_id)
    selected_date = normalize_attendance_date(request.POST.get("attendance_date"))
    form = ManagedUserUpdateForm(
        request.POST,
        instance=user,
        initial=build_managed_user_initial(user),
    )

    if form.is_valid():
        requested_role = form.cleaned_data["role"]
        if user.pk == request.user.pk and requested_role != UserProfile.ADMIN:
            messages.error(request, "You cannot remove the admin role from the account you are currently using.")
        elif user.is_superuser and requested_role != UserProfile.ADMIN:
            messages.error(request, "Superuser accounts must remain in the admin role.")
        else:
            try:
                with transaction.atomic():
                    user.username = form.cleaned_data["username"]
                    user.email = form.cleaned_data["email"]
                    if form.cleaned_data.get("password1"):
                        user.set_password(form.cleaned_data["password1"])
                    user.save()
                    sync_user_account(
                        user,
                        requested_role,
                        roll_number=form.cleaned_data.get("roll_number"),
                        department=form.cleaned_data.get("department"),
                        year=form.cleaned_data.get("year"),
                    )
            except ValueError as exc:
                messages.error(request, str(exc))
            else:
                if user.pk == request.user.pk and form.cleaned_data.get("password1"):
                    update_session_auth_hash(request, user)
                messages.success(request, f"Updated {user.username} successfully.")
                return redirect(f"{reverse('admin_dashboard')}?attendance_date={selected_date.isoformat()}")
    else:
        for field_errors in form.errors.values():
            for error in field_errors:
                messages.error(request, error)

    context = build_admin_dashboard_context(
        request,
        selected_date=selected_date,
        edit_user=user,
        edit_user_form=form,
    )
    return render(request, "admin_portal.html", context)


@role_required(UserProfile.ADMIN)
def admin_delete_user(request, user_id):
    if request.method != "POST":
        return redirect("admin_dashboard")

    user = get_object_or_404(User, pk=user_id)
    selected_date = normalize_attendance_date(request.POST.get("attendance_date"))

    if user.pk == request.user.pk:
        messages.error(request, "You cannot delete the account you are currently using.")
    elif user.is_superuser:
        messages.error(request, "Superuser accounts cannot be deleted from this dashboard.")
    else:
        username = user.username
        user.delete()
        messages.success(request, f"Deleted {username} successfully.")

    return redirect(f"{reverse('admin_dashboard')}?attendance_date={selected_date.isoformat()}")


@role_required(UserProfile.TEACHER, UserProfile.ADMIN)
def add_subject(request):
    if request.method != "POST":
        return redirect_to_dashboard(request)

    selected_date = request.POST.get("attendance_date")
    form = SubjectForm(request.POST)
    if form.is_valid():
        form.save()
        messages.success(request, "Subject created successfully.")
    else:
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)

    return redirect_to_dashboard(request, selected_date=selected_date, fragment="subject-management")


@role_required(UserProfile.TEACHER, UserProfile.ADMIN)
def update_subject(request, subject_id):
    if request.method != "POST":
        return redirect_to_dashboard(request)

    selected_date = normalize_attendance_date(request.POST.get("attendance_date"))
    subject = get_object_or_404(Subject, pk=subject_id)
    form = SubjectForm(request.POST, instance=subject)

    if form.is_valid():
        form.save()
        messages.success(request, "Subject updated successfully.")
        return redirect_to_dashboard(request, selected_date=selected_date, fragment="subject-management")

    for errors in form.errors.values():
        for error in errors:
            messages.error(request, error)

    role = resolve_user_role(request.user)
    if role == UserProfile.ADMIN:
        context = build_admin_dashboard_context(
            request,
            selected_date=selected_date,
            edit_subject=subject,
            edit_subject_form=form,
        )
        return render(request, "admin_portal.html", context)

    context = build_teacher_dashboard_context(
        request,
        selected_date=selected_date,
        edit_subject=subject,
        edit_subject_form=form,
    )
    return render(request, "teacher_portal.html", context)


@role_required(UserProfile.TEACHER, UserProfile.ADMIN)
def delete_subject(request, subject_id):
    if request.method != "POST":
        return redirect_to_dashboard(request)

    selected_date = normalize_attendance_date(request.POST.get("attendance_date"))
    subject = get_object_or_404(Subject, pk=subject_id)
    marks_entries = Marks.objects.filter(subject=subject).count()

    if marks_entries:
        messages.error(
            request,
            f"Cannot delete {subject.name} because {marks_entries} mark record(s) are linked to it.",
        )
    else:
        subject_name = subject.name
        subject.delete()
        messages.success(request, f"Deleted subject {subject_name} successfully.")

    return redirect_to_dashboard(request, selected_date=selected_date, fragment="subject-management")


@role_required(UserProfile.TEACHER, UserProfile.ADMIN)
def add_marks(request):
    if request.method != "POST":
        return redirect_to_dashboard(request)

    selected_date = request.POST.get("attendance_date")
    form = MarksEntryForm(request.POST)
    if form.is_valid():
        student = form.cleaned_data["student"]
        subject = form.cleaned_data["subject"]
        marks_record = Marks.objects.filter(student=student, subject=subject).order_by("id").first()

        if marks_record:
            marks_record.marks_obtained = form.cleaned_data["marks_obtained"]
            marks_record.max_marks = form.cleaned_data["max_marks"]
            marks_record.save(update_fields=["marks_obtained", "max_marks"])
            messages.success(request, "Marks updated successfully.")
        else:
            Marks.objects.create(
                student=student,
                subject=subject,
                marks_obtained=form.cleaned_data["marks_obtained"],
                max_marks=form.cleaned_data["max_marks"],
            )
            messages.success(request, "Marks added successfully.")
    else:
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)

    return redirect_to_dashboard(request, selected_date=selected_date)


@role_required(UserProfile.TEACHER, UserProfile.ADMIN)
def take_attendance(request):
    if request.method != "POST":
        return redirect_to_dashboard(request)

    selected_date = normalize_attendance_date(request.POST.get("attendance_date"))
    students = list(Student.objects.select_related("user_profile__user").order_by("user_profile__user__username"))

    if not students:
        messages.error(request, "Add students first before recording attendance.")
        return redirect_to_dashboard(request, selected_date=selected_date)

    selected_statuses = []
    for student in students:
        status = request.POST.get(f"status_{student.id}")
        if status not in {AttendanceRecord.PRESENT, AttendanceRecord.ABSENT}:
            messages.error(request, "Choose present or absent for every student before saving.")
            return redirect_to_dashboard(request, selected_date=selected_date)
        selected_statuses.append((student, status))

    with transaction.atomic():
        for student, status in selected_statuses:
            apply_attendance_status(student, selected_date, status)

    messages.success(request, f"Attendance saved for {selected_date.strftime('%d %b %Y')}.")
    return redirect_to_dashboard(request, selected_date=selected_date)


@role_required(UserProfile.STUDENT)
def prediction_page(request):
    profile = get_or_create_profile(request.user)
    student = ensure_role_record(profile)
    summary = build_student_summary(student)

    context = {
        **summary,
        "initial_inputs": summary["prediction_inputs_json"],
    }
    return render(request, "student_prediction.html", context)


@role_required(UserProfile.STUDENT)
def predict_performance(request):
    if request.method != "POST":
        return JsonResponse({"error": "Only POST requests are allowed."}, status=405)

    try:
        data = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON payload."}, status=400)

    def parse_score(value):
        try:
            return float(value or 0)
        except (TypeError, ValueError):
            return 0

    theory = parse_score(data.get("theory"))
    practical = parse_score(data.get("practical"))
    extra_activity = parse_score(data.get("extraActivity"))
    attendance = parse_score(data.get("attendance"))

    average_score = round((theory + practical + extra_activity) / 3, 2)
    confidence = prediction_score(average_score, attendance)

    if confidence >= 80:
        band = "Excellent"
    elif confidence >= 60:
        band = "Good"
    elif confidence >= 45:
        band = "Needs Support"
    else:
        band = "At Risk"

    return JsonResponse(
        {
            "confidence": confidence,
            "average_score": average_score,
            "band": band,
        }
    )
