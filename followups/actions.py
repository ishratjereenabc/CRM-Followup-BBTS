"""One small form per workflow action."""
from django import forms
from django.utils import timezone

from accounts.forms import style
from accounts.models import User
from departments.models import Department


def date_field(label):
    return forms.DateField(label=label, widget=forms.DateInput(attrs={"type": "date"}))


def time_field(label):
    return forms.TimeField(label=label, widget=forms.TimeInput(attrs={"type": "time"}))


def text(label, required=True):
    return forms.CharField(label=label, required=required, max_length=4000,
                           widget=forms.Textarea(attrs={"rows": 4}))


def days(label, required=True):
    return forms.IntegerField(label=label, min_value=1, max_value=3650, required=required)


def concerned(required=True, exclude=None):
    return forms.ModelChoiceField(
        Department.objects.filter(is_concerned_dept=True).exclude(pk=exclude), required=required)


class ActionForm(forms.Form):
    def __init__(self, data, followup, fields):
        super().__init__(data)
        self.followup = followup
        self.fields.update(fields)
        style(self)
        for field in self.fields.values():
            if isinstance(field.widget, forms.CheckboxSelectMultiple):
                field.widget.attrs.pop("class", None)

    def clean(self):
        data, f = super().clean(), self.followup
        for name in ("contact_date", "close_date", "attempt_call_date"):
            value = data.get(name)
            if value and not f.call_date <= value <= timezone.localdate():
                self.add_error(name, "Use a date from the call date up to today.")
        if data.get("close_date") == f.call_date and data.get("close_time") and data["close_time"] < f.call_time:
            self.add_error("close_time", "Closing must be on or after the call.")
        if data.get("call_start") and data.get("call_end") and data["call_end"] < data["call_start"]:
            self.add_error("call_end", "The call must end after it starts.")
        if data.get("outcome") == "reschedule" and not data.get("days"):
            self.add_error("days", "Enter the number of days.")
        if data.get("outcome") == "escalate" and not data.get("department"):
            self.add_error("department", "Choose a department.")
        return data


def action_form(action, f, data, user=None):
    today, now = timezone.localdate(), timezone.localtime().strftime("%H:%M")
    staff = User.objects.filter(status="approved", is_active=True)
    team = staff.filter(role="dept_employee", department=f.concerned_dept_id)
    if action == "assign":
        fields = {"employee": forms.ModelChoiceField(team, label="Assign to")}
    elif action == "handover":
        fields = {"employee": forms.ModelChoiceField(staff.filter(role="crm"))}
    elif action == "send_back":
        fields = {"note": text("Reason")}
    elif action == "reroute":
        fields = {"department": concerned(exclude=f.concerned_dept_id), "note": text("Reason", False)}
    elif action == "respond":
        mates = team.exclude(pk=user.pk) if user else team
        fields = {"attempt_call_date": date_field("Attempt call date"),
                  "call_start": time_field("Call started at"), "call_end": time_field("Call ended at"),
                  "action_taken_by": forms.CharField(max_length=120, initial=(user.full_name or user.email) if user else ""),
                  "participants": forms.ModelMultipleChoiceField(mates, required=False, widget=forms.CheckboxSelectMultiple),
                  "action": text("Action"), "comment": text("Comment", False)}
    elif action == "close":
        fields = {"close_date": date_field("Close date"), "close_time": time_field("Close time"),
                  "monitor_days": days("Monitor after how many days (leave empty to mark completed)", False)}
        fields["close_date"].initial, fields["close_time"].initial = today, now
    elif action == "monitor":
        fields = {"contact_date": date_field("Contact date"), "note": text("Notes"),
                  "outcome": forms.ChoiceField(choices=[
                      ("resolved", "Resolved"), ("reschedule", "Still unresolved: monitor again"),
                      ("escalate", "Still unresolved: escalate to Pending")]),
                  "days": days("Days (if monitoring again)", False),
                  "department": concerned(False)}
        fields["contact_date"].initial = today
    else:
        fields = {"subject": forms.CharField(max_length=150), "message": text("Message")}
        fields["subject"].initial = f"Following up on {f.number_display}"
        fields["message"].initial = (f"Dear {f.contact_name},\n\nWe are checking in to confirm that "
                                     "everything is now working well for you.\n\nRegards,\nCustomer Relations")
    return ActionForm(data, f, fields)
