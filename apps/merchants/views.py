import csv
import io
from datetime import datetime
from decimal import Decimal, InvalidOperation
from django.contrib import messages
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views import View
from django.views.generic import CreateView, FormView, TemplateView, UpdateView

from apps.accounts.mixins import MerchantRequiredMixin, VerifiedMerchantRequiredMixin
from apps.deals.models import Category, Deal, Redemption
from apps.merchants.forms import (
    DealBulkCSVImportForm,
    MerchantDealForm,
    MerchantProfileForm,
    VoucherVerifyForm,
)


class MerchantDashboardView(MerchantRequiredMixin, TemplateView):
    """Merchant overview with tabular campaign summary."""

    template_name = "merchants/dashboard.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        profile = self.request.user.merchant_profile
        deals = (
            Deal.objects.filter(merchant=profile)
            .select_related("category")
            .annotate(
                redeemed_count=Count(
                    "redemptions",
                    filter=Q(redemptions__status=Redemption.Status.REDEEMED),
                )
            )
            .order_by("-created_at")
        )
        ctx["profile"] = profile
        ctx["deals"] = deals
        ctx["active_tab"] = "overview"
        return ctx


class MerchantProfileUpdateView(MerchantRequiredMixin, UpdateView):
    """Edit storefront profile and upload/resize logo."""

    template_name = "merchants/profile_form.html"
    form_class = MerchantProfileForm
    success_url = reverse_lazy("merchants:profile")

    def get_object(self, queryset=None):
        return self.request.user.merchant_profile

    def form_valid(self, form):
        messages.success(self.request, "Storefront profile updated successfully.")
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["profile"] = self.object
        ctx["active_tab"] = "profile"
        return ctx


class MerchantDealCreateView(VerifiedMerchantRequiredMixin, CreateView):
    template_name = "merchants/deal_form.html"
    form_class = MerchantDealForm
    success_url = reverse_lazy("merchants:dashboard")

    def form_valid(self, form):
        form.instance.merchant = self.request.user.merchant_profile
        form.instance.status = Deal.Status.PENDING
        messages.success(self.request, "Deal created and submitted for admin approval.")
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["profile"] = self.request.user.merchant_profile
        ctx["active_tab"] = "create"
        ctx["form_title"] = "Create New Deal"
        return ctx


class MerchantDealUpdateView(VerifiedMerchantRequiredMixin, UpdateView):
    template_name = "merchants/deal_form.html"
    form_class = MerchantDealForm
    success_url = reverse_lazy("merchants:dashboard")

    def get_queryset(self):
        return Deal.objects.filter(merchant=self.request.user.merchant_profile)

    def form_valid(self, form):
        messages.success(self.request, f"Deal '{form.instance.title}' updated.")
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["profile"] = self.request.user.merchant_profile
        ctx["active_tab"] = "overview"
        ctx["form_title"] = f"Edit Deal: {self.object.title}"
        return ctx


class MerchantDealTogglePauseView(VerifiedMerchantRequiredMixin, View):
    """Pause an ACTIVE deal or resume a PAUSED deal via POST (PRG)."""

    def post(self, request, pk):
        deal = get_object_or_404(Deal, pk=pk, merchant=request.user.merchant_profile)
        if deal.status == Deal.Status.ACTIVE:
            deal.status = Deal.Status.PAUSED
            deal.save(update_fields=["status", "updated_at"])
            messages.info(request, f"Deal '{deal.title}' has been paused.")
        elif deal.status == Deal.Status.PAUSED:
            deal.status = Deal.Status.ACTIVE
            deal.save(update_fields=["status", "updated_at"])
            messages.success(request, f"Deal '{deal.title}' is active again.")
        else:
            messages.warning(request, f"Cannot toggle pause from status '{deal.get_status_display()}'.")
        return redirect("merchants:dashboard")


class MerchantDealDuplicateView(VerifiedMerchantRequiredMixin, View):
    """Duplicate an existing deal as a new PENDING/DRAFT copy via POST (PRG)."""

    def post(self, request, pk):
        source = get_object_or_404(Deal, pk=pk, merchant=request.user.merchant_profile)
        clone = Deal(
            merchant=source.merchant,
            category=source.category,
            title=f"{source.title} (Copy)",
            description=source.description,
            terms=source.terms,
            original_price=source.original_price,
            deal_price=source.deal_price,
            promo_code=source.promo_code,
            max_redemptions=source.max_redemptions,
            per_user_limit=source.per_user_limit,
            start_at=source.start_at,
            end_at=source.end_at,
            status=Deal.Status.PENDING,
        )
        clone.save()
        messages.success(request, f"Duplicated '{source.title}' as '{clone.title}'.")
        return redirect("merchants:deal_edit", pk=clone.pk)


