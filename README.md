# StockEase: Inventory & Billing System

A simple shop system for tracking stock and making invoices, built with **Django**, **HTML**,
**Tailwind CSS** (neumorphism theme) and **vanilla JavaScript**.

Made by **UIU Team Alpha Trinity**.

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
| Waiting cashier | `nadia` | `Cashier@123` | Signed up and **verified** her email and phone, waiting for a manager to approve her. |
| Unverified sign-up | `tamim` | `Cashier@123` | Signed up but **hasn't verified** yet, so the manager can't approve him. |
| **Site admin** | `rayhan` | `rayhan` | Only the Django **Admin Page**. Use the **Admin Page** button on the login page. |

**The admin is separate from the shop.** `rayhan` is not a manager: the shop login refuses this
account and points to the Admin Page, managers never see it in their staff list, and the manager
portal has no Admin Page links. In the Admin Page, under **Users**, you can see every password
exactly as it is stored: a salted PBKDF2-SHA256 hash.

> The admin password `rayhan` was requested on purpose. It is too weak for the sign-up form's
> rules, so it was set directly. It is still stored as a hash. Change it before going online.

## Sign up: email link + phone code + manager approval

1. A new cashier fills in the **Sign up** form (a mobile number is required).
2. StockEase emails a **verification link** and texts a **6-digit code**. The verify page shows both steps.
3. Clicking the link (on any device) marks the email as verified and opens the next step straight away.
   The verify page notices by itself and replaces itself, so no stale page is left behind.
4. Typing the code verifies the phone (10 minutes, 5 tries, a new code every 60 seconds).
5. Managers get an email and see the person under **Staff → Waiting for approval**, with
   *Email verified* / *Phone verified* badges. **Approve** only works once both are verified.
6. After approval the cashier can log in.

Fake email addresses never get past step 3, and fake numbers never get past step 4.

## Real email and SMS (fill in `.env`)

Out of the box nothing is really sent: every email and SMS is kept in the **dev inbox** at
**http://127.0.0.1:8000/dev/inbox/** (only while `DEBUG` is on), so you can click the links and read
the codes while testing. To send for real, copy `.env.example` to a new file named `.env` next to
`manage.py`, fill in the parts below and restart the server.

**Email (Gmail, free):**
1. Use (or create) a Gmail account for the shop and turn on **2-Step Verification**.
2. Open https://myaccount.google.com/apppasswords, create an app password named "StockEase" and copy the 16 letters.
3. In `.env`:
   ```
   EMAIL_HOST_USER=your.shop.address@gmail.com
   EMAIL_HOST_PASSWORD=abcd efgh ijkl mnop
   ```
   Use the **app password**, not your normal Gmail password. Outlook, Brevo, Mailgun and others
   also work: set `EMAIL_HOST` and `EMAIL_PORT` too (see `.env.example`).

**SMS (Twilio):**
1. Create an account at https://www.twilio.com/try-twilio and get a Twilio phone number.
2. Copy the **Account SID**, **Auth Token** and the number from the Twilio Console into `.env`:
   ```
   TWILIO_ACCOUNT_SID=ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
   TWILIO_AUTH_TOKEN=your_auth_token
   TWILIO_FROM_NUMBER=+15551234567
   ```
   A free trial can only text numbers you verified in Twilio; a paid account can text anyone.

Email and SMS work independently: you can set up only email, and SMS stays in the dev inbox.
Sending happens in the background, so pages stay fast. Every attempt is recorded (Admin Page →
*Outbox messages*), and a wrong password or no internet never breaks a sale.

**Reorder emails to suppliers** go to each supplier's own email address, so put **real addresses**
on your suppliers (the demo ones end in `.example`, e.g. use your own address to test). Each email is
addressed to that supplier's contact person and lists their name and address, the product, SKU,
quantity, unit cost, estimated total, current stock, the delivery date and a reference, with a
**purchase-order PDF** attached. Replies go to `SHOP_EMAIL`. Suppliers with only a phone number get
a personalised SMS. **Reorders → Supplier notices** shows whether each message was *Delivered*,
*Failed* (with the reason) or kept in the dev inbox.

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

- Sign-up **email verification link** and **SMS code**, then manager approval (see above).
- **Real emails and SMS** from `.env`, with a dev inbox when they aren't set up.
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
  created automatically and **the supplier gets a real, personalised email** (or SMS) with a
  purchase-order PDF. Every message and its delivery status is in **Reorders → Supplier notices**.
  Nobody has to remember to restock. Mark a request **Received** and the stock is added back.
  `python manage.py check_low_stock` runs the same check for all products (safety net).

## How the ground rules are met

| Rule | Where |
|---|---|
| Sign up / log in, hashed passwords | `apps/accounts` (Django's PBKDF2 hashing), email link + SMS code verification, manager approval, 5 wrong passwords lock the login for 15 minutes |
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
python manage.py test apps                  # run the 56 automated tests (never sends real messages)
python manage.py seed_demo_data --reset     # rebuild the demo data
python manage.py check_low_stock            # create missing reorder requests
python manage.py createsuperuser            # extra site admin (Admin Page only)
npm install && npm run build:css            # only if you change Tailwind classes
```

## Project structure

```
config/           settings, root URLs
apps/core/        home, dashboards, error pages, security headers, email/SMS sending, PDFs, Excel, demo data
apps/accounts/    custom user (manager / cashier / site admin), sign up + verification, log in, staff
apps/inventory/   products, categories, suppliers, stock movements
apps/billing/     customers, invoices, invoice items, product search API
apps/reports/     sales history, stock summary, best sellers
apps/reorders/    auto-reorder requests, supplier notifications, check_low_stock
templates/        HTML (shared base, layouts, partials, pages)
static/           Tailwind source + built CSS, JavaScript, images
```

`FRONTEND_GUIDE.md` lists which URL names and context variables each template uses.
