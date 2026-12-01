from django.urls import path
from . import views

app_name = "deals"

urlpatterns = [
    path("", views.DealCatalogView.as_view(), name="catalog"),
    path("compare/", views.CompareTrayView.as_view(), name="compare"),
    path("compare/add/<int:pk>/", views.CompareAddView.as_view(), name="compare_add"),
    path("compare/remove/<int:pk>/", views.CompareRemoveView.as_view(), name="compare_remove"),
    path("compare/clear/", views.CompareClearView.as_view(), name="compare_clear"),
    path("my-claims/", views.CustomerClaimsView.as_view(), name="my_claims"),
    path("bookmarks/", views.CustomerBookmarksView.as_view(), name="bookmarks"),
    path("vouchers/<str:voucher_code>/", views.VoucherDetailView.as_view(), name="voucher_detail"),
    path("<int:pk>/claim/", views.DealClaimView.as_view(), name="claim"),
    path("<int:pk>/bookmark/", views.BookmarkToggleView.as_view(), name="bookmark_toggle"),
    path("<int:pk>/review/", views.DealReviewCreateView.as_view(), name="review_create"),
    path("<slug:slug>/", views.DealDetailView.as_view(), name="detail"),
]
