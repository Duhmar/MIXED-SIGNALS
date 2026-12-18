from django.urls import path
from . import views

urlpatterns = [
    path('api/session/complete/', views.finalize_deposit_session, name='finalize_session'),
    path('dashboard/', views.admin_dashboard, name='admin_dashboard'),
    path('dashboard/export-csv/', views.export_transactions_csv, name='export_csv'),
]