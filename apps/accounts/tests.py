import re
from datetime import timedelta

from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.core.models import Notification

from .models import User

SIGNUP = {
    "username": "newbie", "first_name": "New", "last_name": "Bie", "email": "new.bie@gmail.com",
    "phone": "01711111111", "password1": "Sup3r-Secret!x", "password2": "Sup3r-Secret!x", "accept_terms": "on",
}


def email_link():
    return re.search(r"https?://testserver(/\S+)", mail.outbox[-1].body).group(1)


class SignUpVerificationTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_signup_creates_unverified_cashier_and_emails_the_link(self):
        resp = self.client.post(reverse("accounts:signup"), SIGNUP)
        user = User.objects.get(username="newbie")
        self.assertRedirects(resp, reverse("accounts:verify", args=[resp.url.split("/")[-2]]), fetch_redirect_response=False)
        self.assertEqual(user.role, User.Role.CASHIER)
        self.assertFalse(user.is_active or user.is_approved or user.email_verified)
        self.assertEqual(user.phone, "+8801711111111")                    # kept (normalised), not verified
        self.assertTrue(user.password.startswith("pbkdf2_"))              # hashed
        self.assertEqual(len(mail.outbox), 1)                             # only the email, no SMS
        self.assertEqual(mail.outbox[0].to, ["new.bie@gmail.com"])
        self.assertIn("Verify my email", mail.outbox[0].alternatives[0][0])
        page = self.client.get(resp.url)
        self.assertContains(page, "Verify your email")
        self.assertNotContains(page, "SMS")
        self.assertNotContains(page, "dev inbox")

    def test_phone_is_required_valid_and_unique(self):
        data = dict(SIGNUP, phone="")
        self.assertEqual(self.client.post(reverse("accounts:signup"), data).status_code, 200)
        data = dict(SIGNUP, phone="12345")
        self.assertEqual(self.client.post(reverse("accounts:signup"), data).status_code, 200)
        User.objects.create_user("other", phone="+8801711111111")
        resp = self.client.post(reverse("accounts:signup"), SIGNUP)
        self.assertContains(resp, "already used")
        self.assertFalse(User.objects.filter(username="newbie").exists())

    def test_terms_must_be_accepted(self):
        data = dict(SIGNUP)
        data.pop("accept_terms")
        resp = self.client.post(reverse("accounts:signup"), data)
        self.assertContains(resp, "accept the Terms")
        self.assertFalse(User.objects.filter(username="newbie").exists())

    def test_demo_email_addresses_are_refused(self):
        for email in ("a@example.com", "b@shop.test", "c@stockease.local"):
            resp = self.client.post(reverse("accounts:signup"), dict(SIGNUP, email=email))
            self.assertContains(resp, "real email address")
        self.assertFalse(User.objects.filter(username="newbie").exists())

    def test_signup_rejects_html_in_name(self):
        resp = self.client.post(reverse("accounts:signup"), dict(SIGNUP, first_name="<script>alert(1)</script>"))
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(User.objects.filter(username="newbie").exists())

    def test_full_verification_flow_then_approval_then_login(self):
        manager = User.objects.create_user("boss", password="Pass-12345", role=User.Role.MANAGER, email="boss@gmail.com")
        verify_url = self.client.post(reverse("accounts:signup"), SIGNUP).url
        user = User.objects.get(username="newbie")
        token = verify_url.split("/")[-2]

        # Not verified yet: login explains and links to the verify page; manager can't approve.
        resp = self.client.post(reverse("accounts:login"), {"username": "newbie", "password": "Sup3r-Secret!x"})
        self.assertContains(resp, "verify your email address")
        self.assertContains(resp, "/accounts/verify/")
        self.client.force_login(manager)
        self.client.post(reverse("accounts:staff_approve", args=[user.pk]))
        user.refresh_from_db()
        self.assertFalse(user.is_approved)
        self.client.logout()

        status = self.client.get(reverse("accounts:verify_status", args=[token])).json()
        self.assertEqual((status["email_verified"], status["done"]), (False, False))

        # Click the email link: redirected straight to the "done" page.
        resp = self.client.get(email_link())
        self.assertRedirects(resp, reverse("accounts:verify_done"))
        user.refresh_from_db()
        self.assertTrue(user.email_verified)
        self.assertTrue(any("waiting for approval" in m.subject for m in mail.outbox))  # manager emailed
        self.assertTrue(Notification.objects.filter(user=manager, topic="signup").exists())  # and belled

        # The page's polling now forwards to "done"; the link can't be used again.
        status = self.client.get(reverse("accounts:verify_status", args=[token])).json()
        self.assertTrue(status["done"])

        # Approval, then login works and the new cashier gets a welcome notification.
        self.client.force_login(manager)
        self.client.post(reverse("accounts:staff_approve", args=[user.pk]))
        self.client.logout()
        user.refresh_from_db()
        self.assertTrue(user.is_active and user.is_approved)
        self.assertEqual(user.approved_by, manager)
        self.assertTrue(Notification.objects.filter(user=user, topic="account").exists())
        resp = self.client.post(reverse("accounts:login"), {"username": "newbie", "password": "Sup3r-Secret!x"})
        self.assertEqual(resp.status_code, 302)

    def test_bad_or_tampered_links_are_rejected(self):
        verify_url = self.client.post(reverse("accounts:signup"), SIGNUP).url
        link = email_link()
        resp = self.client.get(link[:-3] + "abc/")
        self.assertRedirects(resp, reverse("accounts:login"))
        self.assertFalse(User.objects.get(username="newbie").email_verified)
        self.assertRedirects(self.client.get(verify_url.replace("/verify/", "/verify/x")), reverse("accounts:login"))

    def test_resend_link_has_cooldown(self):
        verify_url = self.client.post(reverse("accounts:signup"), SIGNUP).url
        self.client.post(verify_url, {"action": "resend_email"})
        self.assertEqual(len(mail.outbox), 1)  # too soon: not sent again
        User.objects.filter(username="newbie").update(verification_sent_at=timezone.now() - timedelta(minutes=5))
        self.client.post(verify_url, {"action": "resend_email"})
        self.assertEqual(len(mail.outbox), 2)

    def test_mail_server_failure_is_explained(self):
        import smtplib
        from unittest import mock

        error = smtplib.SMTPAuthenticationError(535, b"Username and Password not accepted")
        with mock.patch("apps.accounts.verification.send_branded_email", side_effect=error):
            resp = self.client.post(reverse("accounts:signup"), SIGNUP, follow=True)
        self.assertContains(resp, "refused the login")
        self.assertTrue(User.objects.filter(username="newbie").exists())  # the account is still created

    def test_manager_can_confirm_email_when_mail_cannot_arrive(self):
        manager = User.objects.create_user("boss", password="Pass-12345", role=User.Role.MANAGER)
        self.client.post(reverse("accounts:signup"), SIGNUP)
        user = User.objects.get(username="newbie")
        self.client.force_login(manager)
        self.client.post(reverse("accounts:staff_confirm_email", args=[user.pk]))
        user.refresh_from_db()
        self.assertTrue(user.email_verified)
        self.client.post(reverse("accounts:staff_approve", args=[user.pk]))
        user.refresh_from_db()
        self.assertTrue(user.is_approved)


