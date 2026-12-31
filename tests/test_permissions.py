from datetime import timedelta

import pytest
from django.utils import timezone

from departments.models import Department, Zone
from followups.models import FollowUp
from followups.services import create_followup, perform

ROLES = ["prime", "owner", "lead", "worker", "other_crm", "other_lead", "other_worker", "unapproved"]
SEES = {"prime", "owner", "lead", "worker"}


def row(**kwargs):
    return FollowUp(client_id="1", client_name="Acme", zone=Zone.objects.first(), contact_name="R",
                    contact_no="01700000000", email="r@example.com", feedback="x",
                    call_date=timezone.localdate(), call_time="09:00", **kwargs)


@pytest.fixture
def world(django_user_model, db):
    system, network = Department.objects.get(name="Systems"), Department.objects.get(name="Network and Support")
    make = lambda email, role, dept=None, status="approved": django_user_model.objects.create_user(
        f"{email}@example.com", "x-pass-12345", role=role, status=status, department=dept)
    users = {"prime": make("prime", "prime_admin"), "owner": make("owner", "crm"), "other_crm": make("oc", "crm"),
             "lead": make("lead", "dept_admin", system), "other_lead": make("ol", "dept_admin", network),
             "worker": make("worker", "dept_employee", system), "other_worker": make("ow", "dept_employee", system),
             "unapproved": make("new", "", system, "pending")}
    case = create_followup(row(satisfaction="pending", concerned_dept=system), users["owner"])
    perform(case.pk, "assign", users["lead"], {"employee": users["worker"]})
    return users, case


def expected(ok, status=404):
    return {role: 302 if role == "unapproved" else ok.get(role, status) for role in ROLES}


def test_every_role_against_every_view(client, world):
    users, case = world
    everyone = {r: 200 for r in ROLES}
    checks = [
        ("get", f"/followups/{case.pk}/", expected({r: 200 for r in SEES})),
        ("get", f"/followups/{case.pk}/edit/", expected({"prime": 200, **{r: 403 for r in SEES - {"prime"}}})),
        ("get", f"/followups/{case.pk}/do/close/", expected({r: 302 for r in SEES - {"prime"}} | {"prime": 302})),
        ("get", "/registrations/", expected({"prime": 200}, 403)),
        ("get", "/followups/", expected(everyone, 200)),
        ("get", "/followups/export/", expected(everyone, 200)),
        ("get", "/notifications/", expected(everyone, 200)),
        ("post", f"/followups/{case.pk}/delete/", {k: v for k, v in expected({}, 403).items() if k != "prime"}),
    ]
    for method, url, wanted in checks:
        for role, status in wanted.items():
            client.force_login(users[role])
            assert getattr(client, method)(url).status_code == status, (role, url)
    for role in ROLES[:-1]:
        client.force_login(users[role])
        assert len(client.get("/followups/").context["page"]) == (role in SEES), role
        assert client.get("/followups/export/").content.decode().count("SL-") == (role in SEES), role
    client.force_login(users["prime"])
    assert client.post(f"/followups/{case.pk}/delete/").status_code == 302
    assert not FollowUp.objects.visible_to(users["prime"]).exists()


def test_monitoring_due_date(django_user_model, db):
    boss = django_user_model.objects.create_user("b@example.com", "x-pass-12345", role="prime_admin", status="approved")
    case = create_followup(row(satisfaction="monitoring", monitor_days=5), boss)
    assert case.monitor_due == case.call_date + timedelta(days=5)


def test_health_check_and_login_throttle(client, db):
    assert client.get("/healthz/").content == b"ok"
    codes = [client.post("/login/", {"username": "x@example.com", "password": "bad"}).status_code for _ in range(11)]
    assert codes[-1] == 429 and 429 not in codes[:-1]
