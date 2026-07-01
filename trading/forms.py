from django import forms

from .models import BrokerConnection, Order


class ManualOrderForm(forms.Form):
    symbol = forms.CharField(max_length=20)
    side = forms.ChoiceField(choices=Order.SIDE_CHOICES)
    quantity = forms.FloatField(min_value=0.0001)


class BrokerConnectionForm(forms.ModelForm):
    api_key = forms.CharField(required=False, widget=forms.PasswordInput(render_value=False))
    api_secret = forms.CharField(required=False, widget=forms.PasswordInput(render_value=False))

    class Meta:
        model = BrokerConnection
        fields = ["broker_name", "exchange_id", "is_live"]

    def save(self, user, commit=True):
        connection = super().save(commit=False)
        connection.user = user
        api_key = self.cleaned_data.get("api_key")
        api_secret = self.cleaned_data.get("api_secret")
        if api_key:
            connection.set_api_key(api_key)
        if api_secret:
            connection.set_api_secret(api_secret)
        if commit:
            connection.save()
        return connection
