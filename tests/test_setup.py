def test_email_is_login_and_normalised(db, django_user_model):
    user = django_user_model.objects.create_user("A@Example.com", "s3cure-pass-123")
    assert user.email == "a@example.com"
    assert django_user_model.objects.get_by_natural_key("A@EXAMPLE.COM") == user


def test_home_requires_login(client, db):
    assert client.get("/").status_code == 302
