import csv

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .filters import QUICK, FollowUpFilter, period
from .actions import action_form
from .forms import FollowUpForm
from .models import FollowUp
from .services import RULES, InvalidTransition, available, create_followup, perform, set_due

SORTS = {"-number": "Newest first", "number": "Oldest first", "-call_date": "Call date (latest)",
         "call_date": "Call date (earliest)", "client_name": "Client name (A-Z)"}


def find(request, pk):
    qs = FollowUp.objects.visible_to(request.user).select_related(
        "zone", "client_type", "concerned_dept", "assigned_to")
    return get_object_or_404(qs, pk=pk)


def can_create(user):
    return user.is_prime_admin or user.role == "crm"


CATEGORIES = ("pending", "satisfied", "monitoring", "completed")


def filtered(request):
    base = FollowUp.objects.visible_to(request.user).select_related("zone", "assigned_to", "concerned_dept", "client_type")
    filters = FollowUpFilter(request.GET, queryset=base)
    qs = filters.qs
    counts = qs.aggregate(total=Count("pk"), **{c: Count("pk", filter=Q(stage__startswith=c)) for c in CATEGORIES})
    category = request.GET.get("category", "")
    if category in CATEGORIES:
        qs = qs.filter(stage__startswith=category)
    if request.GET.get("due"):
        qs = qs.filter(stage="monitoring", monitor_due__lte=timezone.localdate())
    return filters, qs, category, counts


@login_required
def followup_list(request):
    filters, qs, category, counts = filtered(request)
    sort = request.GET.get("sort")
    sort = sort if sort in SORTS else "-number"
    page = Paginator(qs.order_by(sort, "-pk"), 25).get_page(request.GET.get("page"))
    active = []
    if filters.is_bound and filters.form.is_valid():
        for name, value in filters.form.cleaned_data.items():
            if value:
                active.append((filters.form.fields[name].label or name, dict(QUICK).get(value, value)))
    today = timezone.localdate()
    everything = FollowUp.objects.visible_to(request.user)
    totals = everything.aggregate(**{k: Count("pk", filter=Q(call_date__range=period(k, today))) for k, _ in QUICK})
    return render(request, "followups/list.html", {
        "quick_options": [(k, label, totals[k]) for k, label in QUICK],
        "filter": filters, "page": page, "category": category, "counts": counts, "sorts": SORTS, "sort": sort,
        "sort_label": SORTS[sort], "active": active, "count": page.paginator.count,
        "can_create": can_create(request.user)})


@login_required
def edit(request, pk=None):
    followup = find(request, pk) if pk else None
    if not (followup.can_edit(request.user) if followup else can_create(request.user)):
        raise PermissionDenied
    form = FollowUpForm(request.POST or None, instance=followup, user=request.user)
    if form.is_valid():
        obj = form.save(commit=False)
        if followup:
            if "call_date" in form.changed_data and not obj.events.exclude(action="Created").exists():
                set_due(obj)
            obj.save()
        else:
            create_followup(obj, request.user)
        messages.success(request, f"{obj.number_display} saved.")
        return redirect("detail", obj.pk)
    return render(request, "followups/form.html", {"form": form, "followup": followup})


@login_required
def detail(request, pk):
    followup = find(request, pk)
    history = followup.history.select_related("history_user")[:20] if request.user.is_prime_admin else []
    return render(request, "followups/detail.html", {
        "f": followup, "history": history,
        "actions": [(k, RULES[k][0]) for k in available(followup, request.user)],
        "responses": followup.responses.select_related("department", "submitted_by").prefetch_related("participants"),
        "events": followup.events.select_related("actor"), "can_edit": followup.can_edit(request.user)})


@require_POST
@login_required
def delete(request, pk):
    if not request.user.is_prime_admin:
        raise PermissionDenied
    followup = find(request, pk)
    followup.deleted_at = timezone.now()
    followup.save()
    messages.success(request, f"{followup.number_display} deleted.")
    return redirect("list")


@login_required
def act(request, pk, action):
    followup = find(request, pk)
    if action not in available(followup, request.user):
        messages.error(request, "That action isn't allowed for this case in its current stage.")
        return redirect("detail", pk)
    form = action_form(action, followup, request.POST or None, request.user)
    if form.is_valid():
        try:
            perform(pk, action, request.user, form.cleaned_data)
        except InvalidTransition as error:
            messages.error(request, str(error))
        except OSError:
            messages.error(request, "The email could not be sent. Please try again.")
            return redirect("detail", pk)
        else:
            messages.success(request, f"{RULES[action][0]}: done.")
        visible = FollowUp.objects.visible_to(request.user).filter(pk=pk).exists()
        return redirect("detail", pk) if visible else redirect("list")
    return render(request, "followups/action.html", {"f": followup, "form": form, "title": RULES[action][0]})


COLUMNS = [("Follow Up SL", "number_display"), ("Month", "month_label"), ("Client ID", "client_id"),
           ("Client Name", "client_name"), ("Client Type", "client_type"), ("Zone", "zone"), ("Location", "location"),
           ("Organization", "organization"), ("Contact Name", "contact_name"), ("Designation", "designation"),
           ("Contact No.", "contact_no"), ("Email", "email"), ("Satisfaction", "get_satisfaction_display"),
           ("Stage", "get_stage_display"), ("Concerned Dept", "concerned_dept"), ("Assigned To", "assigned_to"),
           ("Feedback", "feedback"), ("Call Date", "call_date"), ("Call Time", "call_time"), ("Called By", "caller_name"),
           ("Status", "status"), ("Close Date", "close_date"), ("Close Time", "close_time"),
           ("Duration", "duration"), ("Remarks", "remarks"), ("Work Log", "log_text")]


def safe(value):
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


@login_required
def export(request):
    """Exactly the rows this person can see, narrowed by the same filters as the list."""
    _, qs, _, _ = filtered(request)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="followups.csv"'
    response.write("\ufeff")  # lets Excel read UTF-8
    writer = csv.writer(response)
    writer.writerow([name for name, _ in COLUMNS])
    for f in qs.prefetch_related("events__actor").order_by("-number"):
        row = []
        for _, attr in COLUMNS:
            value = getattr(f, attr)
            row.append(safe(value() if callable(value) else value))
        writer.writerow(row)
    return response