class LoginTests(TestCase):
    def setUp(self):
        cache.clear()  # login lockout counters live in the cache
        self.manager = User.objects.create_user("boss", password="Pass-12345", role=User.Role.MANAGER)

    def test_login_and_logout(self):
        User.objects.create_user("cash", password="Pass-12345", role=User.Role.CASHIER)
        resp = self.client.post(reverse("accounts:login"), {"username": "cash", "password": "Pass-12345"})
        self.assertEqual(resp.status_code, 302)
        self.assertRedirects(self.client.get(reverse("core:home")), reverse("core:cashier_dashboard"))
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)  # logout is POST only
        self.client.post(reverse("accounts:logout"))
        self.assertEqual(self.client.get(reverse("core:cashier_dashboard")).status_code, 302)

    def test_csrf_is_enforced(self):
        client = self.client_class(enforce_csrf_checks=True)
        resp = client.post(reverse("accounts:login"), {"username": "a", "password": "b"})
        self.assertEqual(resp.status_code, 403)

    def test_pending_verified_cashier_is_told_to_wait(self):
        User.objects.create_user("wait", password="Pass-12345", is_active=False, is_approved=False)
        resp = self.client.post(reverse("accounts:login"), {"username": "wait", "password": "Pass-12345"})
        self.assertContains(resp, "waiting for a manager")
        resp = self.client.post(reverse("accounts:login"), {"username": "wait", "password": "wrong-one"})
        self.assertNotContains(resp, "waiting for a manager")

    def test_remember_me_keeps_session_and_username(self):
        resp = self.client.post(reverse("accounts:login"), {"username": "boss", "password": "Pass-12345", "remember_me": "on"})
        self.assertEqual(resp.status_code, 302)
        self.assertGreater(self.client.session.get_expiry_age(), 60 * 60 * 24 * 20)
        self.assertFalse(self.client.session.get_expire_at_browser_close())
        self.assertIn("stockease_remember", resp.cookies)
        self.client.post(reverse("accounts:logout"))
        page = self.client.get(reverse("accounts:login"))
        self.assertContains(page, 'value="boss"')                        # username filled in
        self.assertContains(page, "Not boss?")
        self.client.post(reverse("accounts:forget_me"))
        self.assertNotContains(self.client.get(reverse("accounts:login")), 'value="boss"')
        resp = self.client.post(reverse("accounts:login"), {"username": "boss", "password": "Pass-12345"})
        self.assertTrue(self.client.session.get_expire_at_browser_close())

    def test_lockout_after_too_many_wrong_passwords(self):
        for _ in range(5):
            self.client.post(reverse("accounts:login"), {"username": "boss", "password": "nope"})
        resp = self.client.post(reverse("accounts:login"), {"username": "boss", "password": "Pass-12345"})
        self.assertContains(resp, "Too many failed attempts")


class PasswordResetTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("boss", email="boss@example.com", password="Pass-12345", role=User.Role.MANAGER)

    def test_unknown_address_reveals_nothing(self):
        resp = self.client.post(reverse("accounts:password_reset"), {"email": "nobody@example.com"})
        self.assertRedirects(resp, reverse("accounts:password_reset_done"))
        self.assertEqual(len(mail.outbox), 0)

    def test_reset_by_email_or_username_and_set_new_password(self):
        self.client.post(reverse("accounts:password_reset"), {"email": "boss"})
        self.client.post(reverse("accounts:password_reset"), {"email": "BOSS@example.com"})
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn("Choose a new password", mail.outbox[0].alternatives[0][0])
        link = email_link()
        resp = self.client.get(link, follow=True)
        set_url = resp.redirect_chain[-1][0]
        resp = self.client.post(set_url, {"new_password1": "Brand-New-Pass1", "new_password2": "Brand-New-Pass1"})
        self.assertRedirects(resp, reverse("accounts:password_reset_complete"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Brand-New-Pass1"))


class AdminSeparationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.admin = User.objects.create_superuser("rayhan", "r@example.com", "rayhan")
        self.manager = User.objects.create_user("boss", password="Pass-12345", role=User.Role.MANAGER)

    def test_superuser_gets_admin_role_and_hash_is_visible_in_admin(self):
        self.assertEqual(self.admin.role, User.Role.ADMIN)
        self.client.force_login(self.admin)
        resp = self.client.get(reverse("admin:accounts_user_change", args=[self.admin.pk]))
        self.assertContains(resp, self.admin.password[:30])
        self.assertTrue(self.admin.password.startswith("pbkdf2_sha256$"))

    def test_admin_cannot_use_shop_login_or_pages(self):
        resp = self.client.post(reverse("accounts:login"), {"username": "rayhan", "password": "rayhan"})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Admin Page")
        self.client.force_login(self.admin)
        self.assertRedirects(self.client.get(reverse("core:home")), reverse("admin:index"))
        self.assertEqual(self.client.get(reverse("core:manager_dashboard")).status_code, 403)

    def test_login_page_has_admin_button_and_manager_pages_do_not(self):
        self.assertContains(self.client.get(reverse("accounts:login")), reverse("admin:login"))
        self.client.force_login(self.manager)
        for name in ["core:manager_dashboard", "accounts:staff_list", "accounts:profile"]:
            self.assertNotContains(self.client.get(reverse(name)), "/admin/", msg_prefix=name)

    def test_manager_cannot_see_or_edit_the_admin(self):
        self.client.force_login(self.manager)
        self.assertNotContains(self.client.get(reverse("accounts:staff_list")), "rayhan")
        self.assertEqual(self.client.get(reverse("accounts:staff_update", args=[self.admin.pk])).status_code, 404)
        resp = self.client.post(reverse("accounts:staff_create"), {
            "username": "sneaky", "first_name": "S", "email": "s@example.com", "role": "admin",
            "password1": "Sup3r-Secret!x", "password2": "Sup3r-Secret!x",
        })
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(User.objects.filter(username="sneaky").exists())


class StaffTests(TestCase):
    def setUp(self):
        self.manager = User.objects.create_user("boss", password="Pass-12345", role=User.Role.MANAGER)
        self.cashier = User.objects.create_user("cash", password="Pass-12345", role=User.Role.CASHIER)

    def test_cashier_cannot_approve(self):
        pending = User.objects.create_user("p", is_active=False, is_approved=False)
        self.client.force_login(self.cashier)
        self.assertEqual(self.client.post(reverse("accounts:staff_approve", args=[pending.pk])).status_code, 403)

    def test_manager_rejects_sign_up(self):
        pending = User.objects.create_user("p", is_active=False, is_approved=False)
        self.client.force_login(self.manager)
        self.client.post(reverse("accounts:staff_reject", args=[pending.pk]))
        self.assertFalse(User.objects.filter(username="p").exists())

    def test_profile_photo_upload(self):
        from io import BytesIO

        from PIL import Image

        buf = BytesIO()
        Image.new("RGB", (40, 40), (99, 117, 69)).save(buf, "PNG")
        photo = SimpleUploadedFile("me.png", buf.getvalue(), content_type="image/png")
        self.client.force_login(self.cashier)
        resp = self.client.post(reverse("accounts:profile"), {"first_name": "Cash", "avatar": photo})
        self.assertRedirects(resp, reverse("accounts:profile"))
        self.cashier.refresh_from_db()
        self.assertTrue(self.cashier.avatar.name.startswith("avatars/"))
        self.assertContains(self.client.get(reverse("accounts:profile")), self.cashier.avatar.url)
        self.cashier.avatar.delete(save=False)

    def test_profile_rejects_fake_image(self):
        self.client.force_login(self.cashier)
        fake = SimpleUploadedFile("me.png", b"not an image", content_type="image/png")
        resp = self.client.post(reverse("accounts:profile"), {"first_name": "Cash", "avatar": fake})
        self.assertEqual(resp.status_code, 200)


class RoleAccessTests(TestCase):
    def setUp(self):
        self.manager = User.objects.create_user("boss", password="Pass-12345", role=User.Role.MANAGER)
        self.cashier = User.objects.create_user("cash", password="Pass-12345", role=User.Role.CASHIER)

    def test_cashier_cannot_open_manager_pages_by_typing_the_link(self):
        self.client.force_login(self.cashier)
        for name in ["core:manager_dashboard", "accounts:staff_list", "inventory:product_create",
                     "inventory:supplier_list", "reports:sales_history", "reorders:reorder_list",
                     "reports:sales_history_pdf", "reports:stock_summary_pdf"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 403, name)

    def test_manager_cannot_open_cashier_dashboard(self):
        self.client.force_login(self.manager)
        self.assertEqual(self.client.get(reverse("core:cashier_dashboard")).status_code, 403)

    def test_anonymous_is_sent_to_login(self):
        resp = self.client.get(reverse("inventory:product_list"))
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse("accounts:login"), resp["Location"])

    def test_last_manager_cannot_be_disabled(self):
        other = User.objects.create_user("boss2", password="Pass-12345", role=User.Role.MANAGER)
        self.client.force_login(other)
        resp = self.client.post(reverse("accounts:staff_update", args=[self.manager.pk]), {"first_name": "B", "role": "manager"})
        self.assertEqual(resp.status_code, 302)  # boss disabled, boss2 still active
        resp = self.client.post(reverse("accounts:staff_update", args=[other.pk]), {"first_name": "B", "role": "cashier", "is_active": "on"})
        self.assertEqual(resp.status_code, 200)

    def test_manager_cannot_demote_self(self):
        self.client.force_login(self.manager)
        resp = self.client.post(reverse("accounts:staff_update", args=[self.manager.pk]),
                                {"first_name": "B", "role": "cashier", "is_active": "on"})
        self.assertEqual(resp.status_code, 200)
        self.manager.refresh_from_db()
        self.assertEqual(self.manager.role, User.Role.MANAGER)
