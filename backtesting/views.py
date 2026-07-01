from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404

from market_data.services import MarketDataService, MarketDataError
from strategies.models import Strategy
from .forms import BacktestForm
from .engine import Backtester, BacktestConfig
from .models import BacktestResult


@login_required
def run_backtest(request):
    if request.method == "POST":
        form = BacktestForm(request.POST, user=request.user)
        if form.is_valid():
            data = form.cleaned_data
            strategy: Strategy = data["strategy"]

            try:
                price_df = MarketDataService().get_history(
                    data["symbol"], strategy.market_type,
                    interval=data["interval"], lookback_days=data["lookback_days"],
                )
            except MarketDataError as exc:
                messages.error(request, str(exc))
                return render(request, "backtesting/run.html", {"form": form})

            if price_df.empty or len(price_df) < 30:
                messages.error(request, "Not enough price history returned to run a meaningful backtest.")
                return render(request, "backtesting/run.html", {"form": form})

            config = BacktestConfig(
                initial_capital=float(data["initial_capital"]),
                commission_pct=data["commission_pct"],
                slippage_pct=data["slippage_pct"],
                position_size_pct=data["position_size_pct"],
                stop_loss_pct=data.get("stop_loss_pct"),
                take_profit_pct=data.get("take_profit_pct"),
            )
            result_data = Backtester(config).run(strategy, price_df)

            result = BacktestResult.objects.create(
                user=request.user,
                strategy=strategy,
                symbol=data["symbol"].upper(),
                interval=data["interval"],
                lookback_days=data["lookback_days"],
                initial_capital=data["initial_capital"],
                commission_pct=data["commission_pct"],
                slippage_pct=data["slippage_pct"],
                position_size_pct=data["position_size_pct"],
                stop_loss_pct=data.get("stop_loss_pct"),
                take_profit_pct=data.get("take_profit_pct"),
                metrics=result_data.metrics,
                equity_curve=result_data.equity_curve,
                trades=result_data.trades,
            )
            return redirect("backtesting:result", pk=result.pk)
    else:
        form = BacktestForm(user=request.user)

    return render(request, "backtesting/run.html", {"form": form})


@login_required
def backtest_result(request, pk):
    result = get_object_or_404(BacktestResult, pk=pk, user=request.user)
    return render(request, "backtesting/result.html", {"result": result})


@login_required
def backtest_history(request):
    results = BacktestResult.objects.filter(user=request.user).select_related("strategy")
    return render(request, "backtesting/history.html", {"results": results})
