"""
MessMate — services.py
======================
All core business logic lives here, keeping models thin and views clean.
"""

from decimal import Decimal
from django.db import transaction as db_transaction
from django.utils import timezone
from .models import Student, Leave, Transaction, Bill, GlobalSettings


def calculate_leave_credit(leave: Leave, mess_fee_per_month: Decimal, min_days: int) -> Decimal:
    """
    Calculate leave credit for a given leave.
    If the leave total days are >= min_days, credit is calculated proportionally.
    Otherwise, credit is 0.
    """
    if not leave.end_date or leave.status != Leave.APPROVED:
        return Decimal('0.00')

    if leave.total_days >= min_days:
        daily_rate = mess_fee_per_month / Decimal('30.00')
        credit = daily_rate * leave.total_days
        return credit.quantize(Decimal('0.01'))
    return Decimal('0.00')


@db_transaction.atomic
def generate_monthly_bill(student: Student, month: int, year: int) -> Bill:
    """
    Generate a monthly bill for a single student.
    
    Formula:
        total_net_payable = (room_rent_applied + mess_fee_applied) - leave_credits_applied + previous_dues
    """
    # Check if a bill already exists for this student in the given month/year
    if Bill.objects.filter(student=student, billing_month=month, billing_year=year).exists():
        raise ValueError(f"Bill already exists for {student.name} for {month}/{year}.")

    # 1. Determine applicable charges based on subscription_type
    room_rent_applied = Decimal('0.00')
    mess_fee_applied = Decimal('0.00')
    settings = GlobalSettings.load()

    if student.subscription_type in [Student.ROOM_ONLY, Student.BOTH]:
        room_rent_applied = student.base_room_rent
    if student.subscription_type in [Student.MESS_ONLY, Student.BOTH]:
        mess_fee_applied = settings.mess_fee_per_month

    # 2. Find all unprocessed, approved, closed leaves for this student
    unprocessed_leaves = student.leaves.filter(
        end_date__isnull=False,
        status=Leave.APPROVED,
        is_processed_for_credit=False
    )

    leave_credits_applied = Decimal('0.00')
    if student.subscription_type in [Student.MESS_ONLY, Student.BOTH]:
        for leave in unprocessed_leaves:
            # We check the threshold
            if leave.total_days >= settings.min_leave_days_for_credit:
                credit = calculate_leave_credit(leave, settings.mess_fee_per_month, settings.min_leave_days_for_credit)
                leave_credits_applied += credit
            # Regardless of whether it got credit or not, it has been processed
            leave.is_processed_for_credit = True
            leave.save()
    else:
        # If ROOM_ONLY, student does not pay mess fee, so no leave credits apply.
        # But we still mark their approved leaves as processed so they don't clutter calculations.
        for leave in unprocessed_leaves:
            leave.is_processed_for_credit = True
            leave.save()

    # 3. Calculate dues/carry-forward
    previous_dues = student.running_balance
    total_net_payable = (room_rent_applied + mess_fee_applied) - leave_credits_applied + previous_dues

    # 4. Create the Bill record
    bill = Bill.objects.create(
        student=student,
        billing_month=month,
        billing_year=year,
        room_rent_applied=room_rent_applied,
        mess_fee_applied=mess_fee_applied,
        leave_credits_applied=leave_credits_applied,
        previous_dues=previous_dues,
        total_net_payable=total_net_payable
    )

    # 5. Update student's running balance
    student.running_balance = total_net_payable
    student.save()

    return bill


@db_transaction.atomic
def generate_all_bills(month: int, year: int) -> dict:
    """
    Generate bills for all active students for the given month/year.
    """
    created_bills = []
    skipped_students = []
    errors = []

    active_students = Student.objects.filter(is_active=True)

    for student in active_students:
        # Check if already billed
        if Bill.objects.filter(student=student, billing_month=month, billing_year=year).exists():
            skipped_students.append(student)
            continue

        try:
            bill = generate_monthly_bill(student, month, year)
            created_bills.append(bill)
        except Exception as e:
            errors.append({
                'student': student,
                'error': str(e)
            })

    return {
        'created': created_bills,
        'skipped': skipped_students,
        'errors': errors
    }


@db_transaction.atomic
def process_payment(student: Student, amount: Decimal, method: str, date, note: str = "") -> Transaction:
    """
    Record a payment transaction and update the student's running balance.
    """
    if amount <= 0:
        raise ValueError("Payment amount must be positive.")

    txn = Transaction.objects.create(
        student=student,
        amount=amount,
        date=date,
        payment_method=method,
        reference_note=note
    )

    # Decrease running balance by payment amount
    student.running_balance -= amount
    student.save()

    return txn


@db_transaction.atomic
def settle_moveout(student: Student) -> dict:
    """
    Process student move-out settlement.
    Applies the advance deposit to the running balance and deactivates the student profile.
    """
    if not student.is_active:
        raise ValueError("Student has already moved out.")

    balance_before = student.running_balance
    deposit = student.advance_deposit
    final_balance = balance_before - deposit

    # Determine status and message
    if final_balance > 0:
        status = 'dues'
        amount = final_balance
        message = f"Student owes final dues of ₹{final_balance}."
    elif final_balance < 0:
        status = 'refund'
        amount = abs(final_balance)
        message = f"Refund of ₹{abs(final_balance)} is due to the student."
    else:
        status = 'settled'
        amount = Decimal('0.00')
        message = "Account is fully settled. No dues, no refund."

    # Deactivate and clear deposit
    student.is_active = False
    student.advance_deposit = Decimal('0.00')
    student.running_balance = final_balance
    student.save()

    return {
        'status': status,
        'amount': amount,
        'balance_before': balance_before,
        'deposit_applied': deposit,
        'final_balance': final_balance,
        'message': message,
    }


@db_transaction.atomic
def mark_left_today(student: Student) -> Leave:
    """
    Mark student as left today. Opens a new Leave record.
    """
    if student.has_active_leave:
        raise ValueError("Student is already on leave.")

    # Generate current date dynamically using timezone.localdate()
    today = timezone.localdate()

    leave = Leave.objects.create(
        student=student,
        start_date=today,
        end_date=None,
        status=Leave.PENDING
    )
    return leave


@db_transaction.atomic
def mark_returned_today(student: Student) -> Leave:
    """
    Mark student as returned today. Closes the active open Leave.
    If the leave duration is less than the minimum required for credit, auto-approve it.
    """
    try:
        leave = student.leaves.get(end_date__isnull=True)
    except Leave.DoesNotExist:
        raise ValueError("No active leave found for this student.")
    except Leave.MultipleObjectsReturned:
        leave = student.leaves.filter(end_date__isnull=True).order_by('-start_date').first()

    # Generate current date dynamically using timezone.localdate()
    today = timezone.localdate()

    leave.end_date = today
    leave.save()  # Calculates total_days

    # Auto-resolve short leaves to bypass approval queue
    settings = GlobalSettings.load()
    if leave.total_days < settings.min_leave_days_for_credit:
        leave.status = Leave.APPROVED
        leave.save()

    return leave
