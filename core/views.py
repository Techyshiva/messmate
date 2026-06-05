"""
MessMate — views.py
====================
All views for the hostel management system.

Protected by @login_required — owner must authenticate.
AJAX endpoints return JSON responses.
"""

import json
import calendar
from decimal import Decimal

from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.utils import timezone

from .models import Student, Leave, Transaction, Bill, GlobalSettings
from .forms import StudentForm, LeaveForm, TransactionForm, GlobalSettingsForm, BillingMonthForm, LeaveReviewForm
from . import services


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _json_error(message, status=400):
    return JsonResponse({'success': False, 'message': message}, status=status)


def _json_ok(message, **extra):
    return JsonResponse({'success': True, 'message': message, **extra})


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

@login_required
def dashboard(request):
    """
    Main owner dashboard.
    Shows metrics + all active students in card (mobile) / table (desktop) layout.
    """
    active_students = Student.objects.filter(is_active=True).prefetch_related('leaves')

    # Metrics
    total_dues = sum(s.running_balance for s in active_students if s.running_balance > 0)
    total_credits = sum(abs(s.running_balance) for s in active_students if s.running_balance < 0)
    on_leave_count = sum(1 for s in active_students if s.has_active_leave)

    # Pending leaves that need review (shown as a sidebar badge)
    pending_leaves_count = Leave.objects.filter(
        student__is_active=True,
        status=Leave.PENDING,
        end_date__isnull=False,  # Only closed (returned) leaves need review
    ).count()

    context = {
        'active_students': active_students,
        'total_dues': total_dues,
        'total_credits': total_credits,
        'on_leave_count': on_leave_count,
        'active_count': active_students.count(),
        'settings': GlobalSettings.load(),
        'pending_leaves_count': pending_leaves_count,
        'page_title': 'Dashboard',
    }
    return render(request, 'core/dashboard.html', context)


# ---------------------------------------------------------------------------
# Student CRUD
# ---------------------------------------------------------------------------

@login_required
def student_create(request):
    """Add a new student/resident."""
    if request.method == 'POST':
        form = StudentForm(request.POST)
        if form.is_valid():
            student = form.save()
            messages.success(request, f"✅ {student.name} added successfully to Room {student.room_number}!")
            return redirect('student_detail', pk=student.pk)
    else:
        form = StudentForm()

    return render(request, 'core/student_form.html', {
        'form': form,
        'page_title': 'Add New Student',
        'submit_label': 'Add Student',
    })


@login_required
def student_edit(request, pk):
    """Edit an existing student's details."""
    student = get_object_or_404(Student, pk=pk)

    if request.method == 'POST':
        form = StudentForm(request.POST, instance=student)
        if form.is_valid():
            form.save()
            messages.success(request, f"✅ {student.name}'s details updated.")
            return redirect('student_detail', pk=student.pk)
    else:
        form = StudentForm(instance=student)

    return render(request, 'core/student_form.html', {
        'form': form,
        'student': student,
        'page_title': f'Edit — {student.name}',
        'submit_label': 'Save Changes',
    })


@login_required
def student_detail(request, pk):
    """
    Detailed view of a student: full leave history, transaction ledger, all bills.
    """
    student = get_object_or_404(Student, pk=pk)
    leaves = student.leaves.all()
    transactions = student.transactions.all()
    bills = student.bills.all()

    context = {
        'student': student,
        'leaves': leaves,
        'transactions': transactions,
        'bills': bills,
        'settings': GlobalSettings.load(),
        'page_title': student.name,
    }
    return render(request, 'core/student_detail.html', context)


# ---------------------------------------------------------------------------
# Leave Management
# ---------------------------------------------------------------------------

@login_required
def leave_create(request, pk):
    """Manually log a leave for a student."""
    student = get_object_or_404(Student, pk=pk, is_active=True)

    if request.method == 'POST':
        form = LeaveForm(request.POST)
        if form.is_valid():
            leave = form.save(commit=False)
            leave.student = student
            leave.status = Leave.PENDING  # Always start as PENDING
            leave.save()
            messages.success(
                request,
                f"✅ Leave logged for {student.name} from {leave.start_date}"
                + (f" to {leave.end_date}" if leave.end_date else " (ongoing)")
                + ". Status: Pending Review."
            )
            return redirect('student_detail', pk=student.pk)
    else:
        form = LeaveForm()

    settings = GlobalSettings.load()
    return render(request, 'core/leave_form.html', {
        'form': form,
        'student': student,
        'page_title': f'Log Leave — {student.name}',
        'min_leave_days': settings.min_leave_days_for_credit,
    })


