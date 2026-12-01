from decimal import Decimal, InvalidOperation
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.postgres.search import SearchQuery, SearchRank
from django.core.exceptions import PermissionDenied
from django.db.models import F, Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.views import View
from django.views.generic import DetailView, ListView, TemplateView

from apps.accounts.mixins import CustomerRequiredMixin
from apps.accounts.models import User
from apps.deals.models import Bookmark, Category, Deal, Redemption, Review
from apps.deals.services import (
    COMPARE_SESSION_KEY,
    DealClaimError,
    add_to_compare,
    claim_deal_atomic,
    get_compare_ids,
    remove_from_compare,
)
from apps.merchants.models import MerchantProfile


class DealCatalogView(ListView):
    """Public deal catalog with GET-based multi-facet filtering, FTS, sorting, and pagination."""

    model = Deal
    template_name = "deals/catalog.html"
    context_object_name = "deals"
    paginate_by = 12

    def get_queryset(self):
        now = timezone.now()
        qs = (
            Deal.objects.filter(
                status=Deal.Status.ACTIVE,
                merchant__is_verified=True,
                start_at__lte=now,
                end_at__gte=now,
            )
            .select_related("merchant", "category")
        )

        q = self.request.GET.get("q", "").strip()
        if q:
            search_query = SearchQuery(q)
            qs = qs.filter(
                Q(search_vector=search_query)
                | Q(title__icontains=q)
                | Q(merchant__business_name__icontains=q)
            ).annotate(rank=SearchRank(F("search_vector"), search_query))

        category_slug = self.request.GET.get("category", "").strip()
        if category_slug:
            qs = qs.filter(
                Q(category__slug=category_slug) | Q(category__parent__slug=category_slug)
            )

        city = self.request.GET.get("city", "").strip()
        if city:
            qs = qs.filter(merchant__city__iexact=city)

        min_discount = self.request.GET.get("min_discount", "").strip()
        if min_discount.isdigit():
            qs = qs.filter(discount_pct__gte=int(min_discount))

        max_price = self.request.GET.get("max_price", "").strip()
        if max_price:
            try:
                qs = qs.filter(deal_price__lte=Decimal(max_price))
            except InvalidOperation:
                pass

        sort = self.request.GET.get("sort", "newest").strip()
        if sort == "lowest_price":
            qs = qs.order_by("deal_price", "-created_at")
        elif sort == "highest_savings":
            qs = qs.order_by("-discount_pct", "-created_at")
        elif q and sort == "relevance":
            qs = qs.order_by("-rank", "-created_at")
        else:
            qs = qs.order_by("-is_featured", "-created_at")

        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["categories"] = Category.objects.filter(parent__isnull=True).prefetch_related("children")
        ctx["cities"] = (
            MerchantProfile.objects.filter(is_verified=True)
            .values_list("city", flat=True)
            .distinct()
            .order_by("city")
        )
        ctx["compare_ids"] = get_compare_ids(self.request.session)
        ctx["filters"] = {
            "q": self.request.GET.get("q", "").strip(),
            "category": self.request.GET.get("category", "").strip(),
            "city": self.request.GET.get("city", "").strip(),
            "min_discount": self.request.GET.get("min_discount", "").strip(),
            "max_price": self.request.GET.get("max_price", "").strip(),
            "sort": self.request.GET.get("sort", "newest").strip(),
        }
        return ctx


class DealDetailView(DetailView):
    model = Deal
    template_name = "deals/detail.html"
    context_object_name = "deal"

    def get_queryset(self):
        return Deal.objects.select_related("merchant", "category").prefetch_related("reviews__customer")

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        Deal.objects.filter(pk=obj.pk).update(views_count=F("views_count") + 1)
        obj.views_count += 1
        return obj

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["compare_ids"] = get_compare_ids(self.request.session)
        is_bookmarked = False
        user_redemption = None
        can_review = False
        if self.request.user.is_authenticated and self.request.user.role == User.Role.CUSTOMER:
            is_bookmarked = Bookmark.objects.filter(
                customer=self.request.user, deal=self.object
            ).exists()
            user_redemption = Redemption.objects.filter(
                customer=self.request.user, deal=self.object
            ).first()
            can_review = Redemption.objects.filter(
                customer=self.request.user,
                deal=self.object,
                status=Redemption.Status.REDEEMED,
            ).exists()
        ctx["is_bookmarked"] = is_bookmarked
        ctx["user_redemption"] = user_redemption
        ctx["can_review"] = can_review
        return ctx


class CompareTrayView(TemplateView):
    template_name = "deals/compare.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ids = get_compare_ids(self.request.session)
        deals_map = Deal.objects.filter(pk__in=ids).select_related("merchant", "category").in_bulk()
        ctx["compare_deals"] = [deals_map[i] for i in ids if i in deals_map]
        return ctx


