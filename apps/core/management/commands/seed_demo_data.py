"""
python manage.py seed_demo_data [--reset]

Fills the database with demo users, suppliers, products, customers and 30 days of sales.
The shipped db.sqlite3 already contains this data; run with --reset to start fresh.

Demo logins
  rayhan  / rayhan        (site admin: Django Admin Page only, not part of the shop)
  manager / Manager@123   (manager)
  cashier / Cashier@123   (cashier)
  rafi    / Cashier@123   (cashier)
  nadia   / Cashier@123   (signed up, verified her email, waiting for approval)
  tamim   / Cashier@123   (signed up, has not verified his email yet, so he can't be approved)
"""

import random
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.core.mail.backends.base import BaseEmailBackend
from django.core.management.base import BaseCommand
from django.db import transaction
from django.test.utils import override_settings
from django.utils import timezone

from apps.accounts.models import User
from apps.billing.models import Customer, Invoice
from apps.billing.services import create_invoice
from apps.core.mail import DemoAddressError, is_demo_address
from apps.core.models import Notification, OutboxMessage
from apps.inventory.models import Category, Product, StockMovement, Supplier
from apps.reorders.models import ReorderRequest, SupplierNotification
from apps.reorders.services import mark_received

USERS = [
    # username, password, role, first, last, email, phone, superuser, approved, verified
    ("rayhan", "rayhan", User.Role.ADMIN, "Rayhan", "Admin", "rayhan@stockease.local", "", True, True, True),
    ("manager", "Manager@123", User.Role.MANAGER, "Nusrat", "Jahan", "manager@stockease.local", "+8801711100001", False, True, True),
    ("cashier", "Cashier@123", User.Role.CASHIER, "Tanvir", "Ahmed", "cashier@stockease.local", "+8801711100002", False, True, True),
    ("rafi", "Cashier@123", User.Role.CASHIER, "Rafi", "Hasan", "rafi@stockease.local", "+8801711100003", False, True, True),
    ("nadia", "Cashier@123", User.Role.CASHIER, "Nadia", "Islam", "nadia@stockease.local", "+8801711100004", False, False, True),
    ("tamim", "Cashier@123", User.Role.CASHIER, "Tamim", "Iqbal", "tamim@stockease.local", "+8801711100005", False, False, False),
]

SUPPLIERS = [
    # name, contact person, phone, email, address  (put a REAL email here to receive the reorder emails)
    ("Green Valley Foods Ltd", "Kamal Hossain", "+8801711000001", "orders@greenvalley.example", "House 12, Road 5, Tejgaon I/A, Dhaka 1208"),
    ("Dhaka Beverage Distributors", "Sadia Islam", "+8801711000002", "sales@dhakabev.example", "45 Kazi Nazrul Islam Ave, Karwan Bazar, Dhaka 1215"),
    ("Crunchy Snacks Co.", "Arif Rahman", "+8801711000003", "supply@crunchysnacks.example", "Plot 7, BSCIC Industrial Area, Narayanganj"),
    ("Fresh Farm Dairy", "Mitu Akter", "+8801711000004", "dispatch@freshfarm.example", "Baghabari Milk Road, Sirajganj"),
    ("CleanCare Supplies", "Jamal Uddin", "+8801711000005", "", "22 Mirpur Road, Dhanmondi, Dhaka 1205"),  # no email: call them
]

CATEGORIES = {
    "Groceries": "Rice, lentils, flour and cooking oil.",
    "Beverages": "Water, soft drinks, juice, tea and coffee.",
    "Snacks": "Chips, biscuits, nuts and noodles.",
    "Dairy": "Milk, butter, cheese and yogurt.",
    "Personal Care": "Soap, shampoo and toothpaste.",
    "Household": "Cleaning and laundry products.",
}

