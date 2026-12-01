<<<<<<< HEAD
"""URL configuration.
=======
"""URL configuration. Stage 3 adds the app routes (/, /login, /book, /admin ...).
>>>>>>> bd48b198742cb3ba20c14b37ba085d8350734f65

Django's built-in admin site lives at /django-admin/ so that /admin stays free
for the team's own admin dashboard (same URL as in the Flask version).
"""
from django.contrib import admin
<<<<<<< HEAD
from django.urls import include, path

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("", include("gym.urls")),
=======
from django.urls import path

urlpatterns = [
    path("django-admin/", admin.site.urls),
>>>>>>> bd48b198742cb3ba20c14b37ba085d8350734f65
]
