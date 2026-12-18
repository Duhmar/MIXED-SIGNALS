from django.contrib import admin
from .models import DepositItem, DepositTransaction, MachineStatusLog, PointRate, QRReceipt


@admin.register(PointRate)
class PointRateAdmin(admin.ModelAdmin):
    list_display = ('material_code', 'points_per_unit', 'min_weight_grams', 'is_active', 'updated_at')
    list_editable = ('points_per_unit', 'min_weight_grams', 'is_active')


class DepositItemInline(admin.TabularInline):
    model = DepositItem
    extra = 0
    readonly_fields = ('material_code', 'measured_weight_grams', 'points_awarded', 'recorded_at')


@admin.register(DepositTransaction)
class DepositTransactionAdmin(admin.ModelAdmin):
    list_display = ('transaction_id', 'student_id_number', 'total_items', 'total_weight_grams', 'total_points', 'created_at')
    search_fields = ('transaction_id', 'student_id_number')
    inlines = [DepositItemInline]


@admin.register(QRReceipt)
class QRReceiptAdmin(admin.ModelAdmin):
    list_display = ('receipt_code', 'points_value', 'status', 'printed_successfully', 'issued_at', 'redeemed_at', 'redeemed_by')
    list_filter = ('status', 'printed_successfully')
    search_fields = ('receipt_code',)


@admin.register(MachineStatusLog)
class MachineStatusLogAdmin(admin.ModelAdmin):
    list_display = ('logged_at', 'bin_fill_percent', 'battery_voltage', 'is_jammed', 'note')
    list_filter = ('is_jammed',)