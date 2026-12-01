from celery import shared_task
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.utils import timezone

from apps.deals.models import Deal, Redemption

User = get_user_model()


@shared_task
def expire_ended_deals() -> dict[str, int]:
    """Mark ACTIVE deals whose end_at has passed as EXPIRED, along with unclaimed vouchers."""
    now = timezone.now()
    expired_deals_qs = Deal.objects.filter(status=Deal.Status.ACTIVE, end_at__lt=now)
    expired_deal_ids = list(expired_deals_qs.values_list("id", flat=True))
    deals_updated = expired_deals_qs.update(status=Deal.Status.EXPIRED, updated_at=now)

    redemptions_updated = 0
    if expired_deal_ids:
        redemptions_updated = Redemption.objects.filter(
            deal_id__in=expired_deal_ids,
            status=Redemption.Status.CLAIMED,
        ).update(status=Redemption.Status.EXPIRED)

    return {"deals_expired": deals_updated, "redemptions_expired": redemptions_updated}


@shared_task
def send_weekly_digest_emails() -> int:
    """Send a weekly digest of top active deals to active customers."""
    now = timezone.now()
    top_deals = (
        Deal.objects.filter(
            status=Deal.Status.ACTIVE,
            merchant__is_verified=True,
            start_at__lte=now,
            end_at__gte=now,
        )
        .select_related("merchant", "category")
        .order_by("-discount_pct", "-created_at")[:5]
    )
    if not top_deals:
        return 0

    customers = User.objects.filter(role=User.Role.CUSTOMER, is_active=True)
    sent_count = 0
    for customer in customers:
        body = render_to_string(
            "notifications/weekly_digest.txt",
            {"customer": customer, "deals": top_deals},
        )
        send_mail(
            subject="MDMS Weekly Top Deals Digest",
            message=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[customer.email],
            fail_silently=True,
        )
        sent_count += 1
    return sent_count
