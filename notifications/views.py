import hmac
from io import StringIO

from django.conf import settings
from django.core.management import call_command
from django.http import Http404, HttpResponse
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST


@login_required
def inbox(request):
    return render(request, "notifications/list.html", {
        "items": request.user.notifications.select_related("followup")[:50]})


@login_required
def open_notice(request, pk):
    item = get_object_or_404(request.user.notifications, pk=pk)
    if not item.read_at:
        item.read_at = timezone.now()
        item.save(update_fields=["read_at"])
    return redirect("detail", item.followup_id)


@require_POST
@login_required
def read_all(request):
    request.user.notifications.filter(read_at__isnull=True).update(read_at=timezone.now())
    return redirect("notifications")


def cron_reminders(request):
    """Called once a day by the host's scheduler, which sends 'Authorization: Bearer <CRON_SECRET>'."""
    secret = settings.CRON_SECRET
    if not secret or not hmac.compare_digest(request.headers.get("Authorization", ""), f"Bearer {secret}"):
        raise Http404
    call_command("send_monitoring_reminders", stdout=StringIO())
    return HttpResponse("ok")
