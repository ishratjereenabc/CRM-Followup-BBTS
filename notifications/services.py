from functools import partial

from django.conf import settings
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.template.loader import render_to_string
from django.urls import reverse

from accounts.models import User

from .models import Notification


def prime_admins():
    return User.objects.filter(Q(is_superuser=True) | Q(role="prime_admin", status="approved"), is_active=True)


def dept_admins(dept):
    if not dept:
        return User.objects.none()
    return User.objects.filter(role="dept_admin", status="approved", is_active=True, department=dept)


def send_email(user, message, followup):
    body = render_to_string("notifications/email.txt", {
        "name": user.full_name or user.email, "message": message,
        "link": settings.SITE_URL + reverse("detail", args=[followup.pk])})
    send_mail(f"{followup.number_display}: {message}"[:150], body, settings.DEFAULT_FROM_EMAIL,
              [user.email], fail_silently=True)


def notify(users, message, followup, kind, key=""):
    """In-app notice plus email for each person; a repeated key never notifies twice."""
    for user in {u.pk: u for u in users if u}.values():
        try:
            with transaction.atomic():
                Notification.objects.create(user=user, followup=followup, kind=kind, message=message,
                                            key=f"{key}:{followup.pk}" if key else None)
        except IntegrityError:
            continue
        transaction.on_commit(partial(send_email, user, message, followup))


def notify_transition(f, action):
    n = f.number_display
    if f.stage == "pending_unassigned" and f.concerned_dept_id:  # new case, transfer or escalation
        notify(dept_admins(f.concerned_dept), f"{n} was routed to your department.", f, "routed")
    elif action == "assign":
        notify([f.assigned_to], f"{n} was assigned to you.", f, "assigned")
    elif action == "respond":
        notify([*dept_admins(f.concerned_dept), f.created_by], f"{n} has a department response ready for a decision.", f, "review")
    elif action == "send_back":
        notify([f.assigned_to], f"{n} was sent back for more work.", f, "sent_back")
    elif action == "close":
        notify([f.created_by, *prime_admins()], f"{n} was closed by the department.", f, "closed")
