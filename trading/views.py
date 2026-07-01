from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404

from .broker_adapters import PaperBrokerAdapter, BrokerError
from .forms import ManualOrderForm, BrokerConnectionForm
from .models import BrokerConnection, Order, Portfolio


@login_required
def portfolio_view(request):
    adapter = PaperBrokerAdapter(user=request.user)
    account = adapter.get_account()
    positions = adapter.get_positions()
    recent_orders = Order.objects.filter(user=request.user).select_related("strategy")[:25]

    context = {
        "account": account,
        "positions": positions,
        "recent_orders": recent_orders,
    }
    return render(request, "trading/portfolio.html", context)


@login_required
def place_order(request):
    if request.method == "POST":
        form = ManualOrderForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data
            adapter = PaperBrokerAdapter(user=request.user)
            portfolio, _ = Portfolio.objects.get_or_create(
                user=request.user, is_live=False,
                defaults={"cash_balance": 100000},
            )
            try:
                result = adapter.place_order(data["symbol"].upper(), data["side"], data["quantity"])
            except BrokerError as exc:
                messages.error(request, str(exc))
                return redirect("trading:portfolio")

            order = Order.objects.create(
                user=request.user, portfolio=portfolio, symbol=data["symbol"].upper(),
                side=data["side"], quantity=data["quantity"],
                status=Order.STATUS_FILLED if result.status == "filled" else Order.STATUS_REJECTED,
                broker_order_id=result.broker_order_id,
                filled_price=result.filled_price, filled_quantity=result.filled_quantity,
                message=result.message,
            )
            if order.status == Order.STATUS_FILLED:
                messages.success(request, f"Order filled: {order.side} {order.quantity} {order.symbol} @ {order.filled_price:.2f}")
            else:
                messages.error(request, f"Order rejected: {order.message}")
            return redirect("trading:portfolio")
    else:
        form = ManualOrderForm()
    return render(request, "trading/order_form.html", {"form": form})


@login_required
def order_history(request):
    orders = Order.objects.filter(user=request.user).select_related("strategy")
    return render(request, "trading/order_history.html", {"orders": orders})


@login_required
def broker_connections(request):
    connections = BrokerConnection.objects.filter(user=request.user)
    return render(request, "trading/broker_connections.html", {"connections": connections})


@login_required
def connect_broker(request):
    if request.method == "POST":
        form = BrokerConnectionForm(request.POST)
        if form.is_valid():
            connection = form.save(user=request.user)
            messages.success(
                request,
                f"Connected {connection.get_broker_name_display()}. "
                f"{'LIVE TRADING is enabled for this connection.' if connection.is_live else 'This connection trades in paper/sandbox mode.'}"
            )
            return redirect("trading:broker_connections")
    else:
        form = BrokerConnectionForm()
    return render(request, "trading/connect_broker.html", {"form": form})


@login_required
def disconnect_broker(request, pk):
    connection = get_object_or_404(BrokerConnection, pk=pk, user=request.user)
    if request.method == "POST":
        connection.delete()
        messages.info(request, "Broker connection removed.")
    return redirect("trading:broker_connections")
