from django.conf import settings
from django.db import models
from django.utils.text import slugify


class MerchantProfile(models.Model):
    """Stores merchant storefront details, verification status, and public contact info."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="merchant_profile",
    )
    business_name = models.CharField(max_length=150)
    slug = models.SlugField(max_length=170, unique=True)
    logo = models.ImageField(upload_to="merchants/logos/", blank=True, null=True)
    logo_url = models.URLField(max_length=500, blank=True)
    city = models.CharField(max_length=100, db_index=True)
    address = models.CharField(max_length=255, blank=True)
    phone = models.CharField(max_length=32, blank=True)
    description = models.TextField(blank=True)
    is_verified = models.BooleanField(default=False, db_index=True)
    rejection_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "merchants_profile"
        ordering = ["business_name"]

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.business_name) or "merchant"
            slug = base_slug
            counter = 1
            while MerchantProfile.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base_slug}-{counter}"
                counter += 1
            self.slug = slug
        super().save(*args, **kwargs)

    @property
    def display_logo_url(self):
        if self.logo:
            return self.logo.url
        return self.logo_url

    def __str__(self):
        status = "Verified" if self.is_verified else "Pending"
        return f"{self.business_name} ({status})"
