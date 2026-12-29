"""Routes for the accounts app: the login endpoint at `/api/token/` (DEC-062)."""

from django.urls import path

from accounts import views

urlpatterns = [
    path("token/", views.token, name="token"),
]
