from django.urls import path
from . import views

app_name = "market_data"

urlpatterns = [
    path("search/", views.symbol_search, name="symbol_search"),
    path("chart/<str:ticker>/", views.price_chart_data, name="price_chart_data"),
    path("watchlist/", views.watchlist, name="watchlist"),
    path("watchlist/add/", views.watchlist_add, name="watchlist_add"),
    path("watchlist/remove/<int:item_id>/", views.watchlist_remove, name="watchlist_remove"),
]
