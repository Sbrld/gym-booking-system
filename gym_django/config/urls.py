"""URL configuration.

Django's built-in admin site lives at /django-admin/ so that /admin stays free
for the team's own admin dashboard (same URL as in the Flask version).
"""
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("", include("gym.urls")),
]
