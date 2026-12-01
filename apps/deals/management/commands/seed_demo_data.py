from datetime import timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.deals.models import Category, Deal
from apps.merchants.models import MerchantProfile

User = get_user_model()


class Command(BaseCommand):
    help = "Populate sample categories, verified merchants, and active deals for MDMS."

    def handle(self, *args, **options):
        now = timezone.now()

        # 1. Admin & Demo Customer
        admin_user, _ = User.objects.get_or_create(
            email="admin@mdms.local",
            defaults={
                "full_name": "Platform Admin",
                "role": User.Role.ADMIN,
                "is_staff": True,
                "is_superuser": True,
            },
        )
        if not admin_user.has_usable_password():
            admin_user.set_password("AdminPass123!")
            admin_user.save()

        customer_user, created = User.objects.get_or_create(
            email="customer@mdms.local",
            defaults={
                "full_name": "Aarav Sharma",
                "role": User.Role.CUSTOMER,
            },
        )
        if created:
            customer_user.set_password("CustomerPass123!")
            customer_user.save()

        # 2. Categories
        categories_data = [
            ("Dining", "dining", None, 1),
            ("Electronics", "electronics", None, 2),
            ("Apparel", "apparel", None, 3),
            ("Local Services", "local-services", None, 4),
        ]
        cats = {}
        for name, slug, parent, order in categories_data:
            cat, _ = Category.objects.get_or_create(
                slug=slug,
                defaults={"name": name, "parent": parent, "display_order": order},
            )
            cats[slug] = cat

        subcats_data = [
            ("Fine Dining", "fine-dining", cats["dining"], 1),
            ("Coffee & Bakeries", "coffee-bakeries", cats["dining"], 2),
            ("Audio & Gadgets", "audio-gadgets", cats["electronics"], 1),
        ]
        for name, slug, parent, order in subcats_data:
            cat, _ = Category.objects.get_or_create(
                slug=slug,
                defaults={"name": name, "parent": parent, "display_order": order},
            )
            cats[slug] = cat

        # 3. Merchants
        merchants_data = [
            ("bistro@mdms.local", "The Copper Kettle Bistro", "Bengaluru", True, "Artisanal wood-fired dining in Indiranagar."),
            ("techhub@mdms.local", "SoundWave Electronics", "Mumbai", True, "Curated audio gear and smart accessories."),
            ("loom@mdms.local", "Urban Loom Apparel", "Delhi", True, "Handcrafted cotton and linen essentials."),
            ("spa@mdms.local", "Serene Wellness Studio", "Bengaluru", False, "Holistic spa & local wellness services (pending)."),
        ]
        merchants = {}
        for email, bname, city, verified, desc in merchants_data:
            m_user, m_created = User.objects.get_or_create(
                email=email,
                defaults={"full_name": bname, "role": User.Role.MERCHANT},
            )
            if m_created:
                m_user.set_password("MerchantPass123!")
                m_user.save()
            profile, _ = MerchantProfile.objects.get_or_create(
                user=m_user,
                defaults={
                    "business_name": bname,
                    "city": city,
                    "is_verified": verified,
                    "description": desc,
                },
            )
            merchants[email] = profile

        # 4. Deals
        deals_data = [
            {
                "merchant": merchants["bistro@mdms.local"],
                "category": cats["fine-dining"],
                "title": "5-Course Chef Tasting Menu for Two",
                "slug": "chef-tasting-menu-for-two",
                "description": "Enjoy a curated five-course seasonal tasting menu with artisan sourdough and dessert.",
                "terms": "Valid Tue-Sun for dinner. Prior reservation recommended.",
                "original_price": Decimal("4000.00"),
                "deal_price": Decimal("2400.00"),
                "promo_code": "CHEF40",
                "max_redemptions": 50,
                "is_featured": True,
                "status": Deal.Status.ACTIVE,
                "days": 21,
            },
            {
                "merchant": merchants["bistro@mdms.local"],
                "category": cats["coffee-bakeries"],
                "title": "Artisan Coffee & Croissant Combo",
                "slug": "artisan-coffee-croissant-combo",
                "description": "Two specialty pour-over coffees paired with freshly baked butter croissants.",
                "terms": "Valid daily 8 AM to 12 PM.",
                "original_price": Decimal("750.00"),
                "deal_price": Decimal("450.00"),
                "promo_code": "BREW40",
                "max_redemptions": 120,
                "is_featured": False,
                "status": Deal.Status.ACTIVE,
                "days": 14,
            },
            {
                "merchant": merchants["techhub@mdms.local"],
                "category": cats["audio-gadgets"],
                "title": "Wireless ANC Studio Headphones",
                "slug": "wireless-anc-studio-headphones",
                "description": "40-hour battery life, active noise cancellation, and USB-C fast charging.",
                "terms": "In-store pickup or local delivery. 1-year warranty included.",
                "original_price": Decimal("8999.00"),
                "deal_price": Decimal("5399.00"),
                "promo_code": "SOUND40",
                "max_redemptions": 30,
                "is_featured": True,
                "status": Deal.Status.ACTIVE,
                "days": 30,
            },
            {
                "merchant": merchants["techhub@mdms.local"],
                "category": cats["electronics"],
                "title": "65W GaN Triple-Port Fast Charger",
                "slug": "65w-gan-triple-port-charger",
                "description": "Compact GaN charger for laptops, tablets, and phones with braided USB-C cable.",
                "terms": "Limit 2 per customer.",
                "original_price": Decimal("2999.00"),
                "deal_price": Decimal("1799.00"),
                "promo_code": "GAN40",
                "max_redemptions": 80,
                "is_featured": False,
                "status": Deal.Status.ACTIVE,
                "days": 20,
            },
            {
                "merchant": merchants["loom@mdms.local"],
                "category": cats["apparel"],
                "title": "Handloom Linen Summer Shirt",
                "slug": "handloom-linen-summer-shirt",
                "description": "Breathable 100% pure linen button-down tailored for all-day comfort.",
                "terms": "Valid on all sizes S-XXL while stock lasts.",
                "original_price": Decimal("2499.00"),
                "deal_price": Decimal("1499.00"),
                "promo_code": "LINEN40",
                "max_redemptions": 60,
                "is_featured": True,
                "status": Deal.Status.ACTIVE,
                "days": 25,
            },
            {
                "merchant": merchants["loom@mdms.local"],
                "category": cats["apparel"],
                "title": "Organic Cotton Chino Bundle (Pack of 2)",
                "slug": "organic-cotton-chino-bundle",
                "description": "Two pairs of tailored organic cotton chinos in navy and sand.",
                "terms": "Exchange available within 7 days at store.",
                "original_price": Decimal("3998.00"),
                "deal_price": Decimal("2199.00"),
                "promo_code": "CHINO45",
                "max_redemptions": 40,
                "is_featured": False,
                "status": Deal.Status.ACTIVE,
                "days": 18,
            },
        ]

        for item in deals_data:
            days = item.pop("days")
            Deal.objects.get_or_create(
                slug=item["slug"],
                defaults={
                    **item,
                    "start_at": now - timedelta(days=1),
                    "end_at": now + timedelta(days=days),
                },
            )

        self.stdout.write(self.style.SUCCESS("Successfully seeded MDMS demo data."))
