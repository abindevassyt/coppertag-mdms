from io import BytesIO
from PIL import Image
from django import forms
from django.core.files.base import ContentFile

from apps.deals.models import Deal
from apps.merchants.models import MerchantProfile


class MerchantProfileForm(forms.ModelForm):
    class Meta:
        model = MerchantProfile
        fields = ("business_name", "city", "address", "phone", "description", "logo", "logo_url")
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
        }

    def clean_logo(self):
        logo = self.cleaned_data.get("logo")
        if logo and hasattr(logo, "content_type"):
            if not logo.content_type.startswith("image/"):
                raise forms.ValidationError("Uploaded file must be a valid image.")
        return logo

    def save(self, commit=True):
        instance = super().save(commit=False)
        logo_file = self.cleaned_data.get("logo")
        if logo_file and hasattr(logo_file, "file"):
            img = Image.open(logo_file)
            img = img.convert("RGBA" if img.mode in ("RGBA", "P") else "RGB")
            img.thumbnail((300, 300), Image.Resampling.LANCZOS)
            buffer = BytesIO()
            img.save(buffer, format="WEBP", quality=85)
            filename = f"{instance.slug or 'logo'}.webp"
            instance.logo.save(filename, ContentFile(buffer.getvalue()), save=False)
        if commit:
            instance.save()
        return instance


class MerchantDealForm(forms.ModelForm):
    class Meta:
        model = Deal
        fields = (
            "category",
            "title",
            "description",
            "terms",
            "original_price",
            "deal_price",
            "promo_code",
            "max_redemptions",
            "per_user_limit",
            "start_at",
            "end_at",
        )
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "terms": forms.Textarea(attrs={"rows": 2}),
            "start_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            "end_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for dt_field in ("start_at", "end_at"):
            self.fields[dt_field].input_formats = ["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"]

    def clean(self):
        cleaned_data = super().clean()
        original_price = cleaned_data.get("original_price")
        deal_price = cleaned_data.get("deal_price")
        start_at = cleaned_data.get("start_at")
        end_at = cleaned_data.get("end_at")

        if original_price is not None and deal_price is not None:
            if original_price <= 0:
                self.add_error("original_price", "Original price must be greater than zero.")
            elif deal_price < 0:
                self.add_error("deal_price", "Deal price cannot be negative.")
            elif deal_price >= original_price:
                self.add_error("deal_price", "Deal price must be strictly less than original price.")

        if start_at and end_at and end_at <= start_at:
            self.add_error("end_at", "End date/time must be after start date/time.")

        return cleaned_data


class VoucherVerifyForm(forms.Form):
    voucher_code = forms.CharField(
        max_length=32,
        label="Customer Voucher Code",
        widget=forms.TextInput(attrs={"placeholder": "e.g. MDMS-A1B2C3D4", "autofocus": True}),
    )

    def clean_voucher_code(self):
        return self.cleaned_data["voucher_code"].strip().upper()


class DealBulkCSVImportForm(forms.Form):
    csv_file = forms.FileField(
        label="Deals CSV File",
        help_text="Columns: title,category_slug,original_price,deal_price,start_at,end_at,description,terms,promo_code,max_redemptions,per_user_limit",
    )
