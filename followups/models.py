from datetime import datetime

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone
from simple_history.models import HistoricalRecords

User = settings.AUTH_USER_MODEL


class FollowUpQuerySet(models.QuerySet):
    def visible_to(self, user):
        """The single source of truth for who sees which records."""
        qs = self.filter(deleted_at__isnull=True)
        if user.is_prime_admin:
            return qs
        if user.is_approved:
            if user.role == "crm":
                return qs.filter(created_by=user)
            if user.role == "dept_admin":
                return qs.filter(concerned_dept_id=user.department_id)
            if user.role == "dept_employee":
                return qs.filter(Q(assigned_to=user) | Q(
                    pk__in=DepartmentAction.objects.filter(participants=user).values("followup_id")))
        return qs.none()


class Counter(models.Model):
    last = models.PositiveIntegerField(default=0)


class FollowUp(models.Model):
    class Satisfaction(models.TextChoices):
        SATISFIED = "satisfied", "Satisfied"
        PENDING = "pending", "Pending"
        MONITORING = "monitoring", "Monitoring"

    class Stage(models.TextChoices):
        SATISFIED = "satisfied", "Satisfied"
        MONITORING = "monitoring", "Monitoring"
        PENDING_UNASSIGNED = "pending_unassigned", "Pending / Unassigned"
        PENDING_ASSIGNED = "pending_assigned", "Pending / Assigned"
        PENDING_REVIEW = "pending_review", "Pending / Awaiting Dept Admin Decision"
        COMPLETED = "completed", "Completed"

    number = models.PositiveIntegerField(unique=True, editable=False)
    month = models.DateField(editable=False, db_index=True)
    client_id = models.CharField("Client ID", max_length=50, help_text='Type "None" if there is no ID.')
    client_name = models.CharField(max_length=150)
    client_type = models.ForeignKey("departments.ClientType", models.PROTECT, null=True, blank=True)
    zone = models.ForeignKey("departments.Zone", models.PROTECT)
    location = models.CharField(max_length=150, blank=True)
    organization = models.CharField(max_length=150, blank=True)
    contact_name = models.CharField(max_length=120)
    designation = models.CharField(max_length=100, blank=True)
    contact_no = models.CharField("Contact no.", max_length=20, validators=[
        RegexValidator(r"^\+?[0-9][0-9 -]{6,18}$", "Enter a valid phone number.")])
    email = models.EmailField("Email ID")
    satisfaction = models.CharField("Satisfaction level", max_length=12, choices=Satisfaction)
    monitor_days = models.PositiveIntegerField("Monitor after how many days", null=True, blank=True,
                                               validators=[MinValueValidator(1), MaxValueValidator(3650)])
    monitor_due = models.DateField(null=True, editable=False)
    concerned_dept = models.ForeignKey("departments.Department", models.PROTECT, null=True, blank=True,
                                       verbose_name="Concerned dept")
    feedback = models.TextField("Client feedback")
    call_date = models.DateField(db_index=True)
    call_time = models.TimeField()
    caller_name = models.CharField("Called by", max_length=120, blank=True)
    created_by = models.ForeignKey(User, models.PROTECT, related_name="followups")
    assigned_to = models.ForeignKey(User, models.PROTECT, null=True, editable=False, related_name="assigned")
    stage = models.CharField(max_length=20, choices=Stage, editable=False, db_index=True)
    close_date = models.DateField(null=True, blank=True)
    close_time = models.TimeField(null=True, blank=True)
    remarks = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    deleted_at = models.DateTimeField(null=True, editable=False)

    objects = FollowUpQuerySet.as_manager()
    history = HistoricalRecords()

    def save(self, *args, **kwargs):
        self.month = self.call_date.replace(day=1)
        super().save(*args, **kwargs)

    @property
    def number_display(self):
        return f"SL-{self.number:06d}"

    @property
    def month_label(self):
        return f"{self.month:%b} '{self.month:%y}"

    @property
    def status(self):
        return "Closed" if self.close_date else "Open"

    @property
    def category(self):
        return self.stage.split("_")[0]

    @property
    def duration(self):
        if not (self.close_date and self.close_time):
            return ""
        delta = (timezone.make_aware(datetime.combine(self.close_date, self.close_time))
                 - timezone.make_aware(datetime.combine(self.call_date, self.call_time)))
        hours, minutes = divmod(delta.seconds // 60, 60)
        return f"{delta.days}d {hours}h {minutes}m"

    @property
    def log_text(self):
        events = sorted(self.events.all(), key=lambda e: (e.created_at, e.pk))
        return "\n".join(f"{e.created_at:%d %b %Y %H:%M} | {e.actor} | {e.action}: {e.note}" for e in events)

    def can_edit(self, user):
        return user.is_prime_admin or (
            user.role == "crm" and self.created_by_id == user.pk and self.stage == "monitoring")


class DepartmentAction(models.Model):
    followup = models.ForeignKey(FollowUp, models.CASCADE, related_name="responses")
    department = models.ForeignKey("departments.Department", models.PROTECT)
    attempt_call_date = models.DateField("Attempt call date from concerned dept")
    call_start = models.TimeField(null=True)
    call_end = models.TimeField(null=True)
    action_taken_by = models.CharField(max_length=120)
    action = models.TextField()
    comment = models.TextField("Comment from concerned dept", blank=True)
    submitted_by = models.ForeignKey(User, models.PROTECT, related_name="+")
    participants = models.ManyToManyField(User, blank=True, related_name="work_log")

    @property
    def duration(self):
        if not (self.call_start and self.call_end):
            return ""
        minutes = (self.call_end.hour * 60 + self.call_end.minute) - (self.call_start.hour * 60 + self.call_start.minute)
        return f"{minutes // 60}h {minutes % 60}m" if minutes >= 60 else f"{minutes}m"
    created_at = models.DateTimeField(auto_now_add=True)


class Event(models.Model):
    """Audit trail: who did what, when, and which stage it moved from and to."""
    followup = models.ForeignKey(FollowUp, models.CASCADE, related_name="events")
    actor = models.ForeignKey(User, models.PROTECT, related_name="+")
    action = models.CharField(max_length=60)
    from_stage = models.CharField(max_length=20, blank=True, choices=FollowUp.Stage)
    to_stage = models.CharField(max_length=20, choices=FollowUp.Stage)
    note = models.TextField(blank=True)
    contact_date = models.DateField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
