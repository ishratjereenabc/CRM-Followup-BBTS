from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import User
from accounts.views import waiting_users
from followups.actions import action_form
from followups.models import FollowUp
from followups.services import InvalidTransition, perform

MAIN = [("Pending", "pending", "category=pending", "pending"), ("Satisfied", "satisfied", "category=satisfied", "satisfied"),
        ("Monitoring", "monitoring", "category=monitoring", "monitoring"), ("Completed", "completed", "category=completed", "completed")]
DEPT = [("Unassigned", "unassigned", "stage=pending_unassigned", "pending"),
        ("Assigned / In progress", "assigned", "stage=pending_assigned", "monitoring"),
        ("Awaiting your decision", "review", "stage=pending_review", "completed"),
        ("Completed", "completed", "stage=completed", "satisfied")]


ICONS = {"Pending": "clock", "Satisfied": "smile", "Monitoring": "eye", "Completed": "check",
         "Unassigned": "inbox", "Assigned / In progress": "user", "Awaiting your decision": "send"}


def employees_for(user):
    return User.objects.filter(role="dept_employee", status="approved", is_active=True, department=user.department_id)


def context(user):
    qs = FollowUp.objects.visible_to(user)
    today = timezone.localdate()
    role = "prime" if user.is_prime_admin else user.role
    monitoring = Q(stage="monitoring")
    n = qs.aggregate(
        pending=Count("pk", filter=Q(stage__startswith="pending")),
        satisfied=Count("pk", filter=Q(stage="satisfied")), monitoring=Count("pk", filter=monitoring),
        completed=Count("pk", filter=Q(stage="completed")),
        unassigned=Count("pk", filter=Q(stage="pending_unassigned")),
        assigned=Count("pk", filter=Q(stage="pending_assigned")),
        review=Count("pk", filter=Q(stage="pending_review")),
        due=Count("pk", filter=monitoring & Q(monitor_due__lte=today)),
        overdue=Count("pk", filter=monitoring & Q(monitor_due__lt=today)))
    base = reverse("list")
    ctx = {"role": role, "n": n, "due_url": f"{base}?category=monitoring&due=1",
           "cards": [{"label": label, "count": n[key], "url": f"{base}?{query}", "tone": tone, "icon": ICONS[label]}
                     for label, key, query, tone in (DEPT if role == "dept_admin" else MAIN)]}
    if role == "prime":
        ctx["registrations"] = waiting_users().count()
    elif role == "dept_admin":
        ctx["employees"] = employees_for(user)
        ctx["unassigned"] = qs.filter(stage="pending_unassigned").select_related("zone")[:20]
    elif role == "dept_employee":
        ctx["mine"] = qs.select_related("zone").order_by("-number")[:50]
    return ctx


@login_required
def home(request):
    return render(request, "dashboard/home.html", context(request.user))


@login_required
def cards(request):
    return render(request, "dashboard/_cards.html", context(request.user))


@require_POST
@login_required
def quick_assign(request, pk):
    followup = get_object_or_404(FollowUp.objects.visible_to(request.user).select_related("zone"), pk=pk)
    form = action_form("assign", followup, request.POST)
    error = ""
    if form.is_valid():
        try:
            followup = perform(pk, "assign", request.user, form.cleaned_data)
        except InvalidTransition as problem:
            error = str(problem)
    else:
        error = "Choose an employee."
    return render(request, "dashboard/_row.html", {
        "f": followup, "employees": employees_for(request.user), "error": error})
