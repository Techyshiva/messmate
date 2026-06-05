"""
MessMate — admin.py
====================
Django Admin configuration for all models.
"""

from django.contrib import admin
from django.utils.html import format_html
from .models import GlobalSettings, Student, Leave, Transaction, Bill


# ---------------------------------------------------------------------------
# GlobalSettings — Singleton Admin
# ---------------------------------------------------------------------------

@admin.register(GlobalSettings)
class GlobalSettingsAdmin(admin.ModelAdmin):
    """Singleton admin: disable Add button, hide Delete."""

    def has_add_permission(self, request):
        # Only allow adding if no instance exists
        return not GlobalSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def get_queryset(self, request):
        # Auto-create if not exists
        GlobalSettings.load()
        return super().get_queryset(request)


# ---------------------------------------------------------------------------
# Student Admin
# ---------------------------------------------------------------------------

@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = [
        'name', 'room_number', 'phone', 'subscription_type',
        'base_room_rent', 'running_balance_colored', 'is_active'
    ]
    list_filter = ['is_active', 'subscription_type']
    search_fields = ['name', 'room_number', 'phone']
    readonly_fields = ['running_balance']

    def running_balance_colored(self, obj):
        color = '#dc3545' if obj.running_balance > 0 else '#198754'
        return format_html(
            '<span style="color: {}; font-weight: bold;">₹{}</span>',
            color, obj.running_balance
        )
    running_balance_colored.short_description = 'Running Balance'


# ---------------------------------------------------------------------------
# Leave Admin
# ---------------------------------------------------------------------------

@admin.register(Leave)
class LeaveAdmin(admin.ModelAdmin):
    list_display = [
        'student', 'start_date', 'end_date', 'total_days',
        'qualifies_display', 'is_processed_for_credit'
    ]
    list_filter = ['is_processed_for_credit', 'student__is_active']
    search_fields = ['student__name']
    readonly_fields = ['total_days']

    def qualifies_display(self, obj):
        if obj.qualifies_for_credit:
            return format_html('<span style="color: green;">✓ Yes</span>')
        return format_html('<span style="color: red;">✗ No</span>')
    qualifies_display.short_description = '≥10 Days?'


# ---------------------------------------------------------------------------
# Transaction Admin
# ---------------------------------------------------------------------------

@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ['student', 'amount', 'date', 'payment_method', 'reference_note']
    list_filter = ['payment_method', 'date']
    search_fields = ['student__name', 'reference_note']
    date_hierarchy = 'date'


# ---------------------------------------------------------------------------
# Bill Admin
# ---------------------------------------------------------------------------

@admin.register(Bill)
class BillAdmin(admin.ModelAdmin):
    list_display = [
        'student', 'billing_month', 'billing_year',
        'room_rent_applied', 'mess_fee_applied',
        'leave_credits_applied', 'previous_dues', 'total_net_payable',
        'created_at'
    ]
    list_filter = ['billing_year', 'billing_month']
    search_fields = ['student__name']
    readonly_fields = [
        'room_rent_applied', 'mess_fee_applied', 'leave_credits_applied',
        'previous_dues', 'total_net_payable', 'created_at'
    ]

    def has_add_permission(self, request):
        return False  # Bills should only be created via services.py
