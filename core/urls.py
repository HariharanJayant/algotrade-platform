from django.contrib import admin
from django.urls import path, include
from django.views.generic import RedirectView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", RedirectView.as_view(pattern_name="dashboard:index", permanent=False)),
    path("accounts/", include("accounts.urls")),
    path("market-data/", include("market_data.urls")),
    path("strategies/", include("strategies.urls")),
    path("backtesting/", include("backtesting.urls")),
    path("trading/", include("trading.urls")),
    path("marketplace/", include("marketplace.urls")),
    path("dashboard/", include("dashboard.urls")),
]
