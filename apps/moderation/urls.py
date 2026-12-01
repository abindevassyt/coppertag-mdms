from django.urls import path
from . import views

app_name = "moderation"

urlpatterns = [
    path("", views.ModerationDashboardView.as_view(), name="dashboard"),
    path("merchants/<int:pk>/approve/", views.MerchantApproveView.as_view(), name="merchant_approve"),
    path("merchants/<int:pk>/reject/", views.MerchantRejectView.as_view(), name="merchant_reject"),
    path("deals/", views.DealQueueView.as_view(), name="deal_queue"),
    path("deals/<int:pk>/action/", views.DealModerationActionView.as_view(), name="deal_action"),
    path("categories/", views.CategoryListView.as_view(), name="categories"),
    path("categories/create/", views.CategoryCreateView.as_view(), name="category_create"),
    path("categories/<int:pk>/edit/", views.CategoryUpdateView.as_view(), name="category_edit"),
    path("categories/<int:pk>/delete/", views.CategoryDeleteView.as_view(), name="category_delete"),
    path("logs/", views.ActivityLogListView.as_view(), name="logs"),
]
