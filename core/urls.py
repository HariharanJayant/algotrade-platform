from django.contrib import admin
from django.urls import path, include

from dashboard.views import index as home_view

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", home_view, name="home"),
    path("accounts/", include("accounts.urls")),
    path("market-data/", include("market_data.urls")),
    path("strategies/", include("strategies.urls")),
    path("backtesting/", include("backtesting.urls")),
    path("trading/", include("trading.urls")),
    path("marketplace/", include("marketplace.urls")),
    path("dashboard/", include("dashboard.urls")),
]
