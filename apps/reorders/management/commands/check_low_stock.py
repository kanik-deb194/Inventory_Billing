"""
python manage.py check_low_stock

Scans every product and creates reorder requests for low stock that doesn't have one yet.
The signal already does this on every sale; this command is a safety net (e.g. after stock
was changed in bulk). It can be scheduled with cron / Task Scheduler.
"""

from django.core.management.base import BaseCommand

from apps.reorders.services import check_all_products


class Command(BaseCommand):
    help = "Create reorder requests for all low-stock products that don't have one."

    def handle(self, *args, **options):
        created = check_all_products()
        if not created:
            self.stdout.write(self.style.SUCCESS("All good: no new reorder requests needed."))
            return
        for reorder in created:
            self.stdout.write(f"  • {reorder.product.name}: {reorder.quantity} units requested")
        self.stdout.write(self.style.SUCCESS(f"Created {len(created)} reorder request(s)."))
