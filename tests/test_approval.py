import pytest

from departments.models import Department


@pytest.fixture
def applicant(django_user_model, db):
    return django_user_model.objects.create_user(
        "new@example.com", "s3cure-pass-123", full_name="New Person",
        contact_number="01700000000", department=Department.objects.get(name="Systems"))


def test_seed_data(db):
    assert Department.objects.count() == 10
    assert Department.objects.filter(is_concerned_dept=True).count() == 4


def test_unapproved_user_is_held(client, applicant):
    client.force_login(applicant)
    for url in ["/", "/registrations/", "/admin/"]:
        assert client.get(url).url == "/pending/"


def test_only_prime_admin_approves(client, applicant, admin_user, mailoutbox):
    url = f"/registrations/{applicant.pk}/"
    data = {"action": "approve", "role": "dept_employee", "department": applicant.department_id}
    client.force_login(admin_user)
    assert client.post(url, data).status_code == 302
    applicant.refresh_from_db()
    assert (applicant.status, applicant.role) == ("approved", "dept_employee")
    assert len(mailoutbox) == 1
    client.force_login(applicant)
    assert client.get("/registrations/").status_code == 403
