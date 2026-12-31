from departments.models import Zone
from followups.models import FollowUp


def test_create_numbers_duration_and_visibility(client, django_user_model, db):
    make = lambda email: django_user_model.objects.create_user(email, "x-pass-12345", role="crm", status="approved")
    owner, other = make("a@example.com"), make("b@example.com")
    data = {"client_id": "None", "client_name": "Acme", "zone": Zone.objects.first().pk,
            "contact_name": "Rahim", "contact_no": "01700000000", "email": "r@example.com",
            "feedback": "Good", "call_date": "2026-12-01", "call_time": "10:00",
            "satisfaction": "satisfied", "close_date": "2026-12-03", "close_time": "14:15"}
    client.force_login(owner)
    for _ in range(2):
        assert client.post("/followups/new/", data).status_code == 302
    first, second = FollowUp.objects.order_by("number")
    assert (first.number_display, second.number, first.duration) == ("SL-000001", 2, "2d 4h 15m")
    assert client.get(f"/followups/{first.pk}/edit/").status_code == 403
    client.force_login(other)
    assert client.get(f"/followups/{first.pk}/").status_code == 404
    bad = client.post("/followups/new/", {**data, "satisfaction": "monitoring"})
    assert "monitor_days" in bad.context["form"].errors