@login_required
def leave_review(request, leave_pk):
    """
    Admin leave review page.
    Allows editing dates (to correct real-world discrepancies),
    adding a note, and approving or rejecting the leave.
    Only approved + closed leaves meeting the threshold count for billing credit.
    """
    leave = get_object_or_404(Leave, pk=leave_pk)
    student = leave.student
    settings = GlobalSettings.load()

    if request.method == 'POST':
        form = LeaveReviewForm(request.POST, instance=leave)
        if form.is_valid():
            updated_leave = form.save()
            status_label = updated_leave.get_status_display()
            messages.success(
                request,
                f"✅ Leave updated: {student.name} | "
                f"{updated_leave.start_date} → {updated_leave.end_date or 'ongoing'} | "
                f"Status: {status_label}"
            )
            return redirect('student_detail', pk=student.pk)
    else:
        form = LeaveReviewForm(instance=leave)

    return render(request, 'core/leave_review.html', {
        'form': form,
        'leave': leave,
        'student': student,
        'settings': settings,
        'page_title': f'Review Leave — {student.name}',
    })


@login_required
def pending_leaves(request):
    """
    Dedicated page listing all PENDING closed leaves across all active students.
    This is the target for the sidebar 'Leave Review' nav link.
    Leaves that are still open (ongoing) are excluded — only returned students
    with leaves awaiting admin decision are shown here.
    """
    settings = GlobalSettings.load()
    pending = Leave.objects.filter(
        student__is_active=True,
        status=Leave.PENDING,
        end_date__isnull=False,   # Only closed leaves need a decision
    ).select_related('student').order_by('-end_date')

    pending_count = pending.count()

    return render(request, 'core/pending_leaves.html', {
        'pending_leaves': pending,
        'pending_count': pending_count,
        'settings': settings,
        'pending_leaves_count': pending_count,  # Sidebar badge
        'page_title': 'Leave Review Queue',
    })


# Transaction / Payment
# ---------------------------------------------------------------------------

@login_required
def transaction_create(request, pk):
    """Record a payment from a student."""
    student = get_object_or_404(Student, pk=pk)

    if request.method == 'POST':
        form = TransactionForm(request.POST)
        if form.is_valid():
            try:
                txn = services.process_payment(
                    student=student,
                    amount=form.cleaned_data['amount'],
                    method=form.cleaned_data['payment_method'],
                    date=form.cleaned_data['date'],
                    note=form.cleaned_data.get('reference_note', ''),
                )
                messages.success(
                    request,
                    f"✅ Payment of ₹{txn.amount} recorded. "
                    f"New balance: ₹{student.running_balance}"
                )
                return redirect('student_detail', pk=student.pk)
            except ValueError as e:
                messages.error(request, str(e))
    else:
        form = TransactionForm()

    return render(request, 'core/transaction_form.html', {
        'form': form,
        'student': student,
        'page_title': f'Record Payment — {student.name}',
    })


# ---------------------------------------------------------------------------
# Billing
# ---------------------------------------------------------------------------

@login_required
def generate_bills(request):
    """
    Dedicated page for end-of-month billing.
    GET: Show billing form.
    POST with confirm=1: Execute billing, show results.
    """
    form = BillingMonthForm(request.POST or None)
    results = None

    if request.method == 'POST' and form.is_valid():
        month = int(form.cleaned_data['month'])
        year = int(form.cleaned_data['year'])

        if 'confirm' in request.POST:
            results = services.generate_all_bills(month, year)
            month_label = f"{calendar.month_name[month]} {year}"
            if results['created']:
                messages.success(
                    request,
                    f"✅ Bills generated for {len(results['created'])} student(s) — {month_label}."
                )
            if results['skipped']:
                messages.warning(
                    request,
                    f"⚠️ {len(results['skipped'])} student(s) already had bills for {month_label}."
                )
            if results['errors']:
                messages.error(
                    request,
                    f"❌ Errors occurred for {len(results['errors'])} student(s)."
                )
        else:
            # Preview stage: show what will happen before confirming
            month_label = f"{calendar.month_name[month]} {year}"
            active_students = Student.objects.filter(is_active=True)
            already_billed = Bill.objects.filter(
                billing_month=month, billing_year=year
            ).values_list('student_id', flat=True)
            to_bill = active_students.exclude(pk__in=already_billed)

            return render(request, 'core/billing_confirm.html', {
                'form': form,
                'month': month,
                'year': year,
                'month_label': month_label,
                'to_bill': to_bill,
                'already_billed_count': len(already_billed),
                'settings': GlobalSettings.load(),
                'page_title': f'Generate Bills — {month_label}',
            })

    return render(request, 'core/billing_confirm.html', {
        'form': form,
        'results': results,
        'page_title': 'Generate Monthly Bills',
    })


# ---------------------------------------------------------------------------
# Move-Out Settlement
# ---------------------------------------------------------------------------

