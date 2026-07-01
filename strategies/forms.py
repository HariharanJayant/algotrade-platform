from django import forms

from .models import Strategy
from .engine import StrategyEngine


class StrategyForm(forms.ModelForm):
    fast_window = forms.IntegerField(required=False, min_value=2, max_value=200, label="Fast SMA window")
    slow_window = forms.IntegerField(required=False, min_value=3, max_value=400, label="Slow SMA window")
    oversold = forms.IntegerField(required=False, min_value=1, max_value=49, label="RSI oversold threshold")
    overbought = forms.IntegerField(required=False, min_value=51, max_value=99, label="RSI overbought threshold")
    buy_rule = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}),
                                help_text="e.g. rsi_14 < 30 AND close > sma_50")
    sell_rule = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}),
                                 help_text="e.g. rsi_14 > 70 OR close < sma_50")

    class Meta:
        model = Strategy
        fields = ["name", "description", "market_type", "strategy_type", "default_symbol", "is_public"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            params = self.instance.parameters or {}
            self.fields["fast_window"].initial = params.get("fast_window")
            self.fields["slow_window"].initial = params.get("slow_window")
            self.fields["oversold"].initial = params.get("oversold")
            self.fields["overbought"].initial = params.get("overbought")
            self.fields["buy_rule"].initial = params.get("buy_rule")
            self.fields["sell_rule"].initial = params.get("sell_rule")

    def clean(self):
        cleaned = super().clean()
        strategy_type = cleaned.get("strategy_type")
        parameters = {}

        if strategy_type == Strategy.TYPE_SMA_CROSSOVER:
            parameters = {
                "fast_window": cleaned.get("fast_window") or 20,
                "slow_window": cleaned.get("slow_window") or 50,
            }
        elif strategy_type == Strategy.TYPE_RSI_MEAN_REVERSION:
            parameters = {
                "oversold": cleaned.get("oversold") or 30,
                "overbought": cleaned.get("overbought") or 70,
            }
        elif strategy_type == Strategy.TYPE_CUSTOM_RULES:
            parameters = {
                "buy_rule": cleaned.get("buy_rule", "").strip(),
                "sell_rule": cleaned.get("sell_rule", "").strip(),
            }

        errors = StrategyEngine().validate_parameters(strategy_type, parameters)
        for err in errors:
            self.add_error(None, err)

        cleaned["_parameters"] = parameters
        return cleaned

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.parameters = self.cleaned_data.get("_parameters", {})
        if commit:
            instance.save()
        return instance
