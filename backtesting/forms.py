from django import forms

from strategies.models import Strategy


class BacktestForm(forms.Form):
    strategy = forms.ModelChoiceField(queryset=Strategy.objects.none())
    symbol = forms.CharField(max_length=20)
    interval = forms.ChoiceField(choices=[("1d", "Daily"), ("1h", "Hourly")], initial="1d")
    lookback_days = forms.IntegerField(min_value=30, max_value=3650, initial=365)
    initial_capital = forms.DecimalField(min_value=100, max_value=10_000_000, initial=100000, decimal_places=2)
    commission_pct = forms.FloatField(min_value=0, max_value=0.05, initial=0.001,
                                       help_text="e.g. 0.001 = 0.10% per trade")
    slippage_pct = forms.FloatField(min_value=0, max_value=0.05, initial=0.0005)
    position_size_pct = forms.FloatField(min_value=0.01, max_value=1.0, initial=0.95,
                                          help_text="Fraction of cash deployed per trade")
    stop_loss_pct = forms.FloatField(required=False, min_value=0.001, max_value=0.9,
                                      help_text="Optional, e.g. 0.05 = exit at -5%")
    take_profit_pct = forms.FloatField(required=False, min_value=0.001, max_value=5.0,
                                        help_text="Optional, e.g. 0.10 = exit at +10%")

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user is not None:
            from django.db.models import Q
            self.fields["strategy"].queryset = Strategy.objects.filter(
                Q(owner=user) | Q(is_public=True)
            ).distinct()
