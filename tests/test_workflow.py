from datetime import time

import pytest
from django.utils import timezone

from departments.models import Department, Zone
from followups.models import FollowUp
from followups.services import InvalidTransition, create_followup, perform


def test_pending_to_completed(django_user_model, db):
    dept = Department.objects.get(name="Systems")
    make = lambda role, d=None: django_user_model.objects.create_user(
        f"{role}@example.com", "x-pass-12345", role=role, status="approved", department=d)
    crm, boss = make("crm"), make("prime_admin")
    lead, worker = make("dept_admin", dept), make("dept_employee", dept)
    today = timezone.localdate()
    f = create_followup(FollowUp(
        client_id="None", client_name="Acme", zone=Zone.objects.first(), contact_name="R",
        contact_no="01700000000", email="r@example.com", feedback="Slow", satisfaction="pending",
        concerned_dept=dept, call_date=today, call_time="00:00"), crm)
    f.refresh_from_db()
    with pytest.raises(InvalidTransition):
        perform(f.pk, "close", boss, {})
    with pytest.raises(InvalidTransition):
        perform(f.pk, "assign", crm, {"employee": worker})
    perform(f.pk, "assign", lead, {"employee": worker})
    perform(f.pk, "respond", worker, {"attempt_call_date": today, "action_taken_by": "W", "action": "Fixed", "comment": "", "call_start": time(10, 0), "call_end": time(10, 30), "participants": []})
    perform(f.pk, "close", boss, {"close_date": today, "close_time": f.call_time, "monitor_days": 3})
    f = perform(f.pk, "monitor", crm, {"contact_date": today, "outcome": "resolved", "note": "OK"})
    assert f.stage == "completed" and f.events.count() == 5
