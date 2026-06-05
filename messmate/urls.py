"""
MessMate URL Configuration (project-level)
"""

from django.contrib import admin
from django.urls import path, include
from django.contrib.auth import views as auth_views

urlpatterns = [
    path('admin/', admin.site.urls),

    # Built-in auth views (login / logout / password change)
    path('accounts/', include('django.contrib.auth.urls')),

    # Core app
    path('', include('core.urls')),
]
