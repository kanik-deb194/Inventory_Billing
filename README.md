# StockEase: Inventory & Billing System

A simple shop system for tracking stock and making invoices, built with **Django**, **HTML**,
**Tailwind CSS** (neumorphism theme) and **vanilla JavaScript**.

Made by **UIU Team Alpha Trinity** for **CSE 4165: Web Programming** at
**United International University (UIU)**. StockEase is a university project, not a real shop:
visitors see a notice saying so on their first visit (and the footer says it on every page).

![StockEase](static/images/logo-full.png)

---

## Run it (3 commands)

You need **Python 3.10 or newer**. The database is already included with demo data.

**Windows (Command Prompt or PowerShell)**
```bat
cd inventory_billing
py -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python manage.py runserver
```

**macOS / Linux**
```bash
cd inventory_billing
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python manage.py runserver
```

Open **http://127.0.0.1:8000** and log in.

> The virtual environment (`venv`) is recommended but optional. `pip install -r requirements.txt`
> followed by `python manage.py runserver` also works.

## Demo logins

| Role | Username | Password | What they see |
|---|---|---|---|
| Manager | `manager` | `Manager@123` | Dashboard, products, suppliers, reports, auto-reorders, staff and approvals. |
| Cashier | `cashier` | `Cashier@123` | Phone-friendly screens: new sale, own invoices, stock, customers. |
| Cashier | `rafi` | `Cashier@123` | Second cashier (shows that cashiers only see their own invoices). |
| Waiting cashier | `nadia` | `Cashier@123` | Signed up and **verified** her email, waiting for a manager to approve her. |
| Unverified sign-up | `tamim` | `Cashier@123` | Signed up but **hasn't verified** his email yet, so the manager can't approve him. |
| **Site admin** | `rayhan` | `rayhan` | Only the Django **Admin Page**. Use the **Admin Page** button on the login page. |

**The admin is separate from the shop.** `rayhan` is not a manager: the shop login refuses this
account and points to the Admin Page, managers never see it in their staff list, and the manager
portal has no Admin Page links. In the Admin Page, under **Users**, you can see every password
exactly as it is stored: a salted PBKDF2-SHA256 hash.

> The admin password `rayhan` was requested on purpose. It is too weak for the sign-up form's
> rules, so it was set directly. It is still stored as a hash. Change it before going online.

## Sign up: email verification + manager approval

1. A new cashier fills in the **Sign up** form: name, username, a real email address, a mobile
   number (kept for the staff records, not verified) and a password, and ticks
   **I agree to the Terms & Conditions and the Privacy Policy**. Made-up addresses such as
   `@example.com` or `.local` are refused.
2. StockEase emails a **verification link** right away. If the mail server refuses, the page says why.
3. Clicking the link (on any device) marks the email as verified. The verify page notices by itself
   and moves on, so no stale page is left behind. "Send the link again" works once a minute.
4. Managers get a **bell notification** and an email, and see the person under
   **Staff → Waiting for approval**. **Approve** only works once the email is verified.
   If the email can't reach someone, the manager can press **Confirm email** (or the site admin can
   use *Mark email as verified* on the Admin Page).
5. After approval the cashier gets a welcome notification and can log in.

## Email (Gmail) — already set up in `.env`

All emails (verification links, password resets, manager alerts and supplier purchase orders) are
sent through Gmail's SMTP server with the Google account and **App Password** saved in the private
`.env` file next to `manage.py`. Nothing else needs to be configured.

- `.env` is listed in `.gitignore`: **never upload it to GitHub or share it**. To use another
  account, edit `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL` and `SHOP_EMAIL`
  (see `.env.example`) and restart the server.
- If sending fails, the page shows a clear reason. *"The mail server refused the login"* means the
  address or App Password is wrong, or the Google account doesn't allow App Passwords (some
  school/work accounts block them; then create an App Password on a personal Gmail with
  2-Step Verification turned on at https://myaccount.google.com/apppasswords).
- Every email is logged on the Admin Page under **Core → Email log** (sent, failed with the reason,
  or not sent because the address is a demo address).
- Without `.env` the site still runs, but nothing can be emailed (the pages say so).

