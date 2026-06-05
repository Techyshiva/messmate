"""
MessMate — core_filters.py
===========================
Custom Django template filters for financial display.
"""

from django import template
from decimal import Decimal

register = template.Library()


@register.filter
def abs_value(value):
    """Return the absolute value of a number. Useful for displaying credit amounts."""
    try:
        return abs(value)
    except (TypeError, ValueError):
        return value


@register.filter
def currency(value):
    """Format a Decimal as ₹X,XXX.XX"""
    try:
        val = Decimal(str(value))
        # Format with commas for Indian numbering
        return f"₹{val:,.2f}"
    except (TypeError, ValueError):
        return f"₹{value}"


@register.filter
def balance_class(value):
    """
    Return Bootstrap text color class based on running balance:
    - Positive (owes money) → text-danger
    - Negative (credit)     → text-success
    - Zero (settled)        → text-secondary
    """
    try:
        val = Decimal(str(value))
        if val > 0:
            return 'text-danger'
        elif val < 0:
            return 'text-success'
        return 'text-secondary'
    except (TypeError, ValueError):
        return 'text-secondary'


@register.filter
def balance_badge_class(value):
    """Return Bootstrap badge bg class for running balance."""
    try:
        val = Decimal(str(value))
        if val > 0:
            return 'bg-danger'
        elif val < 0:
            return 'bg-success'
        return 'bg-secondary'
    except (TypeError, ValueError):
        return 'bg-secondary'


@register.filter
def balance_label(value):
    """Return a human-readable label for the balance state."""
    try:
        val = Decimal(str(value))
        if val > 0:
            return 'Dues'
        elif val < 0:
            return 'Credit'
        return 'Settled'
    except (TypeError, ValueError):
        return ''


@register.filter
def month_name(value):
    """Convert month integer to full month name."""
    import calendar
    try:
        return calendar.month_name[int(value)]
    except (IndexError, ValueError, TypeError):
        return str(value)