class CompareAddView(View):
    def post(self, request, pk):
        deal = get_object_or_404(Deal, pk=pk, status=Deal.Status.ACTIVE)
        added, msg = add_to_compare(request.session, deal.pk)
        if added:
            messages.success(request, msg)
        else:
            messages.warning(request, msg)
        return redirect(request.POST.get("next") or reverse("deals:catalog"))


class CompareRemoveView(View):
    def post(self, request, pk):
        if remove_from_compare(request.session, pk):
            messages.info(request, "Deal removed from comparison tray.")
        return redirect(request.POST.get("next") or reverse("deals:compare"))


class CompareClearView(View):
    def post(self, request):
        request.session[COMPARE_SESSION_KEY] = []
        request.session.modified = True
        messages.info(request, "Comparison tray cleared.")
        return redirect("deals:compare")


class DealClaimView(CustomerRequiredMixin, View):
    def post(self, request, pk):
        try:
            redemption = claim_deal_atomic(pk, request.user)
            messages.success(
                request,
                f"Deal claimed! Your voucher code is {redemption.voucher_code}.",
            )
            return redirect("deals:voucher_detail", voucher_code=redemption.voucher_code)
        except DealClaimError as exc:
            messages.error(request, str(exc))
            deal = get_object_or_404(Deal, pk=pk)
            return redirect("deals:detail", slug=deal.slug)


class VoucherDetailView(LoginRequiredMixin, DetailView):
    model = Redemption
    template_name = "deals/voucher.html"
    context_object_name = "redemption"
    slug_field = "voucher_code"
    slug_url_kwarg = "voucher_code"

    def get_queryset(self):
        return Redemption.objects.select_related("deal", "deal__merchant", "customer")

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        user = self.request.user
        is_owner = obj.customer_id == user.id
        is_merchant = (
            user.role == User.Role.MERCHANT
            and hasattr(user, "merchant_profile")
            and obj.deal.merchant_id == user.merchant_profile.id
        )
        is_admin = user.role == User.Role.ADMIN or user.is_superuser
        if not (is_owner or is_merchant or is_admin):
            raise PermissionDenied("You cannot view this voucher.")
        return obj


class CustomerClaimsView(CustomerRequiredMixin, ListView):
    model = Redemption
    template_name = "deals/my_claims.html"
    context_object_name = "redemptions"
    paginate_by = 15

    def get_queryset(self):
        return (
            Redemption.objects.filter(customer=self.request.user)
            .select_related("deal", "deal__merchant")
            .order_by("-claimed_at")
        )


class BookmarkToggleView(CustomerRequiredMixin, View):
    def post(self, request, pk):
        deal = get_object_or_404(Deal, pk=pk)
        bookmark, created = Bookmark.objects.get_or_create(customer=request.user, deal=deal)
        if created:
            messages.success(request, f"Saved '{deal.title}' to bookmarks.")
        else:
            bookmark.delete()
            messages.info(request, f"Removed '{deal.title}' from bookmarks.")
        return redirect(request.POST.get("next") or reverse("deals:detail", kwargs={"slug": deal.slug}))


class CustomerBookmarksView(CustomerRequiredMixin, ListView):
    model = Bookmark
    template_name = "deals/bookmarks.html"
    context_object_name = "bookmarks"
    paginate_by = 12

    def get_queryset(self):
        return (
            Bookmark.objects.filter(customer=self.request.user)
            .select_related("deal", "deal__merchant", "deal__category")
            .order_by("-created_at")
        )


class DealReviewCreateView(CustomerRequiredMixin, View):
    """V2 verified-redeemer star rating and review submission (PRG)."""

    def post(self, request, pk):
        deal = get_object_or_404(Deal, pk=pk)
        has_redeemed = Redemption.objects.filter(
            deal=deal,
            customer=request.user,
            status=Redemption.Status.REDEEMED,
        ).exists()
        if not has_redeemed:
            messages.error(request, "Only verified redeemers of this deal can submit a review.")
            return redirect("deals:detail", slug=deal.slug)

        rating_raw = request.POST.get("rating", "").strip()
        comment = request.POST.get("comment", "").strip()
        if not rating_raw.isdigit() or not (1 <= int(rating_raw) <= 5):
            messages.error(request, "Rating must be an integer between 1 and 5.")
            return redirect("deals:detail", slug=deal.slug)

        Review.objects.update_or_create(
            deal=deal,
            customer=request.user,
            defaults={"rating": int(rating_raw), "comment": comment},
        )
        messages.success(request, "Thank you! Your verified review has been saved.")
        return redirect("deals:detail", slug=deal.slug)