PRODUCTS = [
    # name, sku, category, supplier index, price, cost, qty, reorder level, reorder qty
    ("Miniket Rice 5kg", "GRC-RICE-5KG", "Groceries", 0, "420.00", "380.00", 60, 10, 40),
    ("Chinigura Rice 1kg", "GRC-CHINI-1KG", "Groceries", 0, "150.00", "125.00", 45, 10, 40),
    ("Red Lentils 1kg", "GRC-MASUR-1KG", "Groceries", 0, "135.00", "110.00", 50, 10, 40),
    ("Whole Wheat Atta 2kg", "GRC-ATTA-2KG", "Groceries", 0, "130.00", "108.00", 40, 8, 30),
    ("Soybean Oil 5L", "GRC-OIL-5L", "Groceries", 0, "920.00", "860.00", 25, 6, 20),
    ("Mineral Water 500ml", "BEV-WATER-500", "Beverages", 1, "20.00", "14.00", 120, 24, 96),
    ("Cola 1L", "BEV-COLA-1L", "Beverages", 1, "80.00", "65.00", 48, 12, 48),
    ("Mango Juice 1L", "BEV-MANGO-1L", "Beverages", 1, "140.00", "115.00", 30, 8, 24),
    ("Black Tea 400g", "BEV-TEA-400", "Beverages", 1, "210.00", "175.00", 35, 8, 24),
    ("Instant Coffee 100g", "BEV-COFFEE-100", "Beverages", 1, "380.00", "320.00", 14, 5, 15),
    ("Potato Chips 50g", "SNK-CHIPS-50", "Snacks", 2, "30.00", "22.00", 90, 20, 80),
    ("Chocolate Biscuits 120g", "SNK-BISC-120", "Snacks", 2, "50.00", "38.00", 70, 15, 60),
    ("Salted Peanuts 200g", "SNK-PEANUT-200", "Snacks", 2, "90.00", "70.00", 26, 8, 30),
    ("Instant Noodles 8-pack", "SNK-NOODLE-8", "Snacks", 2, "180.00", "150.00", 32, 8, 30),
    ("Fresh Milk 1L", "DRY-MILK-1L", "Dairy", 3, "95.00", "82.00", 40, 12, 48),
    ("Butter 200g", "DRY-BUTTER-200", "Dairy", 3, "260.00", "225.00", 16, 5, 20),
    ("Cheddar Cheese 200g", "DRY-CHEESE-200", "Dairy", 3, "450.00", "390.00", 12, 5, 15),
    ("Sweet Yogurt 500g", "DRY-YOGURT-500", "Dairy", 3, "110.00", "90.00", 22, 6, 24),
    ("Bath Soap 100g", "PC-SOAP-100", "Personal Care", 4, "55.00", "42.00", 60, 15, 60),
    ("Herbal Shampoo 340ml", "PC-SHAMPOO-340", "Personal Care", 4, "380.00", "320.00", 15, 5, 15),
    ("Toothpaste 150g", "PC-PASTE-150", "Personal Care", 4, "140.00", "115.00", 30, 8, 30),
    ("Dishwashing Liquid 500ml", "HH-DISH-500", "Household", 4, "120.00", "98.00", 24, 6, 24),
    ("Laundry Detergent 1kg", "HH-DETERG-1KG", "Household", 4, "190.00", "160.00", 20, 6, 20),
    ("Floor Cleaner 1L", "HH-FLOOR-1L", "Household", 4, "160.00", "130.00", 8, 5, 20),
]

CUSTOMERS = [
    ("Rahim Uddin", "01712345601", "rahim@example.com"),
    ("Fatema Begum", "01812345602", ""),
    ("Sakib Hasan", "01912345603", "sakib@example.com"),
    ("Ayesha Siddiqua", "01612345604", ""),
    ("Mahmudul Karim", "01512345605", "mahmud@example.com"),
    ("Tasnim Rahman", "01312345606", ""),
    ("Imran Chowdhury", "01712345607", ""),
    ("Nabila Sultana", "01812345608", "nabila@example.com"),
]


class SeedEmailBackend(BaseEmailBackend):
    """Used only while seeding: never sends anything. Demo addresses fail like they would for real."""

    def send_messages(self, email_messages):
        for message in email_messages:
            demo = [a for a in message.recipients() if is_demo_address(a)]
            if demo:
                raise DemoAddressError(f"{', '.join(demo)} is a demo address, so no email was sent. Use a real email address.")
        return len(email_messages)


