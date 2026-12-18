from django.db import models
import uuid
from django.db import models
from django.utils import timezone


class PointRate(models.Model):
    """Admin-configurable points per recyclable material."""
    MATERIAL_CHOICES = [
        ('PET', 'PET Plastic Bottle'),
        ('HDPE', 'HDPE Plastic Bottle'),
        ('CAN', 'Aluminum Can'),
        ('GLASS', 'Glass Bottle'),
    ]
    material_code = models.CharField(max_length=10, choices=MATERIAL_CHOICES, unique=True)
    points_per_unit = models.PositiveIntegerField(default=5)
    min_weight_grams = models.FloatField(default=5.0)
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.get_material_code_display()} = {self.points_per_unit} pts"


class DepositTransaction(models.Model):
    """One complete student recycling session at the kiosk."""
    transaction_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    student_id_number = models.CharField(max_length=32, blank=True, null=True)  # Optional if anonymous
    total_items = models.PositiveIntegerField(default=0)
    total_weight_grams = models.FloatField(default=0.0)
    total_points = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return f"TX {str(self.transaction_id)[:8]} | {self.total_points} pts"


class DepositItem(models.Model):
    """Individual bottle/can verified by ML + Load Cell + Inductive Sensor."""
    transaction = models.ForeignKey(DepositTransaction, related_name='items', on_delete=models.CASCADE)
    material_code = models.CharField(max_length=10)
    measured_weight_grams = models.FloatField(default=0.0)
    points_awarded = models.PositiveIntegerField(default=0)
    recorded_at = models.DateTimeField(auto_now_add=True)


class QRReceipt(models.Model):
    """Tamper-proof QR voucher printed on the 58mm thermal printer."""
    STATUS_CHOICES = [
        ('UNCLAIMED', 'Unclaimed (Active)'),
        ('REDEEMED', 'Redeemed'),
        ('EXPIRED', 'Expired'),
        ('VOID', 'Voided by Admin'),
    ]
    receipt_code = models.CharField(max_length=20, unique=True)  # e.g., BRS-20261201-8F3A
    transaction = models.OneToOneField(DepositTransaction, related_name='receipt', on_delete=models.CASCADE)
    points_value = models.PositiveIntegerField()
    hmac_signature = models.CharField(max_length=64)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default='UNCLAIMED')
    printed_successfully = models.BooleanField(default=False)
    issued_at = models.DateTimeField(default=timezone.now)
    redeemed_at = models.DateTimeField(blank=True, null=True)
    redeemed_by = models.CharField(max_length=100, blank=True, null=True)

    def __str__(self):
        return f"{self.receipt_code} ({self.points_value} pts - {self.status})"


class MachineStatusLog(models.Model):
    """Stores bin fullness (JSN-SR04T) and battery voltage updates for the Admin Dashboard."""
    bin_fill_percent = models.PositiveIntegerField(default=0)
    battery_voltage = models.FloatField(default=12.0)
    is_jammed = models.BooleanField(default=False)
    note = models.CharField(max_length=255, blank=True)
    logged_at = models.DateTimeField(auto_now_add=True)
