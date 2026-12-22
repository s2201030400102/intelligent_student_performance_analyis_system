from django import forms
from django.contrib.auth.models import User

from studentapp.models import Student, Subject, UserProfile


FIELD_CLASS = (
    "w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-slate-900 "
    "shadow-sm outline-none transition focus:border-emerald-500 focus:ring-4 "
    "focus:ring-emerald-100"
)


class StyledFormMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            existing_classes = field.widget.attrs.get("class", "")
            field.widget.attrs["class"] = f"{existing_classes} {FIELD_CLASS}".strip()


class StudentChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        profile = obj.user_profile
        name = obj.name
        roll_number = profile.roll_number or "No roll number"
        return f"{name} ({roll_number})"


class SubjectChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return obj.name


class RegisterForm(StyledFormMixin, forms.ModelForm):
    password1 = forms.CharField(
        label="Password",
        widget=forms.PasswordInput(attrs={"placeholder": "Create a password"}),
    )
    password2 = forms.CharField(
        label="Confirm password",
        widget=forms.PasswordInput(attrs={"placeholder": "Confirm your password"}),
    )
    role = forms.ChoiceField(choices=UserProfile.ROLE_CHOICES)
    roll_number = forms.CharField(required=False)
    department = forms.CharField(required=False)
    year = forms.IntegerField(required=False, min_value=1, max_value=8)

    class Meta:
        model = User
        fields = ["username", "email"]
        widgets = {
            "username": forms.TextInput(attrs={"placeholder": "Choose a username"}),
            "email": forms.EmailInput(attrs={"placeholder": "Enter your email address"}),
        }

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email address already exists.")
        return email

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("This username is already taken.")
        return username

    def clean(self):
        cleaned_data = super().clean()
        password1 = cleaned_data.get("password1")
        password2 = cleaned_data.get("password2")
        role = cleaned_data.get("role")

        if password1 and password2 and password1 != password2:
            self.add_error("password2", "Passwords do not match.")

        if role == UserProfile.STUDENT:
            if not cleaned_data.get("roll_number"):
                self.add_error("roll_number", "Roll number is required for student accounts.")
            if not cleaned_data.get("department"):
                self.add_error("department", "Department is required for student accounts.")
            if not cleaned_data.get("year"):
                self.add_error("year", "Year is required for student accounts.")

        return cleaned_data


class ManagedUserForm(StyledFormMixin, forms.ModelForm):
    password1 = forms.CharField(
        label="Password",
        widget=forms.PasswordInput(attrs={"placeholder": "Create a password"}),
    )
    password2 = forms.CharField(
        label="Confirm password",
        widget=forms.PasswordInput(attrs={"placeholder": "Confirm password"}),
    )
    role = forms.ChoiceField(choices=UserProfile.ROLE_CHOICES)
    roll_number = forms.CharField(required=False)
    department = forms.CharField(required=False)
    year = forms.IntegerField(required=False, min_value=1, max_value=8)

    class Meta:
        model = User
        fields = ["username", "email"]
        widgets = {
            "username": forms.TextInput(attrs={"placeholder": "Username"}),
            "email": forms.EmailInput(attrs={"placeholder": "Email address"}),
        }

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email address already exists.")
        return email

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("This username is already taken.")
        return username

    def clean(self):
        cleaned_data = super().clean()
        password1 = cleaned_data.get("password1")
        password2 = cleaned_data.get("password2")
        role = cleaned_data.get("role")

        if password1 and password2 and password1 != password2:
            self.add_error("password2", "Passwords do not match.")

        if role == UserProfile.STUDENT:
            if not cleaned_data.get("roll_number"):
                self.add_error("roll_number", "Roll number is required for student accounts.")
            if not cleaned_data.get("department"):
                self.add_error("department", "Department is required for student accounts.")
            if not cleaned_data.get("year"):
                self.add_error("year", "Year is required for student accounts.")

        return cleaned_data


