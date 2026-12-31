from functools import wraps

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from .forms import ProfileForm, RegisterForm, ReviewForm, style
from .models import User


def throttled(request, scope, limit, seconds):
    if request.method != "POST":
        return False
    who = request.POST.get("username", "").lower()
    key = f"{scope}:{request.META.get('REMOTE_ADDR')}:{who}"[:200].replace(" ", "")
    cache.add(key, 0, seconds)
    return cache.incr(key) > limit


def too_many():
    return HttpResponse("Too many attempts. Please try again later.", status=429)


class Login(LoginView):
    template_name = "accounts/form.html"
    extra_context = {"title": "Sign in"}

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        style(form)
        return form

    def post(self, request, *args, **kwargs):
        if throttled(request, "login", 10, 600):
            return too_many()
        return super().post(request, *args, **kwargs)


def register(request):
    if request.user.is_authenticated:
        return redirect("home")
    if throttled(request, "register", 20, 3600):
        return too_many()
    form = RegisterForm(request.POST or None)
    if form.is_valid():
        login(request, form.save())
        return redirect("profile")
    return render(request, "accounts/form.html", {"form": form, "title": "Create account"})


@login_required
def profile(request):
    user = User.objects.get(pk=request.user.pk)
    form = ProfileForm(request.POST or None, request.FILES or None, instance=user)
    if form.is_valid():
        form.save()
        messages.success(request, "Profile saved.")
        return redirect("home" if user.is_approved else "pending")
    needs = user.is_approved and not user.is_prime_admin and not user.details_complete
    return render(request, "accounts/profile.html", {"form": form, "needs": needs})


@login_required
def pending(request):
    if request.user.is_approved:
        return redirect("home")
    return render(request, "accounts/pending.html")


def prime_admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(request, *args, **kwargs):
        if not request.user.is_prime_admin:
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapped


def waiting_users():
    return (User.objects.filter(status="pending", is_superuser=False, department__isnull=False)
            .exclude(full_name="").select_related("department").order_by("date_joined"))


@prime_admin_required
def queue(request):
    return render(request, "accounts/queue.html", {"users": waiting_users()})


@prime_admin_required
def review(request, pk):
    user = get_object_or_404(waiting_users(), pk=pk)
    action = request.POST.get("action")
    form = ReviewForm(request.POST or None, approving=action == "approve",
                      initial={"department": user.department})
    if request.method == "POST" and (action == "reject" or form.is_valid()):
        if action != "reject":
            user.department = form.cleaned_data["department"]
        if action == "approve":
            user.status, user.role = "approved", form.cleaned_data["role"]
        elif action == "reject":
            user.status = "rejected"
        user.save(update_fields=["department", "status", "role"])
        if action in ("approve", "reject"):
            user.email_user(f"Your account was {user.status}",
                            f"Hello {user.full_name}, your CRM account was {user.status}.",
                            fail_silently=True)
        messages.success(request, f"{user.full_name}: saved.")
        return redirect("queue")
    return render(request, "accounts/review.html", {"person": user, "form": form})
