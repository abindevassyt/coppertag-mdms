import pytest
from django.test import Client
from django.urls import reverse

from apps.accounts.models import User
from apps.merchants.models import MerchantProfile


@pytest.mark.django_db
def test_customer_registration_creates_customer_and_logs_in(client: Client):
    resp = client.post(
        reverse("accounts:register_customer"),
        {
            "full_name": "Priya Nair",
            "email": "priya@example.com",
            "password1": "StrongPass123!",
            "password2": "StrongPass123!",
        },
    )
    assert resp.status_code == 302
    assert resp.url == "/deals/"
    user = User.objects.get(email="priya@example.com")
    assert user.role == User.Role.CUSTOMER
    assert user.full_name == "Priya Nair"


@pytest.mark.django_db
def test_merchant_registration_creates_unverified_profile(client: Client):
    resp = client.post(
        reverse("accounts:register_merchant"),
        {
            "full_name": "Rohan Mehta",
            "email": "rohan@cafe.com",
            "business_name": "Roast & Crumb",
            "city": "Bengaluru",
            "phone": "9876543210",
            "description": "Artisan bakery",
            "password1": "StrongPass123!",
            "password2": "StrongPass123!",
        },
    )
    assert resp.status_code == 302
    assert resp.url == "/merchant/"
    user = User.objects.get(email="rohan@cafe.com")
    assert user.role == User.Role.MERCHANT
    profile = MerchantProfile.objects.get(user=user)
    assert profile.business_name == "Roast & Crumb"
    assert profile.is_verified is False


@pytest.mark.django_db
def test_login_and_logout_prg(client: Client):
    User.objects.create_user(email="cust@test.com", password="Password123!", role=User.Role.CUSTOMER)
    login_resp = client.post(
        reverse("accounts:login"),
        {"username": "cust@test.com", "password": "Password123!"},
    )
    assert login_resp.status_code == 302
    logout_resp = client.post(reverse("accounts:logout"))
    assert logout_resp.status_code == 302
    assert logout_resp.url == reverse("accounts:login")


@pytest.mark.django_db
def test_password_reset_page_renders_and_submits(client: Client):
    User.objects.create_user(email="reset@test.com", password="Password123!", role=User.Role.CUSTOMER)
    get_resp = client.get(reverse("accounts:password_reset"))
    assert get_resp.status_code == 200
    post_resp = client.post(reverse("accounts:password_reset"), {"email": "reset@test.com"})
    assert post_resp.status_code == 302
    assert post_resp.url == reverse("accounts:password_reset_done")
