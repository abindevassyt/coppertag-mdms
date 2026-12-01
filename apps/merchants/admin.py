from django.contrib import admin
from .models import MerchantProfile


@admin.register(MerchantProfile)
class MerchantProfileAdmin(admin.ModelAdmin):
    list_display = ("business_name", "city", "user", "is_verified", "created_at")
    list_filter = ("is_verified", "city")
    search_fields = ("business_name", "city", "user__email")
    prepopulated_fields = {"slug": ("business_name",)}
