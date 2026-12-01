from django.contrib import admin
from .models import Bookmark, Category, Deal, Redemption, Review


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "parent", "display_order")
    list_filter = ("parent",)
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Deal)
class DealAdmin(admin.ModelAdmin):
    list_display = ("title", "merchant", "category", "original_price", "deal_price", "discount_pct", "status", "end_at")
    list_filter = ("status", "category", "is_featured")
    search_fields = ("title", "description", "merchant__business_name")
    prepopulated_fields = {"slug": ("title",)}


@admin.register(Redemption)
class RedemptionAdmin(admin.ModelAdmin):
    list_display = ("voucher_code", "deal", "customer", "status", "claimed_at", "redeemed_at")
    list_filter = ("status",)
    search_fields = ("voucher_code", "customer__email", "deal__title")


@admin.register(Bookmark)
class BookmarkAdmin(admin.ModelAdmin):
    list_display = ("customer", "deal", "created_at")


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("deal", "customer", "rating", "created_at")
    list_filter = ("rating",)