class Command(BaseCommand):
    help = "Load demo users, products, customers and 30 days of invoices."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete existing shop data first.")

    def handle(self, *args, **options):
        if options["reset"]:
            self._reset()
        elif Product.objects.exists() or Invoice.objects.exists():
            self.stdout.write(self.style.WARNING("The database already has data. Use --reset to replace it."))
            return

        # While seeding, nothing is ever emailed (even with Gmail set up in .env). The demo suppliers
        # have made-up .example addresses, so their purchase orders show as "Not sent"; give a
        # supplier a real email address to see a real purchase order arrive.
        started = timezone.now()
        with override_settings(
            EMAIL_BACKEND="apps.core.management.commands.seed_demo_data.SeedEmailBackend", MESSAGING_ASYNC=False,
            SHOP_EMAIL="orders@stockease.local",  # demo text never contains the real Gmail address from .env
        ):
            users = self._users()
            products = self._catalogue(users["manager"])
            customers = [Customer.objects.create(name=n, phone=p, email=e) for n, p, e in CUSTOMERS]
            count = self._sales(products, customers, [users["cashier"], users["rafi"], users["manager"]])
            self._close_one_reorder(users["manager"])
        OutboxMessage.objects.filter(created_at__gte=started).delete()
        self._bell(users)

        self.stdout.write(self.style.SUCCESS(
            f"Demo data ready: {len(products)} products, {len(customers)} customers, {count} invoices, "
            f"{ReorderRequest.objects.count()} automatic reorder requests."
        ))
        self.stdout.write("Logins:  rayhan / rayhan (Admin Page)   manager / Manager@123   cashier / Cashier@123   rafi / Cashier@123")

    # ------------------------------------------------------------------
    def _reset(self):
        with transaction.atomic():
            SupplierNotification.objects.all().delete()
            OutboxMessage.objects.all().delete()
            Notification.objects.all().delete()
            ReorderRequest.objects.all().delete()
            Invoice.objects.all().delete()
            Customer.objects.all().delete()
            StockMovement.objects.all().delete()
            Product.objects.all().delete()
            Supplier.objects.all().delete()
            Category.objects.all().delete()
            User.objects.filter(username__in=[u[0] for u in USERS]).delete()
            User.objects.filter(is_approved=False).delete()
        self.stdout.write("Old data removed.")

    def _users(self):
        users = {}
        for username, password, role, first, last, email, phone, superuser, approved, verified in USERS:
            user = User(username=username, role=role, first_name=first, last_name=last, email=email, phone=phone)
            user.is_staff = user.is_superuser = superuser  # only rayhan can open the Django admin
            user.is_approved = user.is_active = approved   # nadia and tamim wait for a manager's approval
            user.email_verified = verified
            if not verified:
                user.verification_sent_at = timezone.now() - timedelta(hours=3)
            # set_password stores a salted PBKDF2 hash (the short demo password "rayhan" was
            # requested on purpose; the sign-up form would not accept such a weak password).
            user.set_password(password)
            user.save()
            users[username] = user
        return users

    def _catalogue(self, manager):
        categories = {name: Category.objects.create(name=name, description=desc) for name, desc in CATEGORIES.items()}
        suppliers = [
            Supplier.objects.create(name=n, contact_person=c, phone=p, email=e, address=a)
            for n, c, p, e, a in SUPPLIERS
        ]
        products = []
        for name, sku, cat, sup, price, cost, qty, level, reorder_qty in PRODUCTS:
            product = Product.objects.create(
                name=name, sku=sku, category=categories[cat], supplier=suppliers[sup],
                price=Decimal(price), cost_price=Decimal(cost), quantity=qty,
                reorder_level=level, reorder_quantity=reorder_qty,
                description=f"{name} from {suppliers[sup].name}.",
            )
            StockMovement.objects.create(
                product=product, change=qty, quantity_after=qty, reason=StockMovement.Reason.INITIAL, user=manager
            )
            products.append(product)
        return products

    def _sales(self, products, customers, cashiers):
        rng = random.Random(16)
        tz = timezone.get_current_timezone()
        now = timezone.localtime()
        today = now.date()

        moments = []
        for days_ago in range(29, -1, -1):
            day = today - timedelta(days=days_ago)
            for _ in range(rng.randint(1, 3)):
                moment = datetime.combine(day, time(rng.randint(9, 21), rng.randint(0, 59)), tzinfo=tz)
                if moment < now:
                    moments.append(moment)
        # A few sales earlier today so the dashboards aren't empty.
        for minutes in (150, 95, 40, 10):
            moments.append(now - timedelta(minutes=minutes))
        moments.sort()

        popular = products[:3] + products[5:7] + products[10:12] + products[14:15] + products[18:19]
        count = 0
        for moment in moments:
            lines = {}
            for _ in range(rng.randint(1, 4)):
                product = rng.choice(popular if rng.random() < 0.6 else products)
                product.refresh_from_db(fields=["quantity"])
                qty = rng.randint(1, 3)
                if product.quantity - lines.get(product.pk, 0) >= qty:
                    lines[product.pk] = lines.get(product.pk, 0) + qty
            if not lines:
                continue
            customer = rng.choice(customers) if rng.random() < 0.7 else None
            subtotal = sum(Product.objects.get(pk=pid).price * q for pid, q in lines.items())
            discount = Decimal(rng.choice([0, 0, 0, 10, 20])) if subtotal > 200 else Decimal(0)
            invoice = create_invoice(
                cashier=rng.choice(cashiers if moment.date() < today else cashiers[:1]),
                items=[{"product_id": pid, "quantity": q} for pid, q in lines.items()],
                customer=customer, discount=discount,
            )
            Invoice.objects.filter(pk=invoice.pk).update(created_at=moment)
            ReorderRequest.objects.filter(created_at__gt=moment).update(created_at=moment)
            SupplierNotification.objects.filter(sent_at__gt=moment).update(sent_at=moment)
            count += 1
        return count

    def _close_one_reorder(self, manager):
        """Show a finished reorder in the history: the oldest one was delivered."""
        oldest = ReorderRequest.objects.open().order_by("created_at").first()
        if oldest:
            mark_received(oldest, user=manager)

    def _bell(self, users):
        """Replace the notifications made while seeding with a short, realistic set for each portal."""
        from django.urls import reverse

        Notification.objects.all().delete()
        now = timezone.now()
        manager, cashiers = users["manager"], [users["cashier"], users["rafi"]]
        low = Product.objects.low_stock().order_by("quantity")
        out = Product.objects.filter(quantity=0).first()
        not_sent = SupplierNotification.objects.filter(delivered=False).count()

        def add(user, minutes, title, body, url, topic, kind, read=False):
            n = Notification.objects.create(user=user, title=title, body=body, url=url, topic=topic, kind=kind)
            when = now - timedelta(minutes=minutes)
            Notification.objects.filter(pk=n.pk).update(created_at=when, read_at=when if read else None)

        add(manager, 2 * 24 * 60, "Welcome to StockEase, Nusrat!", "This bell shows sign-ups, low stock and supplier emails as they happen.",
            reverse("core:manager_dashboard"), "account", "success", read=True)
        if not_sent:
            add(manager, 90, f"{not_sent} purchase order{'s' if not_sent != 1 else ''} not emailed",
                "The demo suppliers use made-up .example addresses. Give a supplier a real email to receive the PDF.",
                reverse("reorders:notification_log"), "reorder", "danger")
        if low:
            add(manager, 35, f"{low.count()} products are running low",
                "Reorder requests were created automatically. Open Low stock to see them.",
                reverse("inventory:low_stock"), "stock", "warning")
        add(manager, 6, "New cashier waiting for approval",
            "Nadia Islam (@nadia) verified her email. Approve or reject the request.",
            reverse("accounts:staff_list") + "#pending", "signup", "warning")
        for cashier in cashiers:
            add(cashier, 3 * 24 * 60, f"Welcome to StockEase, {cashier.first_name}!",
                "Your account was approved by Nusrat Jahan. You can start selling now.",
                reverse("core:cashier_dashboard"), "account", "success", read=True)
            if out:
                add(cashier, 50, f"{out.name} is out of stock",
                    "It can't be sold until new stock arrives. A reorder request is sent to the supplier automatically.",
                    reverse("inventory:product_detail", args=[out.pk]), "stock", "danger")
            elif low:
                item = low.first()
                add(cashier, 50, f"Only {item.quantity} {item.name} left",
                    "Tell customers it may run out soon. The manager has been notified.",
                    reverse("inventory:product_detail", args=[item.pk]), "stock", "warning")
            add(cashier, 12, "Tip: press N to start a new sale", "On a laptop, N opens a new invoice and / jumps to search.",
                reverse("billing:invoice_create"), "sale", "info")
