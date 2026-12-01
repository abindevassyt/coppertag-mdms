from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import CreateView, ListView, TemplateView, UpdateView

from apps.accounts.mixins import AdminRequiredMixin
from apps.deals.models import Category, Deal
from apps.merchants.models import MerchantProfile
from apps.moderation.forms import CategoryForm
from apps.moderation.models import ActivityLog


def log_admin_action(actor, action: str, target_type: str, target_id, details: str = ""):
    ActivityLog.objects.create(
        actor=actor,
        action=action,
        target_type=target_type,
        target_id=str(target_id),
        details=details,
    )


class ModerationDashboardView(AdminRequiredMixin, TemplateView):
    """Merchant Verification Queue & moderation overview."""

    template_name = "moderation/dashboard.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["pending_merchants"] = MerchantProfile.objects.filter(is_verified=False).select_related("user")
        ctx["verified_merchants"] = MerchantProfile.objects.filter(is_verified=True).select_related("user")[:20]
        ctx["pending_deals_count"] = Deal.objects.filter(status=Deal.Status.PENDING).count()
        ctx["active_tab"] = "merchants"
        return ctx


class MerchantApproveView(AdminRequiredMixin, View):
    def post(self, request, pk):
        profile = get_object_or_404(MerchantProfile, pk=pk)
        profile.is_verified = True
        profile.rejection_reason = ""
        profile.save(update_fields=["is_verified", "rejection_reason", "updated_at"])
        log_admin_action(request.user, "MERCHANT_APPROVED", "MerchantProfile", profile.pk, profile.business_name)
        messages.success(request, f"Merchant '{profile.business_name}' approved.")
        return redirect("moderation:dashboard")


class MerchantRejectView(AdminRequiredMixin, View):
    def post(self, request, pk):
        profile = get_object_or_404(MerchantProfile, pk=pk)
        reason = request.POST.get("reason", "").strip()
        if not reason:
            messages.error(request, "Please provide a rejection reason.")
            return redirect("moderation:dashboard")
        profile.is_verified = False
        profile.rejection_reason = reason
        profile.save(update_fields=["is_verified", "rejection_reason", "updated_at"])
        log_admin_action(request.user, "MERCHANT_REJECTED", "MerchantProfile", profile.pk, f"{profile.business_name}: {reason}")
        messages.warning(request, f"Merchant '{profile.business_name}' rejected.")
        return redirect("moderation:dashboard")


class DealQueueView(AdminRequiredMixin, ListView):
    """Deal Approval & Suspension Queue."""

    model = Deal
    template_name = "moderation/deal_queue.html"
    context_object_name = "deals"
    paginate_by = 20

    def get_queryset(self):
        status_filter = self.request.GET.get("status", "PENDING").strip().upper()
        qs = Deal.objects.select_related("merchant", "category").order_by("-created_at")
        if status_filter and status_filter != "ALL":
            qs = qs.filter(status=status_filter)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["status_filter"] = self.request.GET.get("status", "PENDING").strip().upper()
        ctx["active_tab"] = "deals"
        return ctx


