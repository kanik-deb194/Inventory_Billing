# Frontend guide: how the templates and the backend connect

> **Everything in this guide is already wired up.** The backend follows it exactly.
> Keep it as a reference when you change a view, a template or a URL.

---

## 1. CSS build (Tailwind)

`static/css/output.css` is **already built**, so the site works without Node.
Only rebuild it when you add new Tailwind classes to a template:

```bash
npm install          # once
npm run build:css    # one-off build (minified)
npm run watch:css    # rebuild automatically while you work
```

The theme lives in `static/src/input.css` (neumorphism classes such as `neu-card`, `neu-btn`,
`neu-inset`) and `tailwind.config.js` (palette: `cream` #EBEBD8, `moss` #637545,
`forest` #455230, `sage` #9BA685).

---

## 2. `config/settings.py`

Already configured: the six apps in `INSTALLED_APPS`, `AUTH_USER_MODEL = "accounts.User"`,
`templates/` and `static/` folders, the `apps.core.context_processors.site` context processor,
login URLs, the console email backend for supplier notices, security settings, and Cloudinary
(switched on automatically when `CLOUDINARY_URL` is in `.env`, with a local fallback otherwise).
Optional values go in `.env` (see `.env.example`).

---

## 3. `config/urls.py` and each app's `urls.py`

Every template uses **namespaced** URL names, so each app's `urls.py` must set `app_name`.

```python
# config/urls.py
urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("apps.core.urls")),
    path("accounts/", include("apps.accounts.urls")),
    path("inventory/", include("apps.inventory.urls")),
    path("billing/", include("apps.billing.urls")),
    path("reports/", include("apps.reports.urls")),
    path("reorders/", include("apps.reorders.urls")),
]
# Our error pages live in templates/errors/, so point Django at small views that render them
handler400 = "apps.core.views.error_400"
handler403 = "apps.core.views.error_403"
handler404 = "apps.core.views.error_404"
handler500 = "apps.core.views.error_500"
```

### URL names the templates use

| App (`app_name`) | Name | Argument | Who can open it |
|---|---|---|---|
| core | `home` | | everyone |
| core | `manager_dashboard` | | manager |
| core | `cashier_dashboard` | | cashier |
| accounts | `login`, `signup`, `forget_me` (POST) | | everyone |
| accounts | `verify`, `verify_status` (JSON) | signed `token` | the person who signed up |
| accounts | `verify_email` | `uidb64`, `token` | link from the email |
| accounts | `verify_done`, `password_reset*` | | everyone |
| accounts | `logout` | | logged in (**POST only**, the header sends a form) |
| accounts | `profile` | | logged in |
| accounts | `staff_list`, `staff_create` | | manager |
| accounts | `staff_update` | `pk` | manager |
| inventory | `product_list` | | both (cashier read-only) |
| inventory | `product_detail` | `pk` | both |
| inventory | `product_create` | | manager |
| inventory | `product_update`, `product_delete`, `stock_adjust` | `pk` | manager |
| inventory | `category_list`, `category_create` | | manager |
| inventory | `category_update` | `pk` | manager |
| inventory | `supplier_list`, `supplier_create` | | manager |
| inventory | `supplier_detail`, `supplier_update` | `pk` | manager |
| inventory | `low_stock` | | manager |
| billing | `invoice_create`, `invoice_list` | | both |
| billing | `invoice_detail`, `invoice_pdf` | `pk` | both (cashier: own invoices only) |
| billing | `customer_list`, `customer_create` | | both |
| billing | `customer_update` | `pk` | both |
| billing | `product_search` | | both (returns JSON, see section 7) |
| reports | `sales_history`, `stock_summary`, `best_sellers` and their `*_pdf` downloads | | manager |
| reorders | `reorder_list`, `notification_log` | | manager |
| reorders | `reorder_detail`, `reorder_update_status`, `purchase_order_pdf` | `pk` | manager |
| core | `export_data`, `import_template`, `import_data` (POST) | `kind` (`products`, `suppliers`, `categories`, `customers`, `invoices`, `reorders`, `low_stock`, `sales`) | see `apps/core/datasets.py` |
| core | `terms`, `privacy`, `team` | | everyone (staff see them inside their portal layout) |
| core | `notification_list`, `notification_feed` (JSON) | | manager, cashier |
| core | `notification_open` (POST) | `pk` | the owner of that notification |
| core | `notification_mark_all`, `notification_clear` (POST) | | manager, cashier |
| accounts | `staff_approve`, `staff_reject`, `staff_confirm_email` (POST) | `pk` | manager |

Protect every manager view on the **server** with your `@role_required("manager")` decorator or mixin
(`apps/accounts/decorators.py`, `mixins.py`). Hiding links isn't enough.

---

## 4. Context processor: `apps/core/context_processors.py`

Every page reads these variables, so return them from one function called `site`:

| Variable | Used for | Example |
|---|---|---|
| `SITE_NAME` | header, footer, title, invoice | `"StockEase"` |
| `CURRENCY` | every price | `"৳"` |
| `SHOP_ADDRESS`, `SHOP_PHONE` | footer, emails, PDFs | strings |
| `base_template` | shared pages choose the layout | `"layouts/manager_base.html"` for managers, `"layouts/cashier_base.html"` for cashiers |
| `pending_reorder_count` | badge in the manager sidebar | number of pending reorders (managers only) |
| `pending_approval_count` | "new" badge on Staff + dashboard banner | verified sign-ups waiting for approval |
| `public_base` | Terms / Privacy / Team pages choose the layout | the portal layout for staff, `"layouts/public_base.html"` for visitors |
| `show_bell` | header shows the bell (+ loads `bell.js`) | `True` for managers and cashiers |
| `bell_unread`, `bell_items` | bell badge and the latest 8 notifications | number, queryset |

Pages shared by both roles (products, product detail, invoices, customers, profile) use
`{% extends base_template %}`. That's how cashiers get the phone layout and managers get the PC layout.

---

## 5. Context each template expects

| Template | Variables |
|---|---|
| `core/home.html` | none (optional `features`) |
| `core/manager_dashboard.html` | `stats` (dict: `today_sales`, `today_invoices`, `total_products`, `total_suppliers`, `low_stock_count`, `pending_reorders`), `recent_invoices`, `low_stock_products`, `recent_reorders` |
| `core/cashier_dashboard.html` | `today_sales`, `today_invoice_count`, `my_recent_invoices` |
| `accounts/login.html` | `form` (Django `AuthenticationForm`) |
| `accounts/signup.html` | `form` (new users get role **cashier**) |
| `accounts/profile.html` | optional `form` |
| `accounts/staff_list.html` | `staff`, `page_obj` (optional) |
| `accounts/staff_form.html` | `form`, `object` (when editing) |
| `inventory/product_list.html` | `page_obj`, `q`, `categories`, `selected_category` (string), `stock_filter` (`"low"` / `"out"`) |
| `inventory/product_form.html` | `form` (use `enctype` multipart, it's already set), `object` |
| `inventory/product_detail.html` | `product`, `reorder_requests` |
| `inventory/product_confirm_delete.html` | `object` |
| `inventory/category_list.html` | `categories` (annotate `product_count`) |
| `inventory/category_form.html` | `form`, `object` |
| `inventory/supplier_list.html` | `suppliers` (annotate `product_count`), `page_obj` (optional) |
| `inventory/supplier_form.html` | `form`, `object` |
| `inventory/supplier_detail.html` | `supplier`, `products`, `reorder_requests` |
| `inventory/stock_adjust_form.html` | `form` (e.g. `change` integer + `reason`), `product` |
| `inventory/low_stock_list.html` | `products` (optional attribute `has_open_reorder`) |
| `billing/invoice_create.html` | `form` (see section 7) |
| `billing/invoice_list.html` | `page_obj`, `q`, `date_from`, `date_to`, optional `search_total` |
| `billing/invoice_detail.html` | `invoice` (PDF: `billing:invoice_pdf`) |
| `billing/customer_list.html` | `page_obj` (annotate `invoice_count`), `q` |
| `billing/customer_form.html` | `form`, `object` (honour `next` to go back to the invoice) |
| `reports/sales_history.html` | `page_obj`, `date_from`, `date_to`, `totals` (`revenue`, `count`, `average`), `chart_data` |
| `reports/stock_summary.html` | `summary` (`total_products`, `total_units`, `stock_value`, `low_stock_count`, `out_of_stock_count`), `by_category` (list of `name`, `products`, `units`, `value`), `chart_data` |
| `reports/best_sellers.html` | `items` (list of `product_name`, `total_qty`, `total_revenue`), `period` (`"7"`, `"30"`, `"90"`, `"all"`), `chart_data` |
| `reorders/reorder_list.html` | `page_obj`, `status_choices` (`ReorderRequest.Status.choices`), `current_status` |
| `reorders/reorder_detail.html` | `reorder`, `notifications` |
| `reorders/supplier_notification_log.html` | `page_obj` |

`chart_data` is always a list like `[{"label": "Rice 5kg", "value": 42}]`. The template turns it
into JSON safely with `json_script`.

---

## 6. Model field names the templates read

- **User** (`accounts.User`, extends `AbstractUser`): `role` with choices `"manager"` / `"cashier"`
  (so `get_role_display` works), optional `phone`.
- **Category**: `name`, `description`
- **Supplier**: `name`, `contact_person`, `phone`, `email`, `address`
- **Product**: `name`, `sku`, `description`, `category` (FK), `supplier` (FK), `price`, `cost_price`,
  `quantity`, `reorder_level`, `reorder_quantity`, `image` (`CloudinaryField` or `ImageField`, can be empty), `updated_at`
- **Customer**: `name`, `phone`, `email`
- **Invoice**: `number`, `customer` (FK, nullable = walk-in), `cashier` (FK to User), `created_at`,
  `subtotal`, `discount`, `total`, `notes`; related items via `related_name="items"`
- **InvoiceItem**: `invoice`, `product`, `product_name` (copy of the name at sale time), `unit_price`, `quantity`, `line_total`
- **ReorderRequest**: `product`, `supplier`, `quantity`, `status` (`pending` / `sent` / `received` / `cancelled`),
  `auto_created`, `stock_at_request`, `created_at`, `notified_at`
- **SupplierNotification** (one email to a supplier): `reorder` (FK), `supplier`, `recipient`, `subject`, `message`,
  `delivered`, `error`, `sent_at`
- **User** (extra): `avatar` (photo), `email_verified`, `is_verified`, `initials`, `role` (`manager` / `cashier` / `admin`)
- **Notification** (bell): `user`, `kind` (`info` / `success` / `warning` / `danger`), `topic` (`signup`, `stock`,
  `reorder`, `sale`, `account`, `general`), `title`, `body`, `url`, `created_at`, `read_at`, `is_unread`.
  Create them with `apps/core/notify.py`: `notify(user, title=..., ...)`, `notify_managers(...)`, `notify_shop(...)`.
- **Customer** (extra): `photo`, `initials`

---

## 7. Special contracts with the JavaScript

**Invoice form** (`billing/forms.py`, `InvoiceForm`) must have these fields:
- `customer`: `ModelChoiceField`, `required=False` (empty means walk-in customer)
- `discount`: `DecimalField`, `min_value=0` (the JS reads `name="discount"`)
- `notes`: optional text
- `items_json`: `CharField(widget=forms.HiddenInput)`. The JS fills it with
  `[{"product_id": 3, "quantity": 2, ...}]`. On the server, **only trust `product_id` and `quantity`**.
  Re-read price and stock from the database, check stock, and save inside `transaction.atomic()` with
  `select_for_update()`. Then reduce stock, which is what triggers the auto-reorder.

**Product search** (`billing:product_search`, GET `?q=`) must return JSON:
```json
{"results": [{"id": 3, "name": "Rice 5kg", "sku": "RC-5", "price": "12.50", "stock": 10, "image": "https://res.cloudinary.com/..."}]}
```
Limit it to about 10 results and require login.

**Reorder status** (`reorders:reorder_update_status`, POST): field `status` = `sent`, `received` or `cancelled`.
When it's `received`, add `quantity` to the product's stock.

**Logout** must accept POST (Django's `LogoutView` already does).

---

**Reusable partials added in this version**
- `partials/avatar.html` (`person`, `size`, optional `id`): photo or initials for staff and customers.
- `partials/excel_tools.html` (`kind`, `title`, `can_import`): Export / Import Excel buttons + import dialog.
- `partials/pdf_button.html` (`href`, `label`, `css`): a download link for a server-made PDF.
- `reorders/_delivery_badge.html` (`n`): Delivered / Not sent / Sending.
- `partials/academic_notice.html`: the "university project" notice (in `base.html`; `notice.js`).
- `partials/bell_items.html`, `partials/bell_icon.html`: the bell list (also returned by `notification_feed`).
- `layouts/public_base.html`, `core/_legal_layout.html`: layouts for the public pages.
- Template filter `{% load stockease %}{{ date|ago }}` gives "just now" / "5 minutes ago".

**JavaScript added or changed**
- `main.js`: back-button trail in `sessionStorage`, `<dialog>` open/close (`data-open-dialog`, `data-close-dialog`),
  image preview for any `[data-image-input]` (`data-preview` = id of the preview element).
- `verify.js`: polls `accounts:verify_status` every 4 s and moves on with `location.replace()`; resend cool-down.
- `notice.js`: shows the project notice once per browser (`localStorage` key `stockease-academic-notice-v1`);
  any `[data-open-notice]` element opens it again.
- `bell.js`: polls `core:notification_feed` every 30 s, refreshes the list when the bell opens, "Mark all read" via fetch.
- `legal.js`: highlights the current section in the Terms / Privacy "On this page" list.

**The ৳ sign**: `static/fonts/StockTaka.ttf` holds only ৳, drawn as tall as the digits. It is the first font
in `tailwind.config.js` (`@font-face` with `unicode-range: U+09F3` in `static/src/input.css`), so every
`{{ CURRENCY }}` on every page is the bigger sign automatically. PDFs use the same font (`apps/core/pdf.py`).
- `reports-charts.js`: `data-chart="area"` (SVG line/area with tooltips) and `data-chart="bar"` (bars with tooltips).
- `messages.js`: every toast hides itself (success/info 4.5 s, warning 7 s, error 8 s; hover pauses).
- `effects.js`: cursor effect (`#cursor-fx` in `base.html`).

---

## 8. Messages (success / error)

Use Django messages in every view that changes data, for example
`messages.success(request, "Invoice INV-0012 created.")` or `messages.error(request, "Not enough stock for Rice 5kg.")`.
The toast styles and auto-hide (for every type, including errors) are already done.
