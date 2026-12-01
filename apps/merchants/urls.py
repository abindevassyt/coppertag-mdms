from django.urls import path
from . import views

app_name = "merchants"

urlpatterns = [
    path("", views.MerchantDashboardView.as_view(), name="dashboard"),
    path("profile/", views.MerchantProfileUpdateView.as_view(), name="profile"),
    path("deals/create/", views.MerchantDealCreateView.as_view(), name="deal_create"),
    path("deals/import/", views.MerchantDealBulkImportView.as_view(), name="deal_bulk_import"),
    path("deals/<int:pk>/edit/", views.MerchantDealUpdateView.as_view(), name="deal_edit"),
    path("deals/<int:pk>/toggle-pause/", views.MerchantDealTogglePauseView.as_view(), name="deal_toggle_pause"),
    path("deals/<int:pk>/duplicate/", views.MerchantDealDuplicateView.as_view(), name="deal_duplicate"),
    path("verify/", views.MerchantVoucherVerifyView.as_view(), name="verify_voucher"),
]