class DealModerationActionView(AdminRequiredMixin, View):
    def post(self, request, pk):
        deal = get_object_or_404(Deal, pk=pk)
        action = request.POST.get("action", "").strip().lower()
        reason = request.POST.get("reason", "").strip()

        if action == "approve":
            deal.status = Deal.Status.ACTIVE
            deal.rejection_reason = ""
            deal.save(update_fields=["status", "rejection_reason", "updated_at"])
            log_admin_action(request.user, "DEAL_APPROVED", "Deal", deal.pk, deal.title)
            messages.success(request, f"Deal '{deal.title}' approved and set ACTIVE.")
        elif action == "reject":
            if not reason:
                messages.error(request, "Rejection reason is required.")
                return redirect("moderation:deal_queue")
            deal.status = Deal.Status.REJECTED
            deal.rejection_reason = reason
            deal.save(update_fields=["status", "rejection_reason", "updated_at"])
            log_admin_action(request.user, "DEAL_REJECTED", "Deal", deal.pk, f"{deal.title}: {reason}")
            messages.warning(request, f"Deal '{deal.title}' rejected.")
        elif action == "suspend":
            if not reason:
                messages.error(request, "Suspension reason is required.")
                return redirect("moderation:deal_queue")
            deal.status = Deal.Status.SUSPENDED
            deal.rejection_reason = reason
            deal.save(update_fields=["status", "rejection_reason", "updated_at"])
            log_admin_action(request.user, "DEAL_SUSPENDED", "Deal", deal.pk, f"{deal.title}: {reason}")
            messages.warning(request, f"Deal '{deal.title}' suspended.")
        elif action == "toggle_featured":
            deal.is_featured = not deal.is_featured
            deal.save(update_fields=["is_featured", "updated_at"])
            log_admin_action(
                request.user,
                "DEAL_FEATURED_TOGGLED",
                "Deal",
                deal.pk,
                f"{deal.title}: featured={deal.is_featured}",
            )
            messages.info(request, f"Deal '{deal.title}' featured status updated.")
        else:
            messages.error(request, "Unknown moderation action.")

        return redirect(request.POST.get("next") or "moderation:deal_queue")


class CategoryListView(AdminRequiredMixin, ListView):
    model = Category
    template_name = "moderation/categories.html"
    context_object_name = "categories"

    def get_queryset(self):
        return Category.objects.select_related("parent").order_by("display_order", "name")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["active_tab"] = "categories"
        return ctx


class CategoryCreateView(AdminRequiredMixin, CreateView):
    model = Category
    form_class = CategoryForm
    template_name = "moderation/category_form.html"
    success_url = reverse_lazy("moderation:categories")

    def form_valid(self, form):
        resp = super().form_valid(form)
        log_admin_action(self.request.user, "CATEGORY_CREATED", "Category", self.object.pk, self.object.name)
        messages.success(self.request, f"Category '{self.object.name}' created.")
        return resp

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["active_tab"] = "categories"
        ctx["form_title"] = "Create Category"
        return ctx


class CategoryUpdateView(AdminRequiredMixin, UpdateView):
    model = Category
    form_class = CategoryForm
    template_name = "moderation/category_form.html"
    success_url = reverse_lazy("moderation:categories")

    def form_valid(self, form):
        resp = super().form_valid(form)
        log_admin_action(self.request.user, "CATEGORY_UPDATED", "Category", self.object.pk, self.object.name)
        messages.success(self.request, f"Category '{self.object.name}' updated.")
        return resp

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["active_tab"] = "categories"
        ctx["form_title"] = f"Edit Category: {self.object.name}"
        return ctx


class CategoryDeleteView(AdminRequiredMixin, View):
    def post(self, request, pk):
        cat = get_object_or_404(Category, pk=pk)
        if cat.deals.exists():
            messages.error(request, f"Cannot delete '{cat.name}' because deals are assigned to it.")
            return redirect("moderation:categories")
        name = cat.name
        cat_id = cat.pk
        cat.delete()
        log_admin_action(request.user, "CATEGORY_DELETED", "Category", cat_id, name)
        messages.info(request, f"Category '{name}' deleted.")
        return redirect("moderation:categories")


class ActivityLogListView(AdminRequiredMixin, ListView):
    model = ActivityLog
    template_name = "moderation/activity_logs.html"
    context_object_name = "logs"
    paginate_by = 25

    def get_queryset(self):
        qs = ActivityLog.objects.select_related("actor").order_by("-created_at")
        q = self.request.GET.get("q", "").strip()
        if q:
            qs = qs.filter(
                Q(action__icontains=q)
                | Q(target_type__icontains=q)
                | Q(details__icontains=q)
                | Q(actor__email__icontains=q)
            )
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["q"] = self.request.GET.get("q", "").strip()
        ctx["active_tab"] = "logs"
        return ctx
