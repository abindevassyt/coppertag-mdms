from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from PIL import Image
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.deals.models import Category, Deal, Redemption
from apps.merchants.models import MerchantProfile


def _create_merchant(email="m@test.com", verified=True):
    user = User.objects.create_user(email=email, password="Password123!", role=User.Role.MERCHANT)
    profile = MerchantProfile.objects.create(
        user=user, business_name="Test Bistro", city="Bengaluru", is_verified=verified
    )
    return user, profile


@pytest.mark.django_db
def test_unverified_merchant_blocked_from_deal_create(client: Client):
    user, _ = _create_merchant(verified=False)
    client.force_login(user)
    resp = client.get(reverse("merchants:deal_create"))
    assert resp.status_code == 302
    assert resp.url == reverse("merchants:dashboard")


@pytest.mark.django_db
def test_merchant_profile_logo_resize_with_pillow(client: Client, tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    user, profile = _create_merchant(verified=True)
    client.force_login(user)

    img = Image.new("RGB", (800, 600), color="navy")
    buf = BytesIO()
    img.save(buf, format="PNG")
    uploaded = SimpleUploadedFile("logo.png", buf.getvalue(), content_type="image/png")

    resp = client.post(
        reverse("merchants:profile"),
        {
            "business_name": "Updated Bistro",
            "city": "Bengaluru",
            "logo": uploaded,
        },
    )
    assert resp.status_code == 302
    profile.refresh_from_db()
    assert profile.business_name == "Updated Bistro"
    assert profile.logo.name.endswith(".webp")
    saved_img = Image.open(profile.logo.path)
    assert max(saved_img.size) <= 300


@pytest.mark.django_db
def test_merchant_deal_crud_validation_pause_duplicate(client: Client):
    user, profile = _create_merchant(verified=True)
    cat = Category.objects.create(name="Dining", slug="dining")
    client.force_login(user)

    now = timezone.now()
    # Invalid pricing: deal_price >= original_price
    bad_resp = client.post(
        reverse("merchants:deal_create"),
        {
            "category": cat.pk,
            "title": "Bad Deal",
            "original_price": "100.00",
            "deal_price": "120.00",
            "per_user_limit": 1,
            "start_at": now.strftime("%Y-%m-%dT%H:%M"),
            "end_at": (now + timedelta(days=5)).strftime("%Y-%m-%dT%H:%M"),
        },
    )
    assert bad_resp.status_code == 200
    assert not Deal.objects.filter(title="Bad Deal").exists()

    # Valid deal
    good_resp = client.post(
        reverse("merchants:deal_create"),
        {
            "category": cat.pk,
            "title": "Lunch Special",
            "original_price": "500.00",
            "deal_price": "300.00",
            "per_user_limit": 1,
            "start_at": now.strftime("%Y-%m-%dT%H:%M"),
            "end_at": (now + timedelta(days=5)).strftime("%Y-%m-%dT%H:%M"),
        },
    )
    assert good_resp.status_code == 302
    deal = Deal.objects.get(title="Lunch Special")
    assert deal.discount_pct == 40
    assert deal.status == Deal.Status.PENDING

    # Activate and toggle pause
    deal.status = Deal.Status.ACTIVE
    deal.save()
    client.post(reverse("merchants:deal_toggle_pause", args=[deal.pk]))
    deal.refresh_from_db()
    assert deal.status == Deal.Status.PAUSED

    # Duplicate
    dup_resp = client.post(reverse("merchants:deal_duplicate", args=[deal.pk]))
    assert dup_resp.status_code == 302
    assert Deal.objects.filter(title="Lunch Special (Copy)").exists()


@pytest.mark.django_db
def test_merchant_voucher_verification(client: Client):
    m_user, profile = _create_merchant(verified=True)
    cust = User.objects.create_user(email="c@test.com", password="Password123!", role=User.Role.CUSTOMER)
    cat = Category.objects.create(name="Dining", slug="dining")
    now = timezone.now()
    deal = Deal.objects.create(
        merchant=profile,
        category=cat,
        title="Dinner Offer",
        original_price=Decimal("1000.00"),
        deal_price=Decimal("600.00"),
        start_at=now - timedelta(hours=1),
        end_at=now + timedelta(days=5),
        status=Deal.Status.ACTIVE,
    )
    redemption = Redemption.objects.create(deal=deal, customer=cust, voucher_code="MDMS-TEST1234")

    client.force_login(m_user)
    resp = client.post(reverse("merchants:verify_voucher"), {"voucher_code": "mdms-test1234"})
    assert resp.status_code == 302
    redemption.refresh_from_db()
    assert redemption.status == Redemption.Status.REDEEMED
    assert redemption.redeemed_at is not None
