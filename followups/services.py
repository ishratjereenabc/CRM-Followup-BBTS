from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from notifications.services import notify_transition

from .models import Counter, FollowUp

FIRST_STAGE = {"satisfied": "satisfied", "monitoring": "monitoring", "pending": "pending_unassigned"}


def set_due(followup):
    if followup.stage == FollowUp.Stage.MONITORING and followup.monitor_days:
        followup.monitor_due = followup.call_date + timedelta(days=followup.monitor_days)


@transaction.atomic
def create_followup(followup, user):
    counter, _ = Counter.objects.select_for_update().get_or_create(pk=1)
    counter.last += 1
    counter.save()
    followup.number = counter.last
    followup.created_by = user
    followup.caller_name = followup.caller_name or user.full_name or user.email
    followup.stage = FIRST_STAGE[followup.satisfaction]
    set_due(followup)
    followup.save()
    followup.events.create(actor=user, action="Created", to_stage=followup.stage)
    notify_transition(followup, "create")
    return followup


class InvalidTransition(Exception):
    pass


def handler(f, u):
    return u.is_prime_admin or (u.role == "crm" and f.created_by_id == u.pk)


def dept_admin(f, u):
    return u.role == "dept_admin" and f.concerned_dept_id == u.department_id


def decide(f, u):
    return u.is_prime_admin or dept_admin(f, u)


OPEN = ("pending_unassigned", "pending_assigned")
# action: (label, allowed stages, who may do it)
RULES = {
    "assign": ("Assign / change employee", OPEN, lambda f, u: f.concerned_dept_id and decide(f, u)),
    "reroute": ("Send to another department", OPEN, decide),
    "respond": ("Submit department response", ("pending_assigned",), lambda f, u: f.assigned_to_id == u.pk or u.is_prime_admin),
    "send_back": ("Send back to employee", ("pending_review",), decide),
    "close": ("Close case", ("pending_review",), decide),
    "monitor": ("Log monitoring contact", ("monitoring",), handler),
    "email": ("Email client", ("monitoring",), handler),
    "handover": ("Hand over to another CRM user", ("monitoring",), lambda f, u: u.is_prime_admin),
}


def available(followup, user):
    return [k for k, (_, stages, allowed) in RULES.items()
            if followup.stage in stages and user.is_approved and allowed(followup, user)]


def route(f, department):
    f.concerned_dept, f.assigned_to = department, None
    f.stage = "pending_unassigned"


@transaction.atomic
def perform(pk, action, user, data):
    f = FollowUp.objects.select_for_update().get(pk=pk)
    if f.deleted_at or action not in available(f, user):
        raise InvalidTransition("That action isn't allowed for this case in its current stage.")
    before, note = f.stage, data.get("note", "")
    if action == "assign":
        f.assigned_to, f.stage = data["employee"], "pending_assigned"
        note = f"Assigned to {data['employee']}"
    elif action == "reroute":
        route(f, data["department"])
        note = f"Sent to {data['department']}. {note}".strip()
    elif action == "respond":
        mates = list(data.get("participants") or [])
        response = f.responses.create(
            department=f.concerned_dept, submitted_by=user, attempt_call_date=data["attempt_call_date"],
            call_start=data["call_start"], call_end=data["call_end"], action_taken_by=data["action_taken_by"],
            action=data["action"], comment=data.get("comment", ""))
        response.participants.set(mates)
        names = ", ".join(str(m) for m in mates) or "none"
        note = (f"{data['action_taken_by']} | call {data['call_start']:%H:%M}-{data['call_end']:%H:%M} "
                f"({response.duration}) | participants ({len(mates)}): {names} | {data['action']}")
        f.stage = "pending_review"
    elif action == "send_back":
        f.stage = "pending_assigned"
    elif action == "close":
        f.close_date, f.close_time = data["close_date"], data["close_time"]
        if data.get("monitor_days"):
            f.monitor_days, f.stage = data["monitor_days"], "monitoring"
            f.monitor_due = f.close_date + timedelta(days=f.monitor_days)
        else:
            f.stage, f.monitor_due = "completed", None
    elif action == "monitor":
        outcome, date = data["outcome"], data["contact_date"]
        if outcome == "resolved":
            f.stage, f.monitor_due = "completed", None
            if not f.close_date:
                f.close_date = date
                time = timezone.localtime().time().replace(second=0, microsecond=0)
                f.close_time = max(time, f.call_time) if date == f.call_date else time
        elif outcome == "reschedule":
            f.monitor_days = data["days"]
            f.monitor_due = date + timedelta(days=data["days"])
        else:
            route(f, data["department"])
            f.satisfaction = "pending"
            f.close_date = f.close_time = f.monitor_due = None
        note = f"{outcome.capitalize()}: {note}"
    elif action == "email":
        send_mail(data["subject"], data["message"], settings.DEFAULT_FROM_EMAIL, [f.email])
        note = f"To {f.email}: {data['subject']}\n{data['message']}"
    elif action == "handover":
        f.created_by = data["employee"]
        note = f"Handed to {data['employee']}"
    f.save()
    f.events.create(actor=user, action=RULES[action][0], from_stage=before, to_stage=f.stage,
                    note=note, contact_date=data.get("contact_date"))
    notify_transition(f, action)
    return f
