from django.contrib import admin

from .models import ClientType, Department, Zone


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ["name", "is_concerned_dept"]
    list_editable = ["is_concerned_dept"]


admin.site.register([Zone, ClientType])
