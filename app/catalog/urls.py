from django.urls import path

from catalog import views

app_name = "catalog"

urlpatterns = [
    path("", views.home, name="home"),
    path("brand/<slug:slug>/", views.brand_detail, name="brand_detail"),
    path("review/<slug:slug>/", views.review_detail, name="review_detail"),
]
