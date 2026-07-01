from django.urls import path
from . import views

app_name = "backtesting"

urlpatterns = [
    path("run/", views.run_backtest, name="run"),
    path("history/", views.backtest_history, name="history"),
    path("result/<int:pk>/", views.backtest_result, name="result"),
]
