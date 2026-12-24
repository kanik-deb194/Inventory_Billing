from django import forms
from django.utils import timezone

from .models import Category, Product, StockBatch, StockMovement, Supplier


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ("name", "description")
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        qs = Category.objects.filter(name__iexact=name)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError("A category with this name already exists.")
        return name


class SupplierForm(forms.ModelForm):
    class Meta:
        model = Supplier
        fields = ("name", "contact_person", "phone", "email", "address")
        widgets = {"address": forms.Textarea(attrs={"rows": 3})}
        help_texts = {"email": "Reorder requests are sent to this address."}

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        qs = Supplier.objects.filter(name__iexact=name)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError("A supplier with this name already exists.")
        return name

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("email") and not cleaned.get("phone"):
            raise forms.ValidationError("Add an email or a phone number so the supplier can be notified.")
        return cleaned


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = (
            "name", "sku", "category", "supplier", "price", "cost_price",
            "quantity", "reorder_level", "reorder_quantity", "image", "description",
        )
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "image": forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/webp", "data-image-input": ""}),
            "price": forms.NumberInput(attrs={"step": "0.01", "min": "0.01"}),
            "cost_price": forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].empty_label = "No category"
        self.fields["supplier"].empty_label = "No supplier"
        if self.instance.pk:
            # Stock is changed through "Adjust stock" so every change is recorded.
            self.fields.pop("quantity")
        else:
            self.fields["quantity"].label = "Opening stock"

    def clean_sku(self):
        sku = self.cleaned_data["sku"].strip().upper().replace(" ", "-")
        qs = Product.objects.filter(sku__iexact=sku)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError("Another product already uses this SKU.")
        return sku

    def clean(self):
        cleaned = super().clean()
        price, cost = cleaned.get("price"), cleaned.get("cost_price")
        if price is not None and cost is not None and cost > price:
            self.add_error("price", "The selling price can't be lower than the cost price.")
        return cleaned


class BatchExpiryForm(forms.ModelForm):
    class Meta:
        model = StockBatch
        fields = ("expires_on",)

    def clean_expires_on(self):
        date = self.cleaned_data["expires_on"]
        if date and date < timezone.localdate():
            raise forms.ValidationError("The expiry date can't be in the past.")
        return date


class StockAdjustForm(forms.Form):
    REASONS = [
        (StockMovement.Reason.RESTOCK, "Restock / delivery (+)"),
        (StockMovement.Reason.ADJUSTMENT, "Correction (+ or −)"),
        (StockMovement.Reason.DAMAGED, "Damaged or lost (−)"),
    ]

    change = forms.IntegerField(
        label="Change in quantity", min_value=-100000, max_value=100000,
        help_text="For example 20 to add twenty units, or -3 to remove three.",
    )
    reason = forms.ChoiceField(choices=REASONS)
    note = forms.CharField(max_length=200, required=False)

    def __init__(self, *args, product=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.product = product

    def clean(self):
        cleaned = super().clean()
        change, reason = cleaned.get("change"), cleaned.get("reason")
        if change is None or reason is None:
            return cleaned
        if change == 0:
            self.add_error("change", "Enter a number other than 0.")
        elif reason == StockMovement.Reason.RESTOCK and change < 0:
            self.add_error("change", "A restock must add stock (use a positive number).")
        elif reason == StockMovement.Reason.DAMAGED and change > 0:
            self.add_error("change", "Damaged or lost items remove stock (use a negative number).")
        elif self.product and self.product.quantity + change < 0:
            self.add_error("change", f"Stock can't go below zero. Only {self.product.quantity} in stock.")
        return cleaned
