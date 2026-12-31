from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from followups.models import FollowUp
from notifications.services import notify, prime_admins


class Command(BaseCommand):
    help = "Notify about monitoring contacts due today or tomorrow. Safe to run repeatedly."

    def handle(self, *args, **options):
        today, count = timezone.localdate(), 0
        for offset, kind, text in ((0, "due", "is due for a monitoring contact today."),
                                   (1, "heads_up", "is due for a monitoring contact tomorrow.")):
            due = today + timedelta(days=offset)
            cases = FollowUp.objects.filter(deleted_at__isnull=True, stage="monitoring", monitor_due=due)
            for f in cases.select_related("created_by"):
                notify([f.created_by, *prime_admins()], f"{f.number_display} {text}", f, kind, key=f"{kind}:{due}")
                count += 1
        self.stdout.write(f"Checked {count} case(s).")
