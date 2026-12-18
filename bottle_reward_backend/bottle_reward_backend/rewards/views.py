from django.shortcuts import render

import csv
import uuid
from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction
from django.db.models import Sum
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.utils import timezone
from rest_framework.decorators import api_view
from .models import DepositItem, DepositTransaction, MachineStatusLog, PointRate, QRReceipt
from .services import build_qr_payload, print_58mm_qr_receipt, verify_and_redeem_qr


@api_view(['POST'])
def finalize_deposit_session(request):
    """
    Called by Group 5 UI when student finishes inserting bottles.
    Expected JSON:
    {
      "student_id_number": "2023-00142",
      "items": [
        {"material_code": "PET", "weight_grams": 18.5},
        {"material_code": "CAN", "weight_grams": 14.2}
      ]
    }
    """
    items_data = request.data.get('items', [])
    student_id = request.data.get('student_id_number', '')

    if not items_data:
        return JsonResponse({"error": "No deposited items provided."}, status=400)

    rates = {r.material_code: r.points_per_unit for r in PointRate.objects.filter(is_active=True)}

    with transaction.atomic():
        tx = DepositTransaction.objects.create(student_id_number=student_id)
        total_pts = 0
        total_wt = 0.0

        for item in items_data:
            code = item.get('material_code', 'PET').upper()
            wt = float(item.get('weight_grams', 0.0))
            pts = rates.get(code, 5)
            DepositItem.objects.create(
                transaction=tx,
                material_code=code,
                measured_weight_grams=wt,
                points_awarded=pts,
            )
            total_pts += pts
            total_wt += wt

        tx.total_items = len(items_data)
        tx.total_weight_grams = round(total_wt, 2)
        tx.total_points = total_pts
        tx.save()

        receipt_code = f"BRS-{timezone.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:4].upper()}"
        qr_payload, sig = build_qr_payload(receipt_code, total_pts)

        receipt = QRReceipt.objects.create(
            receipt_code=receipt_code,
            transaction=tx,
            points_value=total_pts,
            hmac_signature=sig,
        )

    printed = print_58mm_qr_receipt(receipt, qr_payload)
    receipt.printed_successfully = printed
    receipt.save(update_fields=['printed_successfully'])

    return JsonResponse({
        "status": "success",
        "receipt_code": receipt.receipt_code,
        "total_items": tx.total_items,
        "total_points": tx.total_points,
        "qr_payload": qr_payload,
        "printed": printed,
    })


@staff_member_required
def admin_dashboard(request):
    """Main Admin Dashboard showing points metrics, recent QR receipts, and bin health."""
    redemption_result = None
    if request.method == 'POST' and 'qr_payload' in request.POST:
        redemption_result = verify_and_redeem_qr(
            request.POST['qr_payload'],
            admin_username=request.user.username
        )

    total_bottles = DepositTransaction.objects.aggregate(total=Sum('total_items'))['total'] or 0
    total_issued = QRReceipt.objects.aggregate(total=Sum('points_value'))['total'] or 0
    total_redeemed = QRReceipt.objects.filter(status='REDEEMED').aggregate(total=Sum('points_value'))['total'] or 0

    context = {
        'total_bottles': total_bottles,
        'total_issued': total_issued,
        'total_redeemed': total_redeemed,
        'unclaimed_points': total_issued - total_redeemed,
        'recent_receipts': QRReceipt.objects.select_related('transaction').order_by('-issued_at')[:20],
        'latest_telemetry': MachineStatusLog.objects.order_by('-logged_at').first(),
        'redemption_result': redemption_result,
    }
    return render(request, 'rewards/dashboard.html', context)


@staff_member_required
def export_transactions_csv(request):
    """One-click CSV report download for grading/documentation."""
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="bottle_reward_records.csv"'
    writer = csv.writer(response)
    writer.writerow(['Receipt Code', 'Student ID', 'Bottles', 'Points', 'Status', 'Issued At', 'Redeemed At'])

    for r in QRReceipt.objects.select_related('transaction').order_by('-issued_at'):
        writer.writerow([
            r.receipt_code,
            r.transaction.student_id_number or 'Anonymous',
            r.transaction.total_items,
            r.points_value,
            r.status,
            r.issued_at.strftime('%Y-%m-%d %H:%M:%S'),
            r.redeemed_at.strftime('%Y-%m-%d %H:%M:%S') if r.redeemed_at else '',
        ])
    return response