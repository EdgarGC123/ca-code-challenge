from django.urls import path

from catalog.api import views

app_name = "catalog_api"

urlpatterns = [
    path("industries/", views.IndustryList.as_view(), name="industry_list"),
    path("brands/", views.BrandList.as_view(), name="brand_list"),
    path("brands/<slug:slug>/", views.BrandShortDescriptionUpdate.as_view(), name="brand_update"),
]
