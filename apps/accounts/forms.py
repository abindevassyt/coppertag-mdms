from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.db import transaction

from apps.merchants.models import MerchantProfile

User = get_user_model()


class EmailAuthenticationForm(AuthenticationForm):
    username = forms.EmailField(
        label="Email Address",
        widget=forms.EmailInput(attrs={"autofocus": True, "placeholder": "you@example.com"}),
    )


class CustomerRegistrationForm(UserCreationForm):
    full_name = forms.CharField(max_length=150, required=True, label="Full Name")
    email = forms.EmailField(required=True, label="Email Address")

    class Meta:
        model = User
        fields = ("full_name", "email")

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"]
        user.full_name = self.cleaned_data["full_name"]
        user.role = User.Role.CUSTOMER
        if commit:
            user.save()
        return user


class MerchantRegistrationForm(UserCreationForm):
    full_name = forms.CharField(max_length=150, required=True, label="Contact Name")
    email = forms.EmailField(required=True, label="Business Email")
    business_name = forms.CharField(max_length=150, required=True, label="Business / Storefront Name")
    city = forms.CharField(max_length=100, required=True, label="City")
    phone = forms.CharField(max_length=32, required=False, label="Business Phone")
    description = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
        label="About Your Business",
    )

    class Meta:
        model = User
        fields = ("full_name", "email")

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email

    @transaction.atomic
    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"]
        user.full_name = self.cleaned_data["full_name"]
        user.role = User.Role.MERCHANT
        if commit:
            user.save()
            MerchantProfile.objects.create(
                user=user,
                business_name=self.cleaned_data["business_name"],
                city=self.cleaned_data["city"],
                phone=self.cleaned_data.get("phone", ""),
                description=self.cleaned_data.get("description", ""),
                is_verified=False,
            )
        return user
