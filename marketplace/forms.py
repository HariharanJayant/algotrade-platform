from django import forms

from .models import StrategyListing, Review


class StrategyListingForm(forms.ModelForm):
    class Meta:
        model = StrategyListing
        fields = ["headline", "summary", "price", "is_free", "is_active"]
        widgets = {"summary": forms.Textarea(attrs={"rows": 4})}

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("is_free"):
            cleaned["price"] = 0
        elif not cleaned.get("price"):
            self.add_error("price", "Set a price, or mark this listing as free.")
        return cleaned


class ReviewForm(forms.ModelForm):
    class Meta:
        model = Review
        fields = ["rating", "comment"]
        widgets = {
            "rating": forms.NumberInput(attrs={"min": 1, "max": 5}),
            "comment": forms.Textarea(attrs={"rows": 3}),
        }
