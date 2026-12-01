from datetime import timedelta
from decimal import Decimal
import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.deals.models import Category, Deal, Redemption
from apps.merchants.models import MerchantProfile


def _seed_deals():
    m_user = User.objects.create_user(email="m@cat.com", password="Password123!", role=User.Role.MERCHANT)
    merchant = MerchantProfile.objects.create(
        user=m_user, business_name="Copper Kettle", city="Bengaluru", is_verified=True
    )
    dining = Category.objects.create(name="Dining", slug="dining")
    tech = Category.objects.create(name="Electronics", slug="electronics")
    now = timezone.now()
    deals = []
    for i in range(5):
        deals.append(
            Deal.objects.create(
                merchant=merchant,
                category=dining if i < 3 else tech,
                title=f"Special Offer {i}",
                description="Delicious wood-fired pizza" if i == 0 else "Wireless headphones",
                original_price=Decimal("1000.00"),
                deal_price=Decimal(str(500 - i * 50)),
                max_redemptions=2,
                per_user_limit=1,
                start_at=now - timedelta(hours=1),
                end_at=now + timedelta(days=7),
                status=Deal.Status.ACTIVE,
            )
        )
    return deals


@pytest.mark.django_db
def test_catalog_get_filters_and_fts(client: Client):
    _seed_deals()
    resp = client.get(reverse("deals:catalog"), {"q": "pizza", "category": "dining", "city": "Bengaluru"})
    assert resp.status_code == 200
    assert b"Special Offer 0" in resp.content
    assert b"Special Offer 3" not in resp.content


@pytest.mark.django_db
def test_comparison_tray_limit_four(client: Client):
    deals = _seed_deals()
    for deal in deals[:4]:
        resp = client.post(reverse("deals:compare_add", args=[deal.pk]))
        assert resp.status_code == 302

    # 5th deal should not be added
    client.post(reverse("deals:compare_add", args=[deals[4].pk]))
    compare_resp = client.get(reverse("deals:compare"))
    assert compare_resp.status_code == 200
    for d in deals[:4]:
        assert d.title.encode() in compare_resp.content
    assert deals[4].title.encode() not in compare_resp.content


@pytest.mark.django_db
def test_atomic_deal_claim_and_voucher_view(client: Client):
    deals = _seed_deals()
    deal = deals[0]
    cust = User.objects.create_user(email="c@cat.com", password="Password123!", role=User.Role.CUSTOMER)
    client.force_login(cust)

    resp = client.post(reverse("deals:claim", args=[deal.pk]))
    assert resp.status_code == 302
    redemption = Redemption.objects.get(deal=deal, customer=cust)
    assert redemption.voucher_code.startswith("MDMS-")

    voucher_resp = client.get(reverse("deals:voucher_detail", args=[redemption.voucher_code]))
    assert voucher_resp.status_code == 200
    assert redemption.voucher_code.encode() in voucher_resp.content
