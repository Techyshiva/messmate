"""
MessMate — forms.py
====================
Django forms for all user-facing data entry.
"""

from django import forms
from django.utils import timezone
from .models import Student, Leave, Transaction, GlobalSettings


class StudentForm(forms.ModelForm):
    """Create and edit student records."""

    class Meta:
        model = Student
        fields = [
            'name', 'phone', 'room_number', 'subscription_type',
            'base_room_rent', 'advance_deposit', 'joined_date',
        ]
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-control', 'placeholder': 'Full Name'
            }),
            'phone': forms.TextInput(attrs={
                'class': 'form-control', 'placeholder': '+91 XXXXX XXXXX'
            }),
            'room_number': forms.TextInput(attrs={
                'class': 'form-control', 'placeholder': 'e.g. 101'
            }),
            'subscription_type': forms.Select(attrs={'class': 'form-select'}),
            'base_room_rent': forms.NumberInput(attrs={
                'class': 'form-control', 'placeholder': '0.00', 'step': '0.01', 'min': '0'
            }),
            'advance_deposit': forms.NumberInput(attrs={
                'class': 'form-control', 'placeholder': '0.00', 'step': '0.01', 'min': '0'
            }),
            'joined_date': forms.DateInput(attrs={
                'class': 'form-control', 'type': 'date'
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Make phone optional in form too
        self.fields['phone'].required = False
        # Default joined_date to today
        if not self.instance.pk:
            self.fields['joined_date'].initial = timezone.now().date()


class LeaveForm(forms.ModelForm):
    """Log a leave for a student."""

    class Meta:
        model = Leave
        fields = ['start_date', 'end_date']
        widgets = {
            'start_date': forms.DateInput(attrs={
                'class': 'form-control', 'type': 'date'
            }),
            'end_date': forms.DateInput(attrs={
                'class': 'form-control', 'type': 'date'
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['end_date'].required = False
        self.fields['end_date'].help_text = "Leave blank if student hasn't returned yet."

    def clean(self):
        cleaned_data = super().clean()
        start = cleaned_data.get('start_date')
        end = cleaned_data.get('end_date')
        if start and end and end < start:
            raise forms.ValidationError("End date cannot be before start date.")
        return cleaned_data


class TransactionForm(forms.ModelForm):
    """Record a payment from a student."""

    class Meta:
        model = Transaction
        fields = ['amount', 'date', 'payment_method', 'reference_note']
        widgets = {
            'amount': forms.NumberInput(attrs={
                'class': 'form-control', 'placeholder': '0.00',
                'step': '0.01', 'min': '0.01'
            }),
            'date': forms.DateInput(attrs={
                'class': 'form-control', 'type': 'date'
            }),
            'payment_method': forms.Select(attrs={'class': 'form-select'}),
            'reference_note': forms.Textarea(attrs={
                'class': 'form-control', 'rows': 2,
                'placeholder': 'UPI transaction ID, or any note'
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['reference_note'].required = False
        if not self.instance.pk:
            self.fields['date'].initial = timezone.now().date()


class GlobalSettingsForm(forms.ModelForm):
    """Edit global settings (mess fee per month and minimum leave threshold)."""

    class Meta:
        model = GlobalSettings
        fields = ['mess_fee_per_month', 'min_leave_days_for_credit']
        widgets = {
            'mess_fee_per_month': forms.NumberInput(attrs={
                'class': 'form-control form-control-lg',
                'placeholder': '0.00', 'step': '0.01', 'min': '0'
            }),
            'min_leave_days_for_credit': forms.NumberInput(attrs={
                'class': 'form-control form-control-lg',
                'placeholder': '10', 'min': '1', 'max': '31'
            }),
        }


class BillingMonthForm(forms.Form):
    """Select month/year for generating bills or viewing ledger."""

    MONTH_CHOICES = [
        (1, 'January'), (2, 'February'), (3, 'March'),
        (4, 'April'), (5, 'May'), (6, 'June'),
        (7, 'July'), (8, 'August'), (9, 'September'),
        (10, 'October'), (11, 'November'), (12, 'December'),
    ]

    month = forms.ChoiceField(
        choices=MONTH_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select form-select-lg'})
    )
    year = forms.IntegerField(
        min_value=2020,
        max_value=2100,
        widget=forms.NumberInput(attrs={
            'class': 'form-control form-control-lg', 'placeholder': '2025'
        })
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        today = timezone.now().date()
        if not args and not kwargs.get('data'):
            self.fields['month'].initial = today.month
            self.fields['year'].initial = today.year


class LeaveReviewForm(forms.ModelForm):
    """
    Admin review form for a leave record.
    Allows editing dates, adding a note, and setting approval status.
    """

    class Meta:
        model = Leave
        fields = ['start_date', 'end_date', 'status', 'admin_note']
        widgets = {
            'start_date': forms.DateInput(attrs={
                'class': 'form-control', 'type': 'date'
            }),
            'end_date': forms.DateInput(attrs={
                'class': 'form-control', 'type': 'date'
            }),
            'status': forms.Select(attrs={'class': 'form-select'}),
            'admin_note': forms.Textarea(attrs={
                'class': 'form-control', 'rows': 2,
                'placeholder': 'Optional: reason for approval/rejection or date correction note'
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['end_date'].required = False
        self.fields['admin_note'].required = False

    def clean(self):
        cleaned_data = super().clean()
        start = cleaned_data.get('start_date')
        end = cleaned_data.get('end_date')
        if start and end and end < start:
            raise forms.ValidationError("End date cannot be before start date.")
        return cleaned_data

