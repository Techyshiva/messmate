"""
MessMate — models.py
====================
Defines all database models for the Hostel & Mess Management System.

Models:
    GlobalSettings  — Singleton: stores global mess fee per month
    Student         — Core entity for each hostel resident
    Leave           — Exception-based attendance record
    Transaction     — Payment records (reduces running balance)
    Bill            — Monthly generated bill record
"""

from decimal import Decimal
from django.db import models
from django.utils import timezone
from django.core.exceptions import ValidationError


# ---------------------------------------------------------------------------
# 1. GlobalSettings — Singleton model
# ---------------------------------------------------------------------------

class GlobalSettings(models.Model):
    """
    Singleton model holding system-wide configuration.
    Only ONE instance (pk=1) is ever allowed.

    Usage:
        settings = GlobalSettings.load()
        fee = settings.mess_fee_per_month
    """
    mess_fee_per_month = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Mess Fee Per Month (₹)",
        help_text="Global monthly mess charge applied to all mess-subscribed students."
    )
    min_leave_days_for_credit = models.PositiveIntegerField(
        default=10,
        verbose_name="Minimum Leave Days for Credit",
        help_text=(
            "Number of consecutive leave days required before a student "
            "qualifies for a mess-fee discount. Default is 10."
        )
    )

    class Meta:
        verbose_name = "Global Settings"
        verbose_name_plural = "Global Settings"
        constraints = [
            # Database-level enforcement: only pk=1 is valid
            # Django 6+ uses `condition=` instead of the old `check=` parameter
            models.CheckConstraint(condition=models.Q(pk=1), name='singleton_global_settings')
        ]

    def save(self, *args, **kwargs):
        """Always save as pk=1 to enforce singleton pattern."""
        self.pk = 1
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        """Prevent deletion of the singleton instance."""
        raise ValidationError("GlobalSettings cannot be deleted. Update it instead.")

    @classmethod
    def load(cls):
        """
        Return the singleton instance, creating it with defaults if it doesn't exist.
        Always use this method to retrieve settings.
        """
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self):
        return f"Global Settings (Mess Fee: ₹{self.mess_fee_per_month}/month)"


# ---------------------------------------------------------------------------
# 2. Student — Core entity
# ---------------------------------------------------------------------------

class Student(models.Model):
    """
    Represents a hostel resident. Never deleted on move-out — is_active is set
    to False to preserve full financial history (Data Preservation rule).

    Running Balance Convention:
        Positive  → Student owes money to the PG (dues)
        Negative  → PG owes money to student (credit/overpaid)
        Zero      → Fully settled
    """

    # Subscription type choices
    ROOM_ONLY = 'ROOM'
    MESS_ONLY = 'MESS'
    BOTH = 'BOTH'
    SUBSCRIPTION_CHOICES = [
        (ROOM_ONLY, 'Room Only'),
        (MESS_ONLY, 'Mess Only'),
        (BOTH, 'Room + Mess (Both)'),
    ]

    name = models.CharField(max_length=100, verbose_name="Full Name")
    phone = models.CharField(
        max_length=15,
        blank=True,
        null=True,
        verbose_name="Phone Number",
        help_text="Student or parent contact number"
    )
    room_number = models.CharField(max_length=10, verbose_name="Room Number")
    subscription_type = models.CharField(
        max_length=10,
        choices=SUBSCRIPTION_CHOICES,
        default=BOTH,
        verbose_name="Subscription Type"
    )
    base_room_rent = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Base Room Rent (₹/month)"
    )
    advance_deposit = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Advance Deposit Vault (₹)",
        help_text="Security deposit paid by student. Applied during move-out settlement."
    )
    running_balance = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Running Balance (₹)",
        help_text="Cumulative dues. Positive = student owes PG. Negative = PG owes student."
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name="Active Resident",
        help_text="Uncheck on move-out. History is always preserved."
    )
    joined_date = models.DateField(
        default=timezone.now,
        verbose_name="Joining Date"
    )

    class Meta:
        verbose_name = "Student"
        verbose_name_plural = "Students"
        ordering = ['room_number', 'name']

    def __str__(self):
        status = "Active" if self.is_active else "Moved Out"
        return f"{self.name} | Room {self.room_number} | {self.get_subscription_type_display()} | [{status}]"

    @property
    def has_active_leave(self):
        """Returns True if the student currently has an open leave (no end_date)."""
        return self.leaves.filter(end_date__isnull=True).exists()

    @property
    def active_leave(self):
        """Returns the open Leave object if student is currently on leave, else None."""
        return self.leaves.filter(end_date__isnull=True).first()

    @property
    def balance_display(self):
        """Human-readable balance string with ₹ symbol."""
        if self.running_balance > 0:
            return f"₹{self.running_balance} (Due)"
        elif self.running_balance < 0:
            return f"₹{abs(self.running_balance)} (Credit)"
        return "₹0 (Settled)"


