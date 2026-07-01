from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404

from strategies.models import Strategy
from .models import StrategyListing, Subscription, Review
from .forms import StrategyListingForm, ReviewForm


def browse(request):
    listings = StrategyListing.objects.filter(is_active=True).select_related("strategy", "strategy__owner")
    market_filter = request.GET.get("market")
    if market_filter:
        listings = listings.filter(strategy__market_type=market_filter)
    return render(request, "marketplace/browse.html", {"listings": listings, "market_filter": market_filter})


def listing_detail(request, pk):
    listing = get_object_or_404(StrategyListing, pk=pk, is_active=True)
    reviews = listing.reviews.select_related("user")
    is_subscribed = (
        request.user.is_authenticated
        and Subscription.objects.filter(user=request.user, listing=listing, active=True).exists()
    )
    review_form = ReviewForm()
    return render(request, "marketplace/listing_detail.html", {
        "listing": listing, "reviews": reviews, "is_subscribed": is_subscribed, "review_form": review_form,
    })


@login_required
def create_listing(request, strategy_pk):
    strategy = get_object_or_404(Strategy, pk=strategy_pk, owner=request.user)
    if hasattr(strategy, "listing"):
        messages.info(request, "This strategy is already listed.")
        return redirect("marketplace:listing_detail", pk=strategy.listing.pk)

    if not request.user.is_verified_trader:
        messages.error(request, "Only verified traders can publish strategies to the marketplace. Contact support to get verified.")
        return redirect("strategies:detail", pk=strategy.pk)

    if request.method == "POST":
        form = StrategyListingForm(request.POST)
        if form.is_valid():
            listing = form.save(commit=False)
            listing.strategy = strategy
            listing.save()
            strategy.is_public = True
            strategy.save(update_fields=["is_public"])
            messages.success(request, "Strategy published to the marketplace.")
            return redirect("marketplace:listing_detail", pk=listing.pk)
    else:
        form = StrategyListingForm()
    return render(request, "marketplace/listing_form.html", {"form": form, "strategy": strategy})


@login_required
def subscribe(request, pk):
    listing = get_object_or_404(StrategyListing, pk=pk, is_active=True)
    if request.method == "POST":
        if not listing.is_free:
            messages.info(
                request,
                "Paid strategy checkout isn't wired up to a real payment processor in this build -- "
                "integrate Stripe/Paddle before launching paid listings."
            )
            return redirect("marketplace:listing_detail", pk=pk)
        Subscription.objects.update_or_create(user=request.user, listing=listing, defaults={"active": True})
        messages.success(request, f"Subscribed to '{listing.headline}'.")
    return redirect("marketplace:listing_detail", pk=pk)


@login_required
def unsubscribe(request, pk):
    listing = get_object_or_404(StrategyListing, pk=pk)
    Subscription.objects.filter(user=request.user, listing=listing).update(active=False)
    messages.info(request, "Unsubscribed.")
    return redirect("marketplace:listing_detail", pk=pk)


@login_required
def leave_review(request, pk):
    listing = get_object_or_404(StrategyListing, pk=pk)
    if request.method == "POST":
        form = ReviewForm(request.POST)
        if form.is_valid():
            Review.objects.update_or_create(
                listing=listing, user=request.user,
                defaults={"rating": form.cleaned_data["rating"], "comment": form.cleaned_data["comment"]},
            )
            messages.success(request, "Review saved.")
    return redirect("marketplace:listing_detail", pk=pk)


@login_required
def my_subscriptions(request):
    subs = Subscription.objects.filter(user=request.user, active=True).select_related("listing", "listing__strategy")
    return render(request, "marketplace/my_subscriptions.html", {"subscriptions": subs})