class ManagedUserUpdateForm(StyledFormMixin, forms.ModelForm):
    password1 = forms.CharField(
        label="New password",
        required=False,
        widget=forms.PasswordInput(attrs={"placeholder": "Leave blank to keep current password"}),
    )
    password2 = forms.CharField(
        label="Confirm new password",
        required=False,
        widget=forms.PasswordInput(attrs={"placeholder": "Confirm new password"}),
    )
    role = forms.ChoiceField(choices=UserProfile.ROLE_CHOICES)
    roll_number = forms.CharField(required=False)
    department = forms.CharField(required=False)
    year = forms.IntegerField(required=False, min_value=1, max_value=8)

    class Meta:
        model = User
        fields = ["username", "email"]
        widgets = {
            "username": forms.TextInput(attrs={"placeholder": "Username"}),
            "email": forms.EmailInput(attrs={"placeholder": "Email address"}),
        }

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("An account with this email address already exists.")
        return email

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if User.objects.filter(username__iexact=username).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("This username is already taken.")
        return username

    def clean(self):
        cleaned_data = super().clean()
        password1 = cleaned_data.get("password1")
        password2 = cleaned_data.get("password2")
        role = cleaned_data.get("role")

        if password1 or password2:
            if password1 != password2:
                self.add_error("password2", "Passwords do not match.")

        if role == UserProfile.STUDENT:
            if not cleaned_data.get("roll_number"):
                self.add_error("roll_number", "Roll number is required for student accounts.")
            if not cleaned_data.get("department"):
                self.add_error("department", "Department is required for student accounts.")
            if not cleaned_data.get("year"):
                self.add_error("year", "Year is required for student accounts.")

        return cleaned_data


class LoginForm(StyledFormMixin, forms.Form):
    identifier = forms.CharField(
        label="Username or email",
        widget=forms.TextInput(attrs={"placeholder": "Username or email"}),
    )
    password = forms.CharField(
        label="Password",
        widget=forms.PasswordInput(attrs={"placeholder": "Enter your password"}),
    )
    role = forms.ChoiceField(choices=UserProfile.ROLE_CHOICES)


class SubjectForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Subject
        fields = ["name"]
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "For example: Mathematics"}),
        }

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        existing_subjects = Subject.objects.filter(name__iexact=name)
        if self.instance.pk:
            existing_subjects = existing_subjects.exclude(pk=self.instance.pk)
        if existing_subjects.exists():
            raise forms.ValidationError("This subject already exists.")
        return name


class MarksEntryForm(StyledFormMixin, forms.Form):
    student = StudentChoiceField(queryset=Student.objects.none(), empty_label="Select student")
    subject = SubjectChoiceField(queryset=Subject.objects.none(), empty_label="Select subject")
    marks_obtained = forms.FloatField(min_value=0, widget=forms.NumberInput(attrs={"placeholder": "Marks obtained"}))
    max_marks = forms.FloatField(min_value=1, initial=100, widget=forms.NumberInput(attrs={"placeholder": "Maximum marks"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["student"].queryset = Student.objects.select_related("user_profile__user").order_by(
            "user_profile__user__username"
        )
        self.fields["subject"].queryset = Subject.objects.order_by("name")

    def clean(self):
        cleaned_data = super().clean()
        marks_obtained = cleaned_data.get("marks_obtained")
        max_marks = cleaned_data.get("max_marks")

        if (
            marks_obtained is not None
            and max_marks is not None
            and marks_obtained > max_marks
        ):
            self.add_error("marks_obtained", "Marks obtained cannot be greater than the maximum marks.")

        return cleaned_data


class AttendanceForm(StyledFormMixin, forms.Form):
    student = StudentChoiceField(queryset=Student.objects.none(), empty_label="Select student")
    total_classes = forms.IntegerField(min_value=0, widget=forms.NumberInput(attrs={"placeholder": "Total classes"}))
    attended_classes = forms.IntegerField(min_value=0, widget=forms.NumberInput(attrs={"placeholder": "Attended classes"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["student"].queryset = Student.objects.select_related("user_profile__user").order_by(
            "user_profile__user__username"
        )

    def clean(self):
        cleaned_data = super().clean()
        total_classes = cleaned_data.get("total_classes")
        attended_classes = cleaned_data.get("attended_classes")

        if (
            total_classes is not None
            and attended_classes is not None
            and attended_classes > total_classes
        ):
            self.add_error("attended_classes", "Attended classes cannot be greater than total classes.")

        return cleaned_data
