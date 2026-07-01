import json

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages

from .models import Symbol, WatchlistItem
from .services import MarketDataService, MarketDataError


@login_required
def symbol_search(request):
    query = request.GET.get("q", "").strip()
    market_type = request.GET.get("market", "")
    results = []
    if query:
        service = MarketDataService()
        symbols = service.search_symbols(query, market_type or None)
        results = [{"ticker": s.ticker, "market_type": s.market_type, "name": s.name} for s in symbols]
    return JsonResponse({"results": results})


@login_required
def price_chart_data(request, ticker):
    market_type = request.GET.get("market", Symbol.MARKET_STOCK)
    interval = request.GET.get("interval", "1d")
    lookback_days = int(request.GET.get("days", 180))

    service = MarketDataService()
    try:
        df = service.get_history(ticker, market_type, interval=interval, lookback_days=lookback_days)
    except MarketDataError as exc:
        return JsonResponse({"error": str(exc)}, status=400)

    payload = {
        "labels": [ts.isoformat() for ts in df.index],
        "open": df["open"].round(4).tolist(),
        "high": df["high"].round(4).tolist(),
        "low": df["low"].round(4).tolist(),
        "close": df["close"].round(4).tolist(),
        "volume": df["volume"].round(2).tolist(),
    }
    return JsonResponse(payload)


@login_required
def watchlist(request):
    items = WatchlistItem.objects.filter(user=request.user).select_related("symbol")
    return render(request, "market_data/watchlist.html", {"items": items})


@login_required
def watchlist_add(request):
    if request.method == "POST":
        ticker = request.POST.get("ticker", "").upper().strip()
        market_type = request.POST.get("market_type", Symbol.MARKET_STOCK)
        if ticker:
            symbol, _ = Symbol.objects.get_or_create(
                ticker=ticker, market_type=market_type, defaults={"name": ticker}
            )
            WatchlistItem.objects.get_or_create(user=request.user, symbol=symbol)
            messages.success(request, f"Added {ticker} to your watchlist.")
    return redirect("market_data:watchlist")


@login_required
def watchlist_remove(request, item_id):
    item = get_object_or_404(WatchlistItem, id=item_id, user=request.user)
    item.delete()
    messages.info(request, "Removed from watchlist.")
    return redirect("market_data:watchlist")
