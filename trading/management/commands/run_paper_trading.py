"""
Management command to evaluate every active strategy across all users and
execute resulting BUY/SELL signals against the paper broker.

Intended to be run on a schedule, e.g. via cron:
    */15 9-16 * * 1-5  cd /path/to/project && venv/bin/python manage.py run_paper_trading

This intentionally only drives the PAPER broker automatically. Live
trading orders always require the user to have explicitly connected and
enabled a live broker connection; this command does not place live
orders on its own.
"""

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from trading.engine import TradingEngine

User = get_user_model()


class Command(BaseCommand):
    help = "Evaluate all users' active strategies and execute paper trades for any BUY/SELL signals."

    def add_arguments(self, parser):
        parser.add_argument("--user", type=str, default=None, help="Only run for this username")

    def handle(self, *args, **options):
        engine = TradingEngine()
        username = options.get("user")
        users = User.objects.filter(username=username) if username else User.objects.filter(is_active=True)

        total_orders = 0
        for user in users:
            orders = engine.run_for_user(user)
            total_orders += len(orders)
            for order in orders:
                self.stdout.write(
                    f"  {user.username}: {order.side.upper()} {order.quantity:.4f} {order.symbol} -> {order.status}"
                )

        self.stdout.write(self.style.SUCCESS(f"Done. Placed {total_orders} order(s) across {users.count()} user(s)."))
