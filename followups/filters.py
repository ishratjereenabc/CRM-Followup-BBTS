import calendar
import re
from datetime import date, timedelta

import django_filters as df
from django import forms
from django.db.models import Q
from django.utils import timezone

from accounts.forms import style
from departments.models import Department, Zone

from .models import FollowUp

QUICK = [("today", "Today"), ("yesterday", "Yesterday"), ("week", "This Week"), ("month", "This Month"),
         ("quarter", "This Quarter"), ("year", "This Year")]


def period(key, today):
    if key == "today":
        return today, today
    if key == "yesterday":
        return today - timedelta(days=1), today - timedelta(days=1)
    if key == "week":  # Sunday to Saturday
        start = today - timedelta(days=(today.weekday() + 1) % 7)
        return start, start + timedelta(days=6)
    if key == "month":
        return today.replace(day=1), today.replace(day=calendar.monthrange(today.year, today.month)[1])
    if key == "quarter":
        first = (today.month - 1) // 3 * 3 + 1
        return date(today.year, first, 1), date(today.year, first + 2, calendar.monthrange(today.year, first + 2)[1])
    return date(today.year, 1, 1), date(today.year, 12, 31)


def day_input():
    return forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


class FollowUpFilter(df.FilterSet):
    quick = df.ChoiceFilter(choices=QUICK, method="filter_quick", label="Quick filter", empty_label="All dates")
    date_from = df.DateFilter(field_name="call_date", lookup_expr="gte", label="From date", widget=day_input())
    date_to = df.DateFilter(field_name="call_date", lookup_expr="lte", label="To date", widget=day_input())
    q = df.CharFilter(method="search", label="Search")
    month = df.DateFilter(input_formats=["%Y-%m"], widget=forms.DateInput(attrs={"type": "month"}, format="%Y-%m"))
    zone = df.ModelChoiceFilter(queryset=Zone.objects.all())
    called_by = df.CharFilter(field_name="caller_name", lookup_expr="icontains", label="Called by")
    stage = df.ChoiceFilter(choices=FollowUp.Stage.choices)
    concerned_dept = df.ModelChoiceFilter(label="Department",
                                          queryset=Department.objects.filter(is_concerned_dept=True))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style(self.form)

    def filter_quick(self, qs, name, value):
        return qs.filter(call_date__range=period(value, timezone.localdate()))

    def search(self, qs, name, value):
        query = Q()
        for field in ("client_name", "client_id", "contact_name", "contact_no"):
            query |= Q(**{f"{field}__icontains": value})
        if match := re.fullmatch(r"(?:SL-)?0*(\d{1,9})", value.strip(), re.I):
            query |= Q(number=int(match[1]))
        return qs.filter(query)