@login_required
def moveout(request, pk):
    """Move-out settlement page. Shows outcome before confirming."""
    student = get_object_or_404(Student, pk=pk, is_active=True)

    if request.method == 'POST':
        try:
            result = services.settle_moveout(student)
            messages.success(request, f"✅ Move-out processed: {result['message']}")
            return render(request, 'core/moveout_confirm.html', {
                'student': student,
                'result': result,
                'done': True,
                'page_title': f'Move-Out — {student.name}',
            })
        except ValueError as e:
            messages.error(request, str(e))
            return redirect('student_detail', pk=pk)

    # Preview: calculate settlement without committing
    preview = {
        'balance_before': student.running_balance,
        'deposit': student.advance_deposit,
        'final_balance': student.running_balance - student.advance_deposit,
    }

    return render(request, 'core/moveout_confirm.html', {
        'student': student,
        'preview': preview,
        'done': False,
        'page_title': f'Move-Out Settlement — {student.name}',
    })


# ---------------------------------------------------------------------------
# AJAX Quick-Action Endpoints
# ---------------------------------------------------------------------------

@login_required
@require_POST
def ajax_left_today(request, pk):
    """AJAX: Mark student as left today (open a leave)."""
    student = get_object_or_404(Student, pk=pk, is_active=True)
    try:
        leave = services.mark_left_today(student)
        return _json_ok(
            f"{student.name} marked as left today ({leave.start_date}).",
            leave_id=leave.pk,
            start_date=str(leave.start_date),
        )
    except ValueError as e:
        return _json_error(str(e))


@login_required
@require_POST
def ajax_returned_today(request, pk):
    """AJAX: Mark student as returned today (close the open leave)."""
    student = get_object_or_404(Student, pk=pk, is_active=True)
    try:
        leave = services.mark_returned_today(student)
        credit_note = ""
        if leave.qualifies_for_credit:
            credit_note = f" (Qualifies for leave credit — {leave.total_days} days)"
        return _json_ok(
            f"{student.name} returned today. Leave: {leave.start_date} → {leave.end_date} "
            f"({leave.total_days} days){credit_note}",
            leave_id=leave.pk,
            total_days=leave.total_days,
            qualifies=leave.qualifies_for_credit,
        )
    except ValueError as e:
        return _json_error(str(e))


# ---------------------------------------------------------------------------
# WhatsApp Ledger
# ---------------------------------------------------------------------------

@login_required
def whatsapp_ledger_select(request):
    """Select month/year for the WhatsApp ledger."""
    form = BillingMonthForm(request.GET or None)

    if form.is_valid():
        month = int(form.cleaned_data['month'])
        year = int(form.cleaned_data['year'])
        return redirect('whatsapp_ledger', month=month, year=year)

    return render(request, 'core/ledger_select.html', {
        'form': form,
        'page_title': 'Select Ledger Month',
    })


@login_required
def whatsapp_ledger(request, month, year):
    """
    Ultra-clean WhatsApp ledger view.
    Shows all active students' bills for the given month/year.
    No navbar, no buttons — screenshot-ready.
    """
    bills = Bill.objects.filter(
        billing_month=month,
        billing_year=year,
        student__is_active=True,
    ).select_related('student').order_by('student__room_number')

    month_label = f"{calendar.month_name[month]} {year}"

    return render(request, 'core/whatsapp_ledger.html', {
        'bills': bills,
        'month_label': month_label,
        'month': month,
        'year': year,
    })


# ---------------------------------------------------------------------------
# Invoice
# ---------------------------------------------------------------------------

@login_required
def invoice(request, bill_id):
    """Printable individual invoice for a specific bill."""
    bill = get_object_or_404(Bill, pk=bill_id)
    student = bill.student
    settings = GlobalSettings.load()

    # Get leaves that were credited in this bill
    # (processed leaves whose credit was applied — shown for transparency)
    # Since we don't store which leaves were used per bill, we show all
    # processed leaves that fall within or near the billing period
    credited_leaves = student.leaves.filter(
        is_processed_for_credit=True
    ).order_by('-start_date')[:10]

    return render(request, 'core/invoice.html', {
        'bill': bill,
        'student': student,
        'settings': settings,
        'credited_leaves': credited_leaves,
        'daily_mess_rate': (settings.mess_fee_per_month / Decimal('30')).quantize(Decimal('0.01')),
        'page_title': f'Invoice — {student.name} — {bill.month_name} {bill.billing_year}',
    })


# ---------------------------------------------------------------------------
# Global Settings
# ---------------------------------------------------------------------------

@login_required
def settings_view(request):
    """Edit global settings (mess fee per month)."""
    instance = GlobalSettings.load()

    if request.method == 'POST':
        form = GlobalSettingsForm(request.POST, instance=instance)
        if form.is_valid():
            form.save()
            messages.success(request, "✅ Global settings updated successfully.")
            return redirect('settings')
    else:
        form = GlobalSettingsForm(instance=instance)

    return render(request, 'core/settings.html', {
        'form': form,
        'instance': instance,
        'page_title': 'Global Settings',
    })