# ---------------------------------------------------------------------------
# 3. Leave — Exception-based attendance
# ---------------------------------------------------------------------------

class Leave(models.Model):
    """
    Records student absences. The system assumes 100% presence by default;
    only leaves are tracked (exception-based attendance).

    Minimum Leave Days Rule (configurable via GlobalSettings):
        Leave credit for mess is only applied if total_days >= min_leave_days_for_credit.
        Shorter leaves are ignored for financial calculations.

    Approval Workflow:
        Leaves start as PENDING. Admin must APPROVE them for billing credit.
        REJECTED leaves are never processed for credit.

    Cross-Month Rule:
        If a leave spans across month-end billing, the billing runs without
        the leave credit. When the leave is eventually closed, approved, and
        total_days meets the threshold, the credit is applied in the NEXT bill
        via is_processed_for_credit flag.
    """

    # Status choices for the approval workflow
    PENDING  = 'PENDING'
    APPROVED = 'APPROVED'
    REJECTED = 'REJECTED'
    STATUS_CHOICES = [
        (PENDING,  'Pending Review'),
        (APPROVED, 'Approved'),
        (REJECTED, 'Rejected'),
    ]

    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name='leaves',
        verbose_name="Student"
    )
    start_date = models.DateField(verbose_name="Leave Start Date")
    end_date = models.DateField(
        null=True,
        blank=True,
        verbose_name="Leave End Date",
        help_text="Leave blank if student has not yet returned."
    )
    total_days = models.PositiveIntegerField(
        default=0,
        verbose_name="Total Days Absent",
        help_text="Auto-calculated from start and end dates."
    )
    status = models.CharField(
        max_length=10,
        choices=STATUS_CHOICES,
        default=PENDING,
        verbose_name="Approval Status",
        help_text="Admin must Approve a leave before it can generate billing credits."
    )
    is_processed_for_credit = models.BooleanField(
        default=False,
        verbose_name="Credit Applied?",
        help_text="True once the leave credit has been applied to a bill."
    )
    admin_note = models.TextField(
        blank=True,
        verbose_name="Admin Note",
        help_text="Optional note when approving or rejecting a leave."
    )

    class Meta:
        verbose_name = "Leave"
        verbose_name_plural = "Leaves"
        ordering = ['-start_date']

    def save(self, *args, **kwargs):
        """Auto-calculate total_days when end_date is set."""
        if self.start_date and self.end_date:
            delta = self.end_date - self.start_date
            self.total_days = max(delta.days, 0)
        else:
            self.total_days = 0
        super().save(*args, **kwargs)

    def clean(self):
        """Validate that end_date is not before start_date."""
        if self.end_date and self.start_date and self.end_date < self.start_date:
            raise ValidationError("Leave end date cannot be before start date.")

    @property
    def qualifies_for_credit(self):
        """
        Returns True if this leave is APPROVED, closed (end_date set), and
        meets the minimum days threshold from GlobalSettings.

        Note: This property uses the live settings threshold. The billing
        engine also checks this via get_pending_credits() which passes the
        threshold explicitly for consistency within atomic transactions.
        """
        if self.end_date is None:
            return False
        if self.status != Leave.APPROVED:
            return False
        threshold = GlobalSettings.load().min_leave_days_for_credit
        return self.total_days >= threshold

    @property
    def is_pending(self):
        """Returns True if this leave is awaiting admin review."""
        return self.status == Leave.PENDING

    @property
    def is_approved(self):
        """Returns True if this leave has been approved."""
        return self.status == Leave.APPROVED

    @property
    def is_rejected(self):
        """Returns True if this leave has been rejected."""
        return self.status == Leave.REJECTED

    @property
    def is_open(self):
        """Returns True if the student is currently on this leave."""
        return self.end_date is None

    def __str__(self):
        end = self.end_date.strftime('%d %b %Y') if self.end_date else "Ongoing"
        return (
            f"{self.student.name} | {self.start_date.strftime('%d %b %Y')} → {end} "
            f"| {self.total_days} days"
        )


