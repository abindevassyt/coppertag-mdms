from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect

from apps.accounts.models import User


class RoleRequiredMixin(LoginRequiredMixin):
    """Base mixin enforcing that the authenticated user has one of the allowed roles."""

    allowed_roles: tuple[str, ...] = ()

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if self.allowed_roles and request.user.role not in self.allowed_roles:
            raise PermissionDenied("You do not have permission to access this page.")
        return super().dispatch(request, *args, **kwargs)


class CustomerRequiredMixin(RoleRequiredMixin):
    """Restricts access to authenticated CUSTOMER users."""

    allowed_roles = (User.Role.CUSTOMER,)


class MerchantRequiredMixin(RoleRequiredMixin):
    """Restricts access to authenticated MERCHANT users (verified or pending)."""

    allowed_roles = (User.Role.MERCHANT,)


class VerifiedMerchantRequiredMixin(MerchantRequiredMixin):
    """Restricts access to authenticated MERCHANT users with a verified MerchantProfile."""

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if request.user.role != User.Role.MERCHANT:
            raise PermissionDenied("Merchant account required.")
        profile = getattr(request.user, "merchant_profile", None)
        if profile is None or not profile.is_verified:
            messages.warning(
                request,
                "Your merchant storefront is pending verification by an administrator.",
            )
            return redirect("merchants:dashboard")
        return super().dispatch(request, *args, **kwargs)


class AdminRequiredMixin(RoleRequiredMixin):
    """Restricts access to authenticated ADMIN users (or superusers)."""

    allowed_roles = (User.Role.ADMIN,)

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if request.user.role != User.Role.ADMIN and not request.user.is_superuser:
            raise PermissionDenied("Administrator privileges required.")
        return super(RoleRequiredMixin, self).dispatch(request, *args, **kwargs)
