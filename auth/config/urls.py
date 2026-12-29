"""URL routes for the `auth` service: the admin, the login API (DEC-062) and the internal
token check the app calls on every PATCH (DEC-063, DEC-064)."""

from django.contrib import admin
from django.urls import include, path

from accounts import views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("accounts.urls")),
    path("internal/verify-token/", views.confirm_token, name="verify-token"),
]