**Purchase orders to suppliers** go to each supplier's own email address, addressed to the contact
person, with the product, SKU, quantity, unit cost, estimated total, current stock, delivery date
and a **purchase-order PDF** attached. Replies go to `SHOP_EMAIL`. The demo suppliers have made-up
`.example` addresses, so their orders show as *Not sent*: put a **real address** on a supplier
(for example your own) to receive one. A supplier with no email is never contacted; the managers get
a notification to phone them instead. **Reorders → Supplier notices** shows the status of each email.

## Notification bell

Managers and cashiers have a bell in the header with a live unread count (it checks every
30 seconds and rings when something new arrives). Open it to see the latest items, click one to
open its page (it's marked read), or **Mark all read**. **See all notifications** opens the full
list with *All / Unread* filters and *Clear read*.

- Managers: new verified sign-ups, products that run out, auto-reorder emails sent or failed,
  suppliers without email.
- Cashiers: account approved, products that run out, password changed.

## Project pages

- **Project team** (`/team/`): photos, names, student IDs and WhatsApp numbers of the four team
  members; *Chat on WhatsApp* opens a chat. Linked from the header, footer, home page, account menu
  and the manager menu. Photos are in `static/images/team/`, details in `apps/core/team.py`.
- **Terms & Conditions** (`/terms/`) and **Privacy Policy** (`/privacy/`): linked in the footer,
  the sign-up form (must be accepted), the login page and the project notice.
- **Project notice**: shown once per browser on the first visit; *Project notice* in the footer
  opens it again.

## Forgot password and remember me

- **Forgot password?** on the login page: type your email **or** username; a branded email with a
  one-time link (valid 2 hours) lets you choose a new password.
- **Remember me for 30 days** keeps you logged in after closing the browser and fills in your
  username next time ("Not you?" forgets it). Unticked, you're logged out when the browser closes.
- 5 wrong passwords lock that login for 15 minutes.

## Fresh demo data

The demo sales are dated around the day the database was built. To get 30 days of sales
ending **today** (so "Today's sales" isn't empty), run:

```bash
python manage.py seed_demo_data --reset
```

## What's new in this version

- **Email-only verification** through the team's Gmail (`.env`); SMS/Twilio and the dev inbox were removed.
  The mobile number is still collected on sign-up.
- **Bigger ৳ sign** everywhere: a small bundled font (`static/fonts/StockTaka.ttf`) draws ৳ as tall as
  the digits on every page, chart and PDF.
- **University project notice**, **Terms & Conditions**, **Privacy Policy** and the **Project team** page.
- **Notification bell** for managers and cashiers.
- **Personalised reorder emails** to each supplier with a purchase-order PDF.
- **PDF downloads made on the server** (no print dialog): invoices, purchase orders, sales report,
  stock summary and best sellers. They download straight to the device.
- **Excel**: every list has **Export Excel** (keeps your search/filters) and products, suppliers,
  categories and customers also have **Import Excel** with a ready-made template. Imports check
  every row and change nothing if a row is wrong, telling you which row to fix.
- **Profile photos** for managers and cashiers (My profile) and **customer photos**, shown in the
  header, menus, staff list, customer list and invoices.
- Admin separated from the shop; **Admin Page** button on the login page only.
- Sales history chart: smooth line + area, grid, axis labels, 7-day average, Fridays shaded, and a
  tooltip on hover/tap (date, revenue, invoices, average sale). Bar charts also show tooltips.
- **Back** remembers where you came from (a saved form never becomes the "previous page").
- All messages disappear by themselves (errors after 8 seconds; hover to keep them).
- Solid profile menu, wider manager sidebar, new supplier icon, StockEase logo as the browser tab icon,
  and a new cursor effect (glowing dot, springy ring, trail and a little burst when you click).

## The StockEase look

- **Light and dark mode** (sun/moon button, or press <kbd>T</kbd>). Your choice is remembered.
- Neumorphism design with **3D tilt cards**, cursor effects, card spotlights, button ripples,
  scroll-in animations and counting numbers. Effects switch off for people who prefer reduced motion.
- A short **splash loader** the first time you open the site in a session, and a progress bar on page changes.
- Keyboard shortcuts: <kbd>/</kbd> search, <kbd>N</kbd> new invoice, <kbd>T</kbd> theme.
- Fully responsive: managers get a slide-in menu on phones; cashiers get a bottom bar with a big "New sale" button.

## Features

- **Stock and suppliers:** products, categories, suppliers, stock adjustments with a full history.
- **Invoices:** search products, totals add up automatically, stock goes down automatically
  (in one database transaction, so a failed sale changes nothing).
- **Sales history and stock summary**, with charts.
- **Best-selling items** report (7, 30, 90 days or all time).
- **Search invoices** by customer name, phone, invoice number or date range.
- **Two staff levels:** cashier and manager, checked on the server for every page.
- **Invoices as PDF**: a nicely laid out A4 PDF made on the server, downloaded with one tap.
- **Wow factor: auto-reorder.** When a sale drops stock to the reorder level, a reorder request is
  created automatically and **the supplier gets a real, personalised email** with a
  purchase-order PDF. Every message and its delivery status is in **Reorders → Supplier notices**.
  Nobody has to remember to restock. Mark a request **Received** and the stock is added back.
  `python manage.py check_low_stock` runs the same check for all products (safety net).

## How the ground rules are met

| Rule | Where |
|---|---|
| Sign up / log in, hashed passwords | `apps/accounts` (Django's PBKDF2 hashing), email-link verification, manager approval, 5 wrong passwords lock the login for 15 minutes |
| Two user types, blocked even by typed links | `apps/accounts/decorators.py` (`role_required`) → 403 page |
| SQL injection, XSS, CSRF | Django ORM only; templates auto-escape; CSRF token on every form; Content-Security-Policy header (`apps/core/middleware.py`) |
| Phones and PCs | Cashier layout is phone-first; manager layout is PC-only (`templates/layouts/`) |
| Clear success / error messages | Django messages as toasts (`templates/partials/messages.html`) |
| Fast, no broken images, no blank pages | Pre-built minified CSS, no JS libraries, image fallback script, custom 403/404/500 pages |
| Server-side validation | Forms and model validators in every app (`forms.py`, `apps/core/validators.py`) |
| One shared header and footer | `templates/base.html` + `templates/partials/` |
| Clean database | Normalised tables with foreign keys and constraints (one open reorder per product, unique SKU, unique customer phone, one phone per staff account) |
| Safe uploads | Images: JPG/PNG/WebP up to 2 MB, checked by Pillow. Excel: real .xlsx only, 2 MB, 2000 rows, formulas written as text |
| Images in an outside bucket | Cloudinary (see below) |

## Images and Cloudinary

Product images, profile photos and customer photos go to Cloudinary (the ground rule) when this is in `.env`:

```
CLOUDINARY_URL=cloudinary://API_KEY:API_SECRET@CLOUD_NAME
```

You can copy this value from your Cloudinary dashboard. Without it, the app still works and keeps uploaded
images in a local `media/` folder for development, so nothing ever breaks.

## Useful commands

```bash
python manage.py test apps                  # run the 76 automated tests (never sends real messages)
python manage.py seed_demo_data --reset     # rebuild the demo data
python manage.py check_low_stock            # create missing reorder requests
python manage.py createsuperuser            # extra site admin (Admin Page only)
npm install && npm run build:css            # only if you change Tailwind classes
```

## Project structure

```
config/           settings, root URLs
apps/core/        home, dashboards, error pages, security headers, email sending, notification bell, team/terms/privacy pages, PDFs, Excel, demo data
apps/accounts/    custom user (manager / cashier / site admin), sign up + verification, log in, staff
apps/inventory/   products, categories, suppliers, stock movements
apps/billing/     customers, invoices, invoice items, product search API
apps/reports/     sales history, stock summary, best sellers
apps/reorders/    auto-reorder requests, supplier notifications, check_low_stock
templates/        HTML (shared base, layouts, partials, pages)
static/           Tailwind source + built CSS, JavaScript, images
```

`FRONTEND_GUIDE.md` lists which URL names and context variables each template uses.
