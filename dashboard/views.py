from django.shortcuts import render

from strategies.models import Strategy
from backtesting.models import BacktestResult
from trading.broker_adapters import PaperBrokerAdapter
from trading.models import Order
from marketplace.models import Subscription


def index(request):
    if not request.user.is_authenticated:
        return render(request, "dashboard/landing.html")

    adapter = PaperBrokerAdapter(user=request.user)
    account = adapter.get_account()
    positions = adapter.get_positions()

    strategies = Strategy.objects.filter(owner=request.user)
    recent_backtests = BacktestResult.objects.filter(user=request.user).select_related("strategy")[:5]
    recent_orders = Order.objects.filter(user=request.user)[:10]
    active_subscriptions = Subscription.objects.filter(user=request.user, active=True).count()

    total_position_value = sum(p.market_value for p in positions)
    total_unrealized_pnl = sum(p.unrealized_pnl for p in positions)

    context = {
        "account": account,
        "positions": positions,
        "total_position_value": total_position_value,
        "total_unrealized_pnl": total_unrealized_pnl,
        "strategy_count": strategies.count(),
        "active_strategy_count": strategies.filter(is_active=True).count(),
        "recent_backtests": recent_backtests,
        "recent_orders": recent_orders,
        "active_subscriptions": active_subscriptions,
    }
    return render(request, "dashboard/index.html", context)
