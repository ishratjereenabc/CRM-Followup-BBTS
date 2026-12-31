from django.conf import settings
from django.shortcuts import redirect
from django.urls import reverse


class ApprovalMiddleware:
    """Unapproved users reach only their profile, the waiting page and logout.
    Approved staff must then complete their employee details once."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user
        if user.is_authenticated:
            target = allowed = None
            if not user.is_approved:
                waiting = user.status == "pending"
                target = "profile" if waiting and not user.profile_complete else "pending"
                allowed = {reverse(target), reverse("logout")} | ({reverse("profile")} if waiting else set())
            elif settings.REQUIRE_EMPLOYEE_DETAILS and not user.is_prime_admin and not user.details_complete:
                target, allowed = "profile", {reverse("profile"), reverse("logout")}
            if target and request.path not in allowed and not request.path.startswith(("/static/", "/media/")):
                return redirect(target)
        return self.get_response(request)
