from datetime import timedelta
from decimal import Decimal
import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.deals.models import Category, Deal
from apps.merchants.models import MerchantProfile
from apps.moderation.models import ActivityLog


@pytest.mark.django_db
def test_non_admin_denied_moderation_access(client: Client):
    cust = User.objects.create_user(email="cust@mod.com", password="Password123!", role=User.Role.CUSTOMER)
    client.force_login(cust)
    resp = client.get(reverse("moderation:dashboard"))
    assert resp.status_code == 403


@pytest.mark.django_db
def test_admin_merchant_verification_and_audit_log(client: Client):
    admin = User.objects.create_user(email="admin@mod.com", password="Password123!", role=User.Role.ADMIN)
    m_user = User.objects.create_user(email="m@mod.com", password="Password123!", role=User.Role.MERCHANT)
    profile = MerchantProfile.objects.create(user=m_user, business_name="New Cafe", city="Mumbai", is_verified=False)

    client.force_login(admin)
    resp = client.post(reverse("moderation:merchant_approve", args=[profile.pk]))
    assert resp.status_code == 302
    profile.refresh_from_db()
    assert profile.is_verified is True
    assert ActivityLog.objects.filter(action="MERCHANT_APPROVED", target_id=str(profile.pk)).exists()


@pytest.mark.django_db
def test_admin_deal_approval_rejection_and_category_crud(client: Client):
    admin = User.objects.create_user(email="admin2@mod.com", password="Password123!", role=User.Role.ADMIN)
    m_user = User.objects.create_user(email="m2@mod.com", password="Password123!", role=User.Role.MERCHANT)
    profile = MerchantProfile.objects.create(user=m_user, business_name="Tech Spot", city="Delhi", is_verified=True)
    cat = Category.objects.create(name="Gadgets", slug="gadgets")
    now = timezone.now()
    deal = Deal.objects.create(
        merchant=profile,
        category=cat,
        title="USB Hub",
        original_price=Decimal("1000.00"),
        deal_price=Decimal("500.00"),
        start_at=now,
        end_at=now + timedelta(days=5),
        status=Deal.Status.PENDING,
    )

    client.force_login(admin)
    client.post(reverse("moderation:deal_action", args=[deal.pk]), {"action": "approve"})
    deal.refresh_from_db()
    assert deal.status == Deal.Status.ACTIVE

    client.post(
        reverse("moderation:deal_action", args=[deal.pk]),
        {"action": "suspend", "reason": "Pricing mismatch"},
    )
    deal.refresh_from_db()
    assert deal.status == Deal.Status.SUSPENDED
    assert ActivityLog.objects.filter(action="DEAL_SUSPENDED", target_id=str(deal.pk)).exists()

    # Category creation & searchable logs
    client.post(reverse("moderation:category_create"), {"name": "Travel", "slug": "travel", "display_order": 5})
    assert Category.objects.filter(slug="travel").exists()

    logs_resp = client.get(reverse("moderation:logs"), {"q": "DEAL_SUSPENDED"})
    assert logs_resp.status_code == 200
    assert b"DEAL_SUSPENDED" in logs_resp.content
