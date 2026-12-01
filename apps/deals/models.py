from decimal import Decimal, ROUND_HALF_UP
from django.conf import settings
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVector, SearchVectorField
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q, Value
from django.utils import timezone
from django.utils.text import slugify

from apps.merchants.models import MerchantProfile


class Category(models.Model):
    """Hierarchical category taxonomy for deals."""

    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=120, unique=True)
    parent = models.ForeignKey(
        "self",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="children",
    )
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "catalog_category"
        ordering = ["display_order", "name"]
        verbose_name_plural = "Categories"

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.name) or "category"
            slug = base_slug
            counter = 1
            while Category.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base_slug}-{counter}"
                counter += 1
            self.slug = slug
        super().save(*args, **kwargs)

    def __str__(self):
        if self.parent:
            return f"{self.parent.name} > {self.name}"
        return self.name


class Deal(models.Model):
    """Core promotional deal entity."""

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        PENDING = "PENDING", "Pending Review"
        ACTIVE = "ACTIVE", "Active"
        PAUSED = "PAUSED", "Paused"
        REJECTED = "REJECTED", "Rejected"
        SUSPENDED = "SUSPENDED", "Suspended"
        EXPIRED = "EXPIRED", "Expired"

    merchant = models.ForeignKey(
        MerchantProfile,
        on_delete=models.CASCADE,
        related_name="deals",
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="deals",
    )
    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True)
    description = models.TextField(blank=True)
    terms = models.TextField(blank=True, help_text="Redemption terms and conditions.")
    original_price = models.DecimalField(max_digits=10, decimal_places=2)
    deal_price = models.DecimalField(max_digits=10, decimal_places=2)
    discount_pct = models.PositiveSmallIntegerField(default=0, editable=False)
    promo_code = models.CharField(max_length=40, blank=True)
    max_redemptions = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Leave blank for unlimited claims.",
    )
    per_user_limit = models.PositiveIntegerField(default=1)
    claims_count = models.PositiveIntegerField(default=0)
    views_count = models.PositiveIntegerField(default=0)
    is_featured = models.BooleanField(default=False)
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
    )
    rejection_reason = models.TextField(blank=True)
    search_vector = SearchVectorField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "deals_deal"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "end_at"], name="deal_status_end_idx"),
            models.Index(fields=["category", "discount_pct"], name="deal_cat_discount_idx"),
            models.Index(
                fields=["end_at", "deal_price"],
                condition=Q(status="ACTIVE"),
                name="deal_active_end_price_idx",
            ),
            GinIndex(fields=["search_vector"], name="deal_search_vector_gin"),
        ]

    def clean(self):
        super().clean()
        if self.original_price is not None and self.deal_price is not None:
            if self.original_price <= Decimal("0.00"):
                raise ValidationError({"original_price": "Original price must be greater than zero."})
            if self.deal_price < Decimal("0.00"):
                raise ValidationError({"deal_price": "Deal price cannot be negative."})
            if self.deal_price >= self.original_price:
                raise ValidationError({"deal_price": "Deal price must be strictly less than original price."})
        if self.start_at and self.end_at and self.end_at <= self.start_at:
            raise ValidationError({"end_at": "End time must be after start time."})

    def compute_discount_pct(self) -> int:
        if not self.original_price or self.original_price <= Decimal("0.00"):
            return 0
        savings = self.original_price - self.deal_price
        pct = (savings / self.original_price) * Decimal("100")
        return max(0, min(100, int(pct.quantize(Decimal("1"), rounding=ROUND_HALF_UP))))

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.title) or "deal"
            slug = base_slug
            counter = 1
            while Deal.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base_slug}-{counter}"
                counter += 1
            self.slug = slug
        self.discount_pct = self.compute_discount_pct()
        super().save(*args, **kwargs)
        # Update PostgreSQL SearchVectorField when saved
        update_fields = kwargs.get("update_fields")
        if update_fields is None or not set(update_fields).issubset({"claims_count", "views_count", "search_vector"}):
            merchant_name = self.merchant.business_name if self.merchant_id else ""
            Deal.objects.filter(pk=self.pk).update(
                search_vector=(
                    SearchVector("title", weight="A")
                    + SearchVector("description", weight="B")
                    + SearchVector(Value(merchant_name), weight="B")
                )
            )

    @property
    def savings_amount(self) -> Decimal:
        return (self.original_price - self.deal_price).quantize(Decimal("0.01"))

    @property
    def remaining_quota(self):
        if self.max_redemptions is None:
            return None
        return max(0, self.max_redemptions - self.claims_count)

    @property
    def is_live(self) -> bool:
        now = timezone.now()
        return (
            self.status == self.Status.ACTIVE
            and self.merchant.is_verified
            and self.start_at <= now <= self.end_at
            and (self.max_redemptions is None or self.claims_count < self.max_redemptions)
        )

    def __str__(self):
        return f"{self.title} ({self.discount_pct}% off)"


class Redemption(models.Model):
    """Tracks customer deal claims and merchant-verified redemptions."""

    class Status(models.TextChoices):
        CLAIMED = "CLAIMED", "Claimed"
        REDEEMED = "REDEEMED", "Redeemed"
        EXPIRED = "EXPIRED", "Expired"
        CANCELLED = "CANCELLED", "Cancelled"

    deal = models.ForeignKey(
        Deal,
        on_delete=models.CASCADE,
        related_name="redemptions",
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="redemptions",
    )
    voucher_code = models.CharField(max_length=32, unique=True)
    claimed_at = models.DateTimeField(auto_now_add=True)
    redeemed_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.CLAIMED,
    )

    class Meta:
        db_table = "deals_redemption"
        ordering = ["-claimed_at"]

    def __str__(self):
        return f"{self.voucher_code} - {self.deal.title} ({self.status})"


class Bookmark(models.Model):
    """Allows customers to save deals for later review."""

    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="bookmarks",
    )
    deal = models.ForeignKey(
        Deal,
        on_delete=models.CASCADE,
        related_name="bookmarks",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "deals_bookmark"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["customer", "deal"],
                name="unique_customer_deal_bookmark",
            )
        ]

    def __str__(self):
        return f"{self.customer.email} -> {self.deal.title}"


class Review(models.Model):
    """V2 verified-redeemer ratings and feedback."""

    deal = models.ForeignKey(
        Deal,
        on_delete=models.CASCADE,
        related_name="reviews",
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reviews",
    )
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "deals_review"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["deal", "customer"],
                name="unique_customer_deal_review",
            )
        ]

    def __str__(self):
        return f"{self.deal.title} - {self.rating}/5 by {self.customer.email}"
