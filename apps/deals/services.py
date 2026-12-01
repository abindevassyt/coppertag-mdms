import secrets
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.deals.models import Deal, Redemption

COMPARE_SESSION_KEY = "mdms_compare_deal_ids"
MAX_COMPARE_ITEMS = 4


class DealClaimError(Exception):
    """Raised when a deal cannot be claimed."""


def generate_voucher_code() -> str:
    return f"MDMS-{secrets.token_hex(4).upper()}"


def claim_deal_atomic(deal_id: int, customer) -> Redemption:
    """
    Atomically claim a deal using select_for_update() row locking to prevent
    overselling under concurrent requests.
    """
    now = timezone.now()
    with transaction.atomic():
        deal = Deal.objects.select_for_update().select_related("merchant").get(pk=deal_id)

        if deal.status != Deal.Status.ACTIVE:
            raise DealClaimError("This deal is not currently active.")
        if not deal.merchant.is_verified:
            raise DealClaimError("This merchant is not verified.")
        if not (deal.start_at <= now <= deal.end_at):
            raise DealClaimError("This deal is outside its valid redemption window.")
        if deal.max_redemptions is not None and deal.claims_count >= deal.max_redemptions:
            raise DealClaimError("Sorry, this deal has reached its maximum claim limit.")

        existing_user_claims = Redemption.objects.filter(
            deal=deal,
            customer=customer,
        ).exclude(status=Redemption.Status.CANCELLED).count()
        if existing_user_claims >= deal.per_user_limit:
            raise DealClaimError(
                f"You have already reached the per-user limit ({deal.per_user_limit}) for this deal."
            )

        voucher_code = generate_voucher_code()
        while Redemption.objects.filter(voucher_code=voucher_code).exists():
            voucher_code = generate_voucher_code()

        redemption = Redemption.objects.create(
            deal=deal,
            customer=customer,
            voucher_code=voucher_code,
            status=Redemption.Status.CLAIMED,
        )
        Deal.objects.filter(pk=deal.pk).update(claims_count=F("claims_count") + 1)
        return redemption


def get_compare_ids(session) -> list[int]:
    ids = session.get(COMPARE_SESSION_KEY, [])
    return [int(x) for x in ids if str(x).isdigit()][:MAX_COMPARE_ITEMS]


def add_to_compare(session, deal_id: int) -> tuple[bool, str]:
    ids = get_compare_ids(session)
    if deal_id in ids:
        return False, "Deal is already in your comparison tray."
    if len(ids) >= MAX_COMPARE_ITEMS:
        return False, f"Comparison tray is full (maximum {MAX_COMPARE_ITEMS} deals)."
    ids.append(deal_id)
    session[COMPARE_SESSION_KEY] = ids
    session.modified = True
    return True, "Deal added to comparison tray."


def remove_from_compare(session, deal_id: int) -> bool:
    ids = get_compare_ids(session)
    if deal_id in ids:
        ids.remove(deal_id)
        session[COMPARE_SESSION_KEY] = ids
        session.modified = True
        return True
    return False