class MerchantVoucherVerifyView(VerifiedMerchantRequiredMixin, FormView):
    """Verify a customer's voucher code and mark it REDEEMED."""

    template_name = "merchants/verify_voucher.html"
    form_class = VoucherVerifyForm
    success_url = reverse_lazy("merchants:verify_voucher")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        profile = self.request.user.merchant_profile
        ctx["profile"] = profile
        ctx["active_tab"] = "verify"
        ctx["recent_redemptions"] = (
            Redemption.objects.filter(deal__merchant=profile, status=Redemption.Status.REDEEMED)
            .select_related("deal", "customer")
            .order_by("-redeemed_at")[:10]
        )
        return ctx

    def form_valid(self, form):
        code = form.cleaned_data["voucher_code"]
        profile = self.request.user.merchant_profile
        with transaction.atomic():
            redemption = (
                Redemption.objects.select_for_update()
                .select_related("deal", "customer")
                .filter(voucher_code=code)
                .first()
            )
            if redemption is None:
                messages.error(self.request, f"Voucher code '{code}' was not found.")
                return redirect("merchants:verify_voucher")
            if redemption.deal.merchant_id != profile.id:
                messages.error(self.request, "This voucher belongs to a different merchant.")
                return redirect("merchants:verify_voucher")
            if redemption.status == Redemption.Status.REDEEMED:
                messages.warning(
                    self.request,
                    f"Voucher '{code}' was already redeemed on {redemption.redeemed_at:%Y-%m-%d %H:%M}.",
                )
                return redirect("merchants:verify_voucher")
            if redemption.status != Redemption.Status.CLAIMED:
                messages.error(
                    self.request,
                    f"Voucher '{code}' cannot be redeemed (status: {redemption.get_status_display()}).",
                )
                return redirect("merchants:verify_voucher")

            redemption.status = Redemption.Status.REDEEMED
            redemption.redeemed_at = timezone.now()
            redemption.save(update_fields=["status", "redeemed_at"])
            messages.success(
                self.request,
                f"Voucher '{code}' for '{redemption.deal.title}' verified and marked REDEEMED!",
            )
        return redirect("merchants:verify_voucher")


class MerchantDealBulkImportView(VerifiedMerchantRequiredMixin, View):
    """V2 CSV bulk deal import with row-level validation feedback."""

    template_name = "merchants/bulk_import.html"

    def get(self, request):
        return render(
            request,
            self.template_name,
            {
                "form": DealBulkCSVImportForm(),
                "profile": request.user.merchant_profile,
                "active_tab": "import",
            },
        )

    def post(self, request):
        form = DealBulkCSVImportForm(request.POST, request.FILES)
        profile = request.user.merchant_profile
        results = []
        created_count = 0

        if form.is_valid():
            raw = form.cleaned_data["csv_file"].read().decode("utf-8-sig")
            reader = csv.DictReader(io.StringIO(raw))
            categories_by_slug = {c.slug: c for c in Category.objects.all()}

            for idx, row in enumerate(reader, start=2):
                title = (row.get("title") or "").strip()
                cat_slug = (row.get("category_slug") or "").strip()
                orig_raw = (row.get("original_price") or "").strip()
                deal_raw = (row.get("deal_price") or "").strip()
                start_raw = (row.get("start_at") or "").strip()
                end_raw = (row.get("end_at") or "").strip()

                errors = []
                if not title:
                    errors.append("Missing title.")
                category = categories_by_slug.get(cat_slug)
                if not category:
                    errors.append(f"Unknown category_slug '{cat_slug}'.")

                try:
                    orig_price = Decimal(orig_raw)
                    deal_price = Decimal(deal_raw)
                    if orig_price <= 0 or deal_price < 0 or deal_price >= orig_price:
                        errors.append("deal_price must be >= 0 and < original_price.")
                except (InvalidOperation, ValueError):
                    errors.append("Invalid decimal price.")
                    orig_price = deal_price = None

                start_at = parse_datetime(start_raw)
                end_at = parse_datetime(end_raw)
                if not start_at or not end_at:
                    errors.append("Invalid ISO datetime for start_at or end_at.")
                else:
                    if timezone.is_naive(start_at):
                        start_at = timezone.make_aware(start_at)
                    if timezone.is_naive(end_at):
                        end_at = timezone.make_aware(end_at)
                    if end_at <= start_at:
                        errors.append("end_at must be after start_at.")

                max_redemptions = None
                max_raw = (row.get("max_redemptions") or "").strip()
                if max_raw:
                    if max_raw.isdigit() and int(max_raw) > 0:
                        max_redemptions = int(max_raw)
                    else:
                        errors.append("max_redemptions must be a positive integer.")

                per_user_raw = (row.get("per_user_limit") or "1").strip()
                per_user_limit = int(per_user_raw) if per_user_raw.isdigit() and int(per_user_raw) > 0 else 1

                if errors:
                    results.append({"row": idx, "title": title or "(blank)", "ok": False, "message": " ".join(errors)})
                else:
                    Deal.objects.create(
                        merchant=profile,
                        category=category,
                        title=title,
                        description=(row.get("description") or "").strip(),
                        terms=(row.get("terms") or "").strip(),
                        original_price=orig_price,
                        deal_price=deal_price,
                        promo_code=(row.get("promo_code") or "").strip(),
                        max_redemptions=max_redemptions,
                        per_user_limit=per_user_limit,
                        start_at=start_at,
                        end_at=end_at,
                        status=Deal.Status.PENDING,
                    )
                    created_count += 1
                    results.append({"row": idx, "title": title, "ok": True, "message": "Imported (Pending Review)."})

            if created_count:
                messages.success(request, f"Imported {created_count} deal(s) from CSV.")

        return render(
            request,
            self.template_name,
            {
                "form": form,
                "profile": profile,
                "active_tab": "import",
                "results": results,
            },
        )
