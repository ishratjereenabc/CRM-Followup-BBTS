from datetime import time

from django.utils import timezone

from departments.models import Department, Zone
from followups.models import FollowUp
from followups.services import create_followup, perform


def test_department_decision_participants_and_transfer(django_user_model, db):
    systems, network = Department.objects.get(name="Systems"), Department.objects.get(name="Network and Support")
    make = lambda role, dept, name: django_user_model.objects.create_user(
        f"{name}@example.com", "x-pass-12345", role=role, status="approved", department=dept, full_name=name)
    crm, lead, other_lead = make("crm", None, "crm"), make("dept_admin", systems, "lead"), make("dept_admin", network, "net")
    first, second = make("dept_employee", systems, "first"), make("dept_employee", systems, "second")
    today = timezone.localdate()
    new = lambda: create_followup(FollowUp(
        client_id="1", client_name="Acme", zone=Zone.objects.first(), contact_name="R", contact_no="01700000000",
        email="r@example.com", feedback="x", satisfaction="pending", concerned_dept=systems, call_date=today,
        call_time="00:00"), crm)
    case = new()
    assert case.caller_name == "crm"
    perform(case.pk, "assign", lead, {"employee": first})
    perform(case.pk, "assign", lead, {"employee": second})  # admins can change the assignee
    perform(case.pk, "respond", second, {"attempt_call_date": today, "call_start": time(9, 0), "call_end": time(10, 5),
                                         "action_taken_by": "second", "action": "Fixed", "participants": [first]})
    assert FollowUp.objects.visible_to(first).filter(pk=case.pk).exists()  # in the participant's work log
    assert case.responses.get().duration == "1h 5m"
    done = perform(case.pk, "close", lead, {"close_date": today, "close_time": time(23, 0)})  # no CRM review
    assert done.stage == "completed"
    moved = perform(new().pk, "reroute", lead, {"department": network})  # sent straight to another department
    assert FollowUp.objects.visible_to(other_lead).filter(pk=moved.pk).exists()
    assert not FollowUp.objects.visible_to(lead).filter(pk=moved.pk).exists()


def test_quick_filter_and_details_gate(client, django_user_model, settings, db):
    user = django_user_model.objects.create_user("c@example.com", "x-pass-12345", role="crm", status="approved")
    client.force_login(user)
    fields = client.get("/followups/").context["filter"].form.fields
    assert {"quick", "date_from", "date_to"} <= set(fields)
    assert client.get("/followups/?quick=week&date_from=2026-01-01").status_code == 200
    settings.REQUIRE_EMPLOYEE_DETAILS = True
    assert client.get("/").url == "/profile/"


def test_cron_endpoint_needs_the_secret(client, settings, db):
    settings.CRON_SECRET = "s3cret"
    assert client.get("/cron/reminders/").status_code == 404
    assert client.get("/cron/reminders/", headers={"Authorization": "Bearer s3cret"}).content == b"ok"
