from io import BytesIO
from uuid import uuid4

from django import forms
from django.conf import settings
from django.contrib.auth.forms import BaseUserCreationForm
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import UploadedFile
from django.core.validators import RegexValidator
from PIL import Image, ImageOps

from departments.models import Department

from .models import User


def style(form):
    for field in form.fields.values():
        field.widget.attrs["class"] = "input"


class RegisterForm(BaseUserCreationForm):
    class Meta:
        model = User
        fields = ["email"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style(self)

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email


class ProfileForm(forms.ModelForm):
    contact_number = forms.CharField(max_length=20, validators=[
        RegexValidator(r"^\+?[0-9][0-9 -]{6,18}$", "Enter a valid phone number.")])

    class Meta:
        model = User
        fields = ["full_name", "contact_number", "avatar", "department",
                  "designation", "location", "zone", "supervisor_name"]
        widgets = {"avatar": forms.FileInput(attrs={"accept": "image/*"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not settings.AVATARS_ENABLED:
            del self.fields["avatar"]
        self.fields["full_name"].required = True
        extras = ["designation", "location", "zone", "supervisor_name"]
        if self.instance.is_approved:  # these are filled in after approval
            del self.fields["department"]
            for name in extras:
                self.fields[name].required = not self.instance.is_prime_admin
        else:
            for name in extras:
                del self.fields[name]
            self.fields["department"].required = True
        style(self)

    def clean_avatar(self):
        upload = self.cleaned_data.get("avatar")
        if not isinstance(upload, UploadedFile):
            return upload
        if upload.size > 2 * 1024 * 1024:
            raise forms.ValidationError("Use an image of 2 MB or less.")
        if upload.image.format not in ("JPEG", "PNG", "WEBP"):
            raise forms.ValidationError("Use a JPG, PNG or WebP image.")
        upload.seek(0)
        image = ImageOps.exif_transpose(Image.open(upload)).convert("RGB")
        image.thumbnail((512, 512))
        out = BytesIO()
        image.save(out, "JPEG", quality=85)
        return ContentFile(out.getvalue(), name=f"{uuid4().hex}.jpg")


class ReviewForm(forms.Form):
    department = forms.ModelChoiceField(Department.objects.all())
    role = forms.ChoiceField(required=False, choices=[("", "Choose a role")] + [
        c for c in User.Role.choices if c[0] != "prime_admin"])

    def __init__(self, *args, approving=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.approving = approving
        style(self)

    def clean(self):
        data = super().clean()
        role, dept = data.get("role"), data.get("department")
        if self.approving and not role:
            self.add_error("role", "Choose a role before approving.")
        if self.approving and role == "dept_admin" and dept:
            if not dept.is_concerned_dept:
                self.add_error("role", "Dept Admins need a concerned department.")
            elif User.objects.filter(role=role, department=dept, is_active=True).exists():
                self.add_error("role", "This department already has a Dept Admin.")
        return data
