from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
import pytest
from django.core import mail
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connections
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.deals.models import Category, Deal, Redemption, Review
from apps.deals.services import DealClaimError, claim_deal_atomic
from apps.merchants.models import MerchantProfile
from apps.notifications.tasks import expire_ended_deals, send_weekly_digest_emails


@pytest.mark.django_db
def test_deal_model_pricing_and_date_validation():
    m_user = User.objects.create_user(email="m@price.com", password="Password123!", role=User.Role.MERCHANT)
    merchant = MerchantProfile.objects.create(user=m_user, business_name="Price Co", city="Pune", is_verified=True)
    cat = Category.objects.create(name="Dining", slug="dining-price")
    now = timezone.now()

    bad_price = Deal(
        merchant=merchant,
        category=cat,
        title="Bad Price",
        original_price=Decimal("100.00"),
        deal_price=Decimal("100.00"),
        start_at=now,
        end_at=now + timedelta(days=1),
    )
    with pytest.raises(ValidationError):
        bad_price.full_clean()

    bad_dates = Deal(
        merchant=merchant,
        category=cat,
        title="Bad Dates",
        original_price=Decimal("100.00"),
        deal_price=Decimal("60.00"),
        start_at=now + timedelta(days=2),
        end_at=now + timedelta(days=1),
    )
    with pytest.raises(ValidationError):
        bad_dates.full_clean()

    good = Deal.objects.create(
        merchant=merchant,
        category=cat,
        title="Good Deal",
        original_price=Decimal("250.00"),
        deal_price=Decimal("150.00"),
        start_at=now,
        end_at=now + timedelta(days=3),
    )
    assert good.discount_pct == 40


@pytest.mark.django_db(transaction=True)
def test_concurrent_deal_claim_prevents_overselling():
    m_user = User.objects.create_user(email="m@race.com", password="Password123!", role=User.Role.MERCHANT)
    merchant = MerchantProfile.objects.create(user=m_user, business_name="Race Bistro", city="Bengaluru", is_verified=True)
    cat = Category.objects.create(name="Dining", slug="dining-race")
    now = timezone.now()
    deal = Deal.objects.create(
        merchant=merchant,
        category=cat,
        title="Limited 2-Seat Offer",
        original_price=Decimal("1000.00"),
        deal_price=Decimal("500.00"),
        max_redemptions=2,
        per_user_limit=1,
        start_at=now - timedelta(hours=1),
        end_at=now + timedelta(days=2),
        status=Deal.Status.ACTIVE,
    )
    customers = [
        User.objects.create_user(email=f"racer{i}@test.com", password="Password123!", role=User.Role.CUSTOMER)
        for i in range(5)
    ]

    def worker(cust):
        connections.close_all()
        try:
            claim_deal_atomic(deal.pk, cust)
            return "ok"
        except DealClaimError:
            return "rejected"
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=5) as pool:
        outcomes = list(pool.map(worker, customers))

    assert outcomes.count("ok") == 2
    assert outcomes.count("rejected") == 3
    deal.refresh_from_db()
    assert deal.claims_count == 2
    assert Redemption.objects.filter(deal=deal).count() == 2


@pytest.mark.django_db
def test_v2_verified_redeemer_reviews(client: Client):
    m_user = User.objects.create_user(email="m@rev.com", password="Password123!", role=User.Role.MERCHANT)
    merchant = MerchantProfile.objects.create(user=m_user, business_name="Rev Cafe", city="Mumbai", is_verified=True)
    cat = Category.objects.create(name="Coffee", slug="coffee-rev")
    now = timezone.now()
    deal = Deal.objects.create(
        merchant=merchant,
        category=cat,
        title="Espresso Pass",
        original_price=Decimal("300.00"),
        deal_price=Decimal("150.00"),
        start_at=now - timedelta(hours=1),
        end_at=now + timedelta(days=5),
        status=Deal.Status.ACTIVE,
    )
    cust = User.objects.create_user(email="c@rev.com", password="Password123!", role=User.Role.CUSTOMER)
    client.force_login(cust)

    # Without redemption -> blocked
    client.post(reverse("deals:review_create", args=[deal.pk]), {"rating": "5", "comment": "Great"})
    assert not Review.objects.filter(deal=deal, customer=cust).exists()

    # With REDEEMED redemption -> allowed
    Redemption.objects.create(
        deal=deal,
        customer=cust,
        voucher_code="MDMS-REV123",
        status=Redemption.Status.REDEEMED,
        redeemed_at=now,
    )
    client.post(reverse("deals:review_create", args=[deal.pk]), {"rating": "5", "comment": "Loved it!"})
    assert Review.objects.filter(deal=deal, customer=cust, rating=5).exists()


