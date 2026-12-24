import json
from decimal import Decimal

from django import forms

from apps.core.validators import validate_plain_text

from .models import Customer, Voucher

MAX_LINES = 100
MAX_QTY_PER_LINE = 10000


class CustomerForm(forms.ModelForm):
    class Meta:
        model = Customer
        fields = ("photo", "name", "phone", "email")
        help_texts = {
            "phone": "Used to find the customer's invoices quickly.",
            "photo": "Optional. JPG, PNG or WebP, up to 2 MB.",
        }
        widgets = {
            "photo": forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/webp", "data-image-input": "", "data-preview": "customer-photo"}),
        }

    def clean_name(self):
        return self.cleaned_data["name"].strip()

    def clean_phone(self):
        phone = (self.cleaned_data.get("phone") or "").strip()
        if phone:
            qs = Customer.objects.filter(phone=phone)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise forms.ValidationError("A customer with this phone number already exists.")
        return phone


class VoucherForm(forms.ModelForm):
    class Meta:
        model = Voucher
        fields = ("name", "percent", "is_active")
        labels = {"name": "Voucher name", "percent": "Discount (%)", "is_active": "Active now"}
        help_texts = {"is_active": "Only active vouchers can be given to customers."}
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "For example: Eid Special", "autocomplete": "off"}),
            "percent": forms.NumberInput(attrs={"min": "1", "max": "100", "step": "1", "placeholder": "1 to 100"}),
        }

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if Voucher.objects.filter(name__iexact=name, is_deleted=False).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("A voucher with this name already exists.")
        return name


class InvoiceForm(forms.Form):
    # Filled in by the customer search bar (invoice-builder.js). Empty means a walk-in customer.
    customer = forms.ModelChoiceField(
        queryset=Customer.objects.all(), required=False, widget=forms.HiddenInput,
        error_messages={"invalid_choice": "That customer no longer exists. Please search again."},
    )
    discount = forms.DecimalField(
        min_value=Decimal("0"), max_digits=12, decimal_places=2, required=False, initial=Decimal("0"),
        widget=forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
    )
    # Filled in by the manager's Voucher button. services.create_invoice checks the role and one-time use.
    voucher = forms.ModelChoiceField(
        queryset=Voucher.objects.filter(is_active=True, is_deleted=False), required=False, widget=forms.HiddenInput,
        error_messages={"invalid_choice": "That voucher is no longer available. Please choose another one."},
    )
    notes = forms.CharField(
        max_length=500, required=False, validators=[validate_plain_text],
        widget=forms.Textarea(attrs={"rows": 2, "placeholder": "Optional"}),
    )
    items_json = forms.CharField(widget=forms.HiddenInput, required=False)

    def clean_discount(self):
        return self.cleaned_data.get("discount") or Decimal("0")

    def clean_items_json(self):
        """Read the cart sent by the browser. Only product_id, quantity and kind (which stock to give) are used."""
        raw = self.cleaned_data.get("items_json") or "[]"
        try:
            data = json.loads(raw)
        except (TypeError, ValueError):
            raise forms.ValidationError("The item list was not sent correctly. Please try again.")
        if not isinstance(data, list):
            raise forms.ValidationError("The item list was not sent correctly. Please try again.")
        if not data:
            raise forms.ValidationError("Add at least one product to the invoice.")
        if len(data) > MAX_LINES:
            raise forms.ValidationError(f"An invoice can have at most {MAX_LINES} different products.")

        merged = {}
        for row in data:
            if not isinstance(row, dict):
                raise forms.ValidationError("The item list was not sent correctly. Please try again.")
            try:
                product_id = int(row.get("product_id"))
                quantity = int(row.get("quantity"))
            except (TypeError, ValueError):
                raise forms.ValidationError("Every item needs a valid product and quantity.")
            if product_id <= 0 or quantity < 1:
                raise forms.ValidationError("Quantities must be at least 1.")
            kind = row.get("kind") or ""
            if kind not in ("", "near", "later"):
                raise forms.ValidationError("Every item needs a valid product and quantity.")
            key = (product_id, kind)
            merged[key] = merged.get(key, 0) + quantity
            if merged[key] > MAX_QTY_PER_LINE:
                raise forms.ValidationError(f"Quantity can't be more than {MAX_QTY_PER_LINE} for one product.")
        self.cleaned_items = [{"product_id": pid, "kind": kind, "quantity": qty} for (pid, kind), qty in merged.items()]
        return raw
