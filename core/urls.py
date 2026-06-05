"""
MessMate — core/urls.py
========================
URL patterns for all core app views.
"""

from django.urls import path
from . import views

urlpatterns = [
    # Dashboard
    path('', views.dashboard, name='dashboard'),

    # Student CRUD
    path('student/add/', views.student_create, name='student_create'),
    path('student/<int:pk>/', views.student_detail, name='student_detail'),
    path('student/<int:pk>/edit/', views.student_edit, name='student_edit'),

    # Leave management
    path('student/<int:pk>/leave/', views.leave_create, name='leave_create'),
    path('leave/<int:leave_pk>/review/', views.leave_review, name='leave_review'),
    path('leaves/pending/', views.pending_leaves, name='pending_leaves'),

    # Payments
    path('student/<int:pk>/pay/', views.transaction_create, name='transaction_create'),

    # Move-out
    path('student/<int:pk>/moveout/', views.moveout, name='moveout'),

    # AJAX quick-action endpoints
    path('api/left-today/<int:pk>/', views.ajax_left_today, name='ajax_left_today'),
    path('api/returned-today/<int:pk>/', views.ajax_returned_today, name='ajax_returned_today'),

    # Billing
    path('billing/generate/', views.generate_bills, name='generate_bills'),

    # WhatsApp Ledger
    path('ledger/', views.whatsapp_ledger_select, name='ledger_select'),
    path('ledger/<int:month>/<int:year>/', views.whatsapp_ledger, name='whatsapp_ledger'),

    # Invoice
    path('invoice/<int:bill_id>/', views.invoice, name='invoice'),

    # Settings
    path('settings/', views.settings_view, name='settings'),
]
