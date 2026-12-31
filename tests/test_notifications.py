from datetime import timedelta

from django.core.management import call_command
from django.utils import timezone

from departments.models import Department, Zone
from followups.models import FollowUp
from followups.services import create_followup
from notifications.models import Notification


def test_routing_reminders_and_export(client, django_user_model, db, django_capture_on_commit_callbacks, mailoutbox):
    dept = Department.objects.get(name="Systems")
    make = lambda role, d=None: django_user_model.objects.create_user(
        f"{role}@example.com", "x-pass-12345", role=role, status="approved", department=d)
    crm, lead = make("crm"), make("dept_admin", dept)
    today = timezone.localdate()

    def new(level, **extra):
        return create_followup(FollowUp(
            client_id="1", client_name="=cmd", zone=Zone.objects.first(), contact_name="R", contact_no="01700000000",
            email="r@example.com", feedback="x", satisfaction=level, call_date=today, call_time="09:00", **extra), crm)

    with django_capture_on_commit_callbacks(execute=True):
        new("pending", concerned_dept=dept)
    assert lead.notifications.count() == 1 and [m.to for m in mailoutbox] == [[lead.email]]
    case = new("monitoring", monitor_days=1)
    FollowUp.objects.filter(pk=case.pk).update(monitor_due=today + timedelta(days=1))
    for _ in range(2):
        call_command("send_monitoring_reminders")
    assert Notification.objects.filter(kind="heads_up").count() == 1  # the creator; repeat runs add nothing
    client.force_login(crm)
    assert "'=cmd" in client.get("/followups/export/").content.decode()
    client.force_login(lead)
    assert client.get("/followups/export/").content.decode().count("SL-") == 1
