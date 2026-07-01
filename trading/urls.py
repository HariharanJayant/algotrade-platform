from django.urls import path
from . import views

app_name = "trading"

urlpatterns = [
    path("portfolio/", views.portfolio_view, name="portfolio"),
    path("order/new/", views.place_order, name="place_order"),
    path("orders/", views.order_history, name="order_history"),
    path("brokers/", views.broker_connections, name="broker_connections"),
    path("brokers/connect/", views.connect_broker, name="connect_broker"),
    path("brokers/<int:pk>/disconnect/", views.disconnect_broker, name="disconnect_broker"),
]
