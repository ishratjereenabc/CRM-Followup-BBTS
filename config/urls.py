from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import HttpResponse
from django.contrib.auth import views as auth
from django.urls import path

from dashboard import views as dash
from followups import views as fu
from notifications import views as notices

from accounts import views


def page(view, title, template="accounts/form.html"):
    return view.as_view(template_name=template, extra_context={"title": title})


urlpatterns = [
    path(settings.ADMIN_URL, admin.site.urls),
    path("healthz/", lambda request: HttpResponse("ok")),
    path("followups/", fu.followup_list, name="list"),
    path("followups/export/", fu.export, name="export"),
    path("cron/reminders/", notices.cron_reminders),
    path("notifications/", notices.inbox, name="notifications"),
    path("notifications/read-all/", notices.read_all, name="read_all"),
    path("notifications/<int:pk>/", notices.open_notice, name="open_notice"),
    path("followups/new/", fu.edit, name="new"),
    path("followups/<int:pk>/", fu.detail, name="detail"),
    path("followups/<int:pk>/edit/", fu.edit, name="edit"),
    path("followups/<int:pk>/do/<slug:action>/", fu.act, name="act"),
    path("followups/<int:pk>/delete/", fu.delete, name="delete"),
    path("", dash.home, name="home"),
    path("cards/", dash.cards, name="cards"),
    path("assign/<int:pk>/", dash.quick_assign, name="quick_assign"),
    path("login/", views.Login.as_view(), name="login"),
    path("logout/", auth.LogoutView.as_view(), name="logout"),
    path("register/", views.register, name="register"),
    path("profile/", views.profile, name="profile"),
    path("pending/", views.pending, name="pending"),
    path("registrations/", views.queue, name="queue"),
    path("registrations/<int:pk>/", views.review, name="review"),
    path("password/change/", page(auth.PasswordChangeView, "Change password"), name="password_change"),
    path("password/change/done/", page(auth.PasswordChangeDoneView, "Password changed", "accounts/message.html"), name="password_change_done"),
    path("password/reset/", page(auth.PasswordResetView, "Reset password"), name="password_reset"),
    path("password/reset/done/", page(auth.PasswordResetDoneView, "Check your email for a reset link", "accounts/message.html"), name="password_reset_done"),
    path("password/reset/<uidb64>/<token>/", page(auth.PasswordResetConfirmView, "Set a new password"), name="password_reset_confirm"),
    path("password/reset/complete/", page(auth.PasswordResetCompleteView, "Password updated", "accounts/message.html"), name="password_reset_complete"),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
