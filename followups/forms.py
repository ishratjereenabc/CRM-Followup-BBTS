from datetime import datetime

from django import forms
from django.utils import timezone

from accounts.forms import style
from departments.models import Department

from .models import FollowUp

SECTIONS = [
    ("Client", "client_id client_name client_type zone location organization"),
    ("Contact", "contact_name designation contact_no email"),
    ("Call", "call_date call_time caller_name feedback"),
    ("Outcome", "satisfaction monitor_days concerned_dept close_date close_time remarks"),
]


class FollowUpForm(forms.ModelForm):
    class Meta:
        model = FollowUp
        fields = " ".join(s for _, s in SECTIONS).split()
        widgets = {
            "call_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "close_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "call_time": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
            "close_time": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
            "feedback": forms.Textarea(attrs={"rows": 4}),
            "remarks": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.default_caller = user.full_name or user.email
        self.fields["concerned_dept"].queryset = Department.objects.filter(is_concerned_dept=True)
        self.fields["concerned_dept"].label = "Concerned dept *"
        self.fields["monitor_days"].label = "Monitor after how many days *"
        self.fields["caller_name"].required = False
        self.fields["caller_name"].help_text = "Filled with your name. Change it if someone else made the call."
        if self.instance.pk:  # workflow fields change only through workflow actions
            for name in ("satisfaction", "monitor_days", "concerned_dept"):
                self.fields[name].disabled = True
        else:
            now = timezone.localtime()
            self.initial.update(call_date=now.date(), call_time=now.strftime("%H:%M"), caller_name=self.default_caller)
        style(self)
        self.fields["satisfaction"].widget.attrs["x-model"] = "level"

    @property
    def sections(self):
        return [(title, [self[n] for n in names.split() if n in self.fields]) for title, names in SECTIONS]

    def clean(self):
        data = super().clean()
        data["caller_name"] = (data.get("caller_name") or self.default_caller).strip()
        level = data.get("satisfaction")
        if not self.instance.pk:
            if level != "monitoring":
                data["monitor_days"] = None
            elif not data.get("monitor_days"):
                self.add_error("monitor_days", "Enter the number of days.")
            if level != "pending":
                data["concerned_dept"] = None
            elif not data.get("concerned_dept"):
                self.add_error("concerned_dept", "Choose the concerned department.")
        date, time = data.get("call_date"), data.get("call_time")
        closing = self.instance.stage == "satisfied" if self.instance.pk else level == "satisfied"
        if closing and date and time:
            data["close_date"] = data.get("close_date") or date
            data["close_time"] = data.get("close_time") or time
        elif not self.instance.pk:
            data["close_date"] = data["close_time"] = None
        end = data.get("close_date"), data.get("close_time")
        if date and time and all(end) and datetime.combine(*end) < datetime.combine(date, time):
            self.add_error("close_date", "Closing must be on or after the call.")
        return data
