from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User


class ReportPagesTests(TestCase):
    def test_reports_load_with_empty_database(self):
        self.client.force_login(User.objects.create_user("boss", password="x", role=User.Role.MANAGER))
        for name in ["reports:sales_history", "reports:stock_summary", "reports:best_sellers"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        resp = self.client.get(reverse("reports:sales_history"), {"date_from": "2026-12-10", "date_to": "2026-12-01"})
        self.assertEqual(resp.status_code, 200)
