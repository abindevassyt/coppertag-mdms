from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.views import (
    LoginView,
    LogoutView,
    PasswordResetCompleteView,
    PasswordResetConfirmView,
    PasswordResetDoneView,
    PasswordResetView,
)
from django.urls import reverse_lazy
from django.views.generic import CreateView

from apps.accounts.forms import (
    CustomerRegistrationForm,
    EmailAuthenticationForm,
    MerchantRegistrationForm,
)
from apps.accounts.models import User


class CustomLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = EmailAuthenticationForm
    redirect_authenticated_user = True

    def form_valid(self, form):
        messages.success(self.request, "Welcome back to MDMS!")
        return super().form_valid(form)

    def get_success_url(self):
        next_url = self.get_redirect_url()
        if next_url:
            return next_url
        user = self.request.user
        if user.role == User.Role.MERCHANT:
            return reverse_lazy("merchants:dashboard")
        if user.role == User.Role.ADMIN or user.is_superuser:
            return reverse_lazy("moderation:dashboard")
        return reverse_lazy("deals:catalog")


class CustomLogoutView(LogoutView):
    next_page = reverse_lazy("accounts:login")

    def dispatch(self, request, *args, **kwargs):
        if request.method == "POST":
            messages.info(request, "You have been signed out.")
        return super().dispatch(request, *args, **kwargs)


class CustomerRegisterView(CreateView):
    template_name = "accounts/register_customer.html"
    form_class = CustomerRegistrationForm
    success_url = reverse_lazy("deals:catalog")

    def form_valid(self, form):
        response = super().form_valid(form)
        login(self.request, self.object)
        messages.success(self.request, "Customer account created! Start exploring deals.")
        return response


class MerchantRegisterView(CreateView):
    template_name = "accounts/register_merchant.html"
    form_class = MerchantRegistrationForm
    success_url = reverse_lazy("merchants:dashboard")

    def form_valid(self, form):
        response = super().form_valid(form)
        login(self.request, self.object)
        messages.success(
            self.request,
            "Merchant account created! Your profile is awaiting administrator verification.",
        )
        return response


class CustomPasswordResetView(PasswordResetView):
    template_name = "accounts/password_reset.html"
    email_template_name = "accounts/password_reset_email.txt"
    subject_template_name = "accounts/password_reset_subject.txt"
    success_url = reverse_lazy("accounts:password_reset_done")


class CustomPasswordResetDoneView(PasswordResetDoneView):
    template_name = "accounts/password_reset_done.html"


class CustomPasswordResetConfirmView(PasswordResetConfirmView):
    template_name = "accounts/password_reset_confirm.html"
    success_url = reverse_lazy("accounts:password_reset_complete")


class CustomPasswordResetCompleteView(PasswordResetCompleteView):
    template_name = "accounts/password_reset_complete.html"
