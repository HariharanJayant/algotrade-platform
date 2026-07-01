from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import render, redirect, get_object_or_404

from .models import Strategy
from .forms import StrategyForm


@login_required
def strategy_list(request):
    strategies = Strategy.objects.filter(
        Q(owner=request.user) | Q(is_public=True)
    ).select_related("owner").distinct()
    return render(request, "strategies/list.html", {"strategies": strategies})


@login_required
def strategy_detail(request, pk):
    strategy = get_object_or_404(Strategy, pk=pk)
    if strategy.owner != request.user and not strategy.is_public:
        messages.error(request, "That strategy is private.")
        return redirect("strategies:list")
    return render(request, "strategies/detail.html", {"strategy": strategy})


@login_required
def strategy_create(request):
    if request.method == "POST":
        form = StrategyForm(request.POST)
        if form.is_valid():
            strategy = form.save(commit=False)
            strategy.owner = request.user
            strategy.save()
            messages.success(request, f"Strategy '{strategy.name}' created.")
            return redirect("strategies:detail", pk=strategy.pk)
    else:
        form = StrategyForm()
    return render(request, "strategies/form.html", {"form": form, "is_new": True})


@login_required
def strategy_edit(request, pk):
    strategy = get_object_or_404(Strategy, pk=pk, owner=request.user)
    if request.method == "POST":
        form = StrategyForm(request.POST, instance=strategy)
        if form.is_valid():
            form.save()
            messages.success(request, "Strategy updated.")
            return redirect("strategies:detail", pk=strategy.pk)
    else:
        form = StrategyForm(instance=strategy)
    return render(request, "strategies/form.html", {"form": form, "is_new": False, "strategy": strategy})


@login_required
def strategy_delete(request, pk):
    strategy = get_object_or_404(Strategy, pk=pk, owner=request.user)
    if request.method == "POST":
        strategy.delete()
        messages.info(request, "Strategy deleted.")
        return redirect("strategies:list")
    return render(request, "strategies/confirm_delete.html", {"strategy": strategy})


@login_required
def strategy_clone(request, pk):
    strategy = get_object_or_404(Strategy, pk=pk)
    if strategy.owner != request.user and not strategy.is_public:
        messages.error(request, "That strategy is private.")
        return redirect("strategies:list")
    clone = strategy.clone_for(request.user)
    messages.success(request, f"Cloned as '{clone.name}'.")
    return redirect("strategies:detail", pk=clone.pk)
