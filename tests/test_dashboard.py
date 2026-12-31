from django.utils import timezone

from departments.models import Department, Zone
from followups.models import FollowUp
from followups.services import create_followup


def test_role_homepages(client, django_user_model, db):
    dept = Department.objects.get(name="Systems")
    make = lambda role, d=None: django_user_model.objects.create_user(
        f"{role}@example.com", "x-pass-12345", role=role, status="approved", department=d)
    crm, other, lead, worker = make("crm"), django_user_model.objects.create_user(
        "o@example.com", "x-pass-12345", role="crm", status="approved"), make("dept_admin", dept), make("dept_employee", dept)
    today = timezone.localdate()

    def new(level, user):
        return create_followup(FollowUp(
            client_id="1", client_name="Acme", zone=Zone.objects.first(), contact_name="R", contact_no="01700000000",
            email="r@example.com", feedback="x", satisfaction=level, concerned_dept=dept if level == "pending" else None,
            monitor_days=1 if level == "monitoring" else None, call_date=today, call_time="09:00"), user)

    pending, _ = new("pending", crm), new("monitoring", other)
    client.force_login(crm)
    counts = {c["label"]: c["count"] for c in client.get("/").context["cards"]}
    assert counts["Pending"] == 1 and counts["Monitoring"] == 0
    client.force_login(lead)
    assert client.get("/").context["cards"][0]["count"] == 1
    assert client.post(f"/assign/{pending.pk}/", {"employee": worker.pk}).status_code == 200
    pending.refresh_from_db()
    assert pending.assigned_to == worker
    client.force_login(worker)
    assert len(client.get("/").context["mine"]) == 1