# ---------------------------------------------------------------------------
# 4. Transaction — Payment records
# ---------------------------------------------------------------------------

class Transaction(models.Model):
    """
    Records payments made by (or for) a student.
    Each transaction DECREASES the student's running_balance.

    The running_balance update happens in services.process_payment(),
    NOT automatically on save, to keep the model layer clean.
    """

    UPI = 'UPI'
    CASH = 'CASH'
    BANK_TRANSFER = 'BANK'
    PAYMENT_METHOD_CHOICES = [
        (UPI, 'UPI'),
        (CASH, 'Cash'),
        (BANK_TRANSFER, 'Bank Transfer'),
    ]

    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name='transactions',
        verbose_name="Student"
    )
    amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        verbose_name="Amount Paid (₹)",
        help_text="Always a positive value representing the payment received."
    )
    date = models.DateField(default=timezone.now, verbose_name="Payment Date")
    payment_method = models.CharField(
        max_length=10,
        choices=PAYMENT_METHOD_CHOICES,
        default=CASH,
        verbose_name="Payment Method"
    )
    reference_note = models.TextField(
        blank=True,
        verbose_name="Reference / Note",
        help_text="UPI transaction ID, cheque number, or any memo."
    )

    class Meta:
        verbose_name = "Transaction"
        verbose_name_plural = "Transactions"
        ordering = ['-date']

    def __str__(self):
        return (
            f"₹{self.amount} by {self.student.name} via "
            f"{self.get_payment_method_display()} on {self.date}"
        )


# ---------------------------------------------------------------------------
# 5. Bill — Monthly generated bill record
# ---------------------------------------------------------------------------

class Bill(models.Model):
    """
    Snapshot of a student's monthly bill. Created by the end-of-month
    billing cycle (services.generate_monthly_bill).

    Billing Formula:
        total_net_payable = (room_rent_applied + mess_fee_applied)
                            - leave_credits_applied
                            + previous_dues
    """
    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name='bills',
        verbose_name="Student"
    )
    billing_month = models.PositiveIntegerField(
        verbose_name="Billing Month (1–12)"
    )
    billing_year = models.PositiveIntegerField(verbose_name="Billing Year")

    # Charge components
    room_rent_applied = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Room Rent (₹)"
    )
    mess_fee_applied = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Mess Fee (₹)"
    )
    leave_credits_applied = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Leave Credits Deducted (₹)",
        help_text="Total mess fee credit for qualifying leaves in this billing cycle."
    )

    # Carry-forward
    previous_dues = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Previous Balance (₹)",
        help_text="Student's running_balance BEFORE this bill was generated."
    )

    # Result
    total_net_payable = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        verbose_name="Total Net Payable (₹)"
    )

    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Generated At")

    class Meta:
        verbose_name = "Bill"
        verbose_name_plural = "Bills"
        ordering = ['-billing_year', '-billing_month']
        # Prevent duplicate bills for the same student / month / year
        unique_together = [('student', 'billing_month', 'billing_year')]

    def __str__(self):
        import calendar
        month_name = calendar.month_name[self.billing_month]
        return (
            f"Bill: {self.student.name} | {month_name} {self.billing_year} | "
            f"₹{self.total_net_payable}"
        )

    @property
    def month_name(self):
        import calendar
        return calendar.month_name[self.billing_month]