@pytest.mark.django_db
def test_v2_csv_bulk_import_row_feedback(client: Client):
    m_user = User.objects.create_user(email="m@csv.com", password="Password123!", role=User.Role.MERCHANT)
    MerchantProfile.objects.create(user=m_user, business_name="CSV Store", city="Delhi", is_verified=True)
    Category.objects.create(name="Apparel", slug="apparel-csv")
    now = timezone.now()
    s = now.strftime("%Y-%m-%dT%H:%M:%S")
    e = (now + timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%S")

    csv_content = (
        "title,category_slug,original_price,deal_price,start_at,end_at,description\n"
        f"Valid Tee,apparel-csv,1000.00,600.00,{s},{e},Cotton tee\n"
        f"Invalid Tee,apparel-csv,500.00,700.00,{s},{e},Bad price\n"
    ).encode("utf-8")

    client.force_login(m_user)
    resp = client.post(
        reverse("merchants:deal_bulk_import"),
        {"csv_file": SimpleUploadedFile("deals.csv", csv_content, content_type="text/csv")},
    )
    assert resp.status_code == 200
    assert Deal.objects.filter(title="Valid Tee").exists()
    assert not Deal.objects.filter(title="Invalid Tee").exists()
    assert b"deal_price must be &gt;= 0 and &lt; original_price" in resp.content or b"deal_price" in resp.content


@pytest.mark.django_db
def test_v2_celery_tasks_expire_and_digest(settings):
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    m_user = User.objects.create_user(email="m@cel.com", password="Password123!", role=User.Role.MERCHANT)
    merchant = MerchantProfile.objects.create(user=m_user, business_name="Celery Shop", city="Pune", is_verified=True)
    cat = Category.objects.create(name="Services", slug="services-cel")
    cust = User.objects.create_user(email="c@cel.com", password="Password123!", role=User.Role.CUSTOMER)
    now = timezone.now()

    ended = Deal.objects.create(
        merchant=merchant,
        category=cat,
        title="Ended Deal",
        original_price=Decimal("500.00"),
        deal_price=Decimal("250.00"),
        start_at=now - timedelta(days=5),
        end_at=now - timedelta(hours=1),
        status=Deal.Status.ACTIVE,
    )
    redemption = Redemption.objects.create(deal=ended, customer=cust, voucher_code="MDMS-EXP1")

    active = Deal.objects.create(
        merchant=merchant,
        category=cat,
        title="Hot Active Deal",
        original_price=Decimal("1000.00"),
        deal_price=Decimal("400.00"),
        start_at=now - timedelta(hours=1),
        end_at=now + timedelta(days=5),
        status=Deal.Status.ACTIVE,
    )

    exp_res = expire_ended_deals()
    assert exp_res["deals_expired"] == 1
    assert exp_res["redemptions_expired"] == 1
    ended.refresh_from_db()
    redemption.refresh_from_db()
    assert ended.status == Deal.Status.EXPIRED
    assert redemption.status == Redemption.Status.EXPIRED

    sent = send_weekly_digest_emails()
    assert sent == 1
    assert len(mail.outbox) == 1
    assert active.title in mail.outbox[0].body
