/**
 * invoice-builder.js — the "New invoice" screen (billing/invoice_create.html).
 *
 *  1. Search products as you type (GET data-search-url?q=...)
 *  2. Add items to the cart, change quantity (never more than in stock), remove items
 *  3. Live subtotal / discount / total (numbers count to their new value and flash briefly)
 *  4. Before submitting, writes the cart to the hidden field "items_json":
 *        [{"product_id": 3, "quantity": 2, "name": "...", "price": "12.50", "stock": 10, "image": "..."}]
 *     The server must ONLY trust product_id + quantity + kind, then re-read prices and stock from the database.
 *
 *  5. Search customers by name or phone (GET data-customer-search-url?q=...). Nobody picked = walk-in customer.
 *  6. Managers only: the Voucher button (GET data-voucher-url). A voucher takes its percentage off what is
 *     left after the discount, needs a saved customer, and works once per customer (checked on the server).
 *
 * Expected JSON from the search URL:
 *   {"results": [{"id": 3, "name": "Rice 5kg", "sku": "RC-5", "price": "12.50", "stock": 10, "image": "https://...",
 *                 "near_stock": 3, "near_price": "11.25", "near_percent": 10,
 *                 "near_expires": "28 Dec 2026", "later_expires": "23 Jan 2027"}]}
 *   near_stock = units that expire soon and cost near_price; the rest cost the normal price. A product with
 *   both is listed twice, so the customer's choice is picked. Each choice ("near" / "later") is its own cart line.
 */
(function () {
  "use strict";
  var form = document.querySelector("form[data-invoice-builder]");
  if (!form) return;

  var searchUrl = form.dataset.searchUrl;
  var currency = form.dataset.currency || "";
  var placeholder = form.dataset.placeholder || "";
  var searchInput = document.getElementById("product-search");
  var resultsBox = document.getElementById("product-results");
  var cartList = document.getElementById("cart-items");
  var cartEmpty = document.getElementById("cart-empty");
  var itemCount = document.getElementById("item-count");
  var submitBtn = document.getElementById("invoice-submit");
  var tpl = document.getElementById("cart-item-template");
  var hidden = form.querySelector('input[name="items_json"]');
  var discountInput = form.querySelector('input[name="discount"]');
  var voucherOpen = document.getElementById("voucher-open");          // these four only exist for managers
  var voucherField = voucherOpen && form.querySelector('input[name="voucher"]');
  var voucherCard = document.getElementById("voucher-selected");
  var voucherDialog = document.getElementById("voucher-dialog");

  if (!hidden) {                    // keep working even if the form forgot the hidden field
    hidden = document.createElement("input");
    hidden.type = "hidden"; hidden.name = "items_json";
    form.appendChild(hidden);
  }

  /** cart: "product_id:kind" -> {key, product (search result), kind, id, name, price (cents), stock, image, qty} */
  var cart = new Map();
  var voucher = null;       // {id, name, percent}, or null

  /* ---------- money helpers (work in cents to avoid floating point errors) ---------- */
  function toCents(v) { return Math.round((parseFloat(v) || 0) * 100); }
  function money(cents) { return currency + (cents / 100).toFixed(2); }

  /* ---------- which stock: "near" = expires soon, discounted; "later" = later date, full price ---------- */
  function unitsOf(p, kind) {
    var near = parseInt(p.near_stock, 10) || 0;
    return kind === "near" ? near : (parseInt(p.stock, 10) || 0) - near;
  }
  function makeItem(p, kind, qty) {
    return { key: p.id + ":" + kind, product: p, kind: kind, id: p.id, name: p.name, image: p.image, qty: qty,
             price: toCents(kind === "near" ? p.near_price : p.price), stock: unitsOf(p, kind) };
  }
  function hasChoice(p) { return unitsOf(p, "near") > 0 && unitsOf(p, "later") > 0; }
  function kindLabel(p, kind) {      // "" when there is nothing to tell
    if (kind === "near") return "Near expiry: " + p.near_expires + ", " + p.near_percent + "% off";
    return hasChoice(p) ? "Later date: " + (p.later_expires || "no expiry date") : "";
  }

  /* ---------- animation helpers ---------- */
  var reduce = window.prefersLessMotion();
  var shown = {};            // last value each summary field showed, in cents
  var lastUnits = 0;

  /** Restart a one-off CSS animation class on an element. */
  function replay(el, cls) {
    if (!el || reduce) return;
    el.classList.remove(cls);
    void el.offsetWidth;     // reflow so the animation starts again
    el.classList.add(cls);
    el.addEventListener("animationend", function done() { el.classList.remove(cls); el.removeEventListener("animationend", done); });
  }

  /** Count a money field from its old value to the new one, and flash it. */
  function animateMoney(id, cents, prefix) {
    var el = document.getElementById(id);
    var from = shown[id];
    shown[id] = cents;
    if (from === undefined || from === cents || reduce) { el.textContent = prefix + money(cents); return; }
    el.classList.toggle("is-down", cents < from);
    replay(el, "value-flash");
    var start = performance.now(), dur = 420;
    cancelAnimationFrame(el._frame);
    (function step(now) {
      var p = Math.min(1, (now - start) / dur);
      el.textContent = prefix + money(Math.round(from + (cents - from) * (1 - Math.pow(1 - p, 3))));
      if (p < 1) el._frame = requestAnimationFrame(step);
    })(start);
  }

  /* ---------- rendering ---------- */
  var nodes = new Map();     // cart key -> <li> already on screen

  function render() {
    var subtotal = 0, units = 0;
    nodes.forEach(function (node, id) {           // removed items slide out, then leave the DOM
      if (cart.has(id)) return;
      nodes.delete(id);
      node.removeAttribute("data-cart-item");
      if (reduce) { node.remove(); return; }
      node.classList.remove("cart-item-enter");
      node.classList.add("cart-item-leave");
      setTimeout(function () { node.remove(); }, 300);
    });
    cart.forEach(function (item, id) {
      var node = nodes.get(id), isNew = !node;
      if (isNew) {
        node = tpl.content.firstElementChild.cloneNode(true);
        node.dataset.id = item.key;
        var img = node.querySelector("[data-item-image]");
        img.src = item.image || placeholder;
        img.alt = item.name;
        node.querySelector("[data-item-name]").textContent = item.name;
        node.querySelector("[data-item-stock]").textContent = item.stock;
        if (!reduce) node.classList.add("cart-item-enter");
        cartList.appendChild(node);
        nodes.set(id, node);
      }
      node.querySelector("[data-item-price]").textContent = money(item.price);
      var qty = node.querySelector("[data-item-qty]");
      var changed = !isNew && String(item.qty) !== node.dataset.qty;
      qty.value = item.qty;
      qty.max = item.stock;
      node.dataset.qty = item.qty;
      node.querySelector("[data-qty-inc]").disabled = item.qty >= item.stock;
      var total = node.querySelector("[data-item-total]");
      total.textContent = money(item.price * item.qty);
      var label = node.querySelector("[data-item-near]"), text = kindLabel(item.product, item.kind);
      label.textContent = text;
      label.classList.toggle("hidden", !text);
      label.classList.toggle("text-warning", item.kind === "near");
      label.classList.toggle("text-moss", item.kind !== "near");
      var other = makeItem(item.product, item.kind === "near" ? "later" : "near", 1);
      var swap = node.querySelector("[data-item-switch]");
      swap.classList.toggle("hidden", !hasChoice(item.product));
      swap.textContent = (other.kind === "near" ? "Give near expiry" : "Give later date") + " (" + money(other.price) + ")";
      if (changed) { replay(qty, "qty-pop"); replay(total, "value-flash"); }
      subtotal += item.price * item.qty;
      units += item.qty;
    });

    var discount = Math.min(Math.max(toCents(discountInput ? discountInput.value : 0), 0), subtotal);
    animateMoney("summary-subtotal", subtotal, "");
    animateMoney("summary-discount", discount, "−");
    var voucherOff = 0;
    if (voucherField) {
      if (voucher) voucherOff = Math.floor(((subtotal - discount) * voucher.percent + 50) / 100);   // same rounding as the server
      document.getElementById("summary-voucher-row").classList.toggle("hidden", !voucher);
      document.getElementById("summary-voucher-label").textContent = voucher ? "Voucher: " + voucher.name + " (" + voucher.percent + "%)" : "Voucher";
      animateMoney("summary-voucher", voucherOff, "−");
    }
    animateMoney("summary-total", subtotal - discount - voucherOff, "");

    cartEmpty.classList.toggle("hidden", cart.size > 0);
    itemCount.textContent = units + (units === 1 ? " item" : " items");
    if (units > lastUnits) replay(itemCount, "badge-bounce");
    lastUnits = units;
    submitBtn.disabled = cart.size === 0;
    if (discountInput) discountInput.classList.toggle("is-invalid", toCents(discountInput.value) > subtotal);
    sync();
  }

  function sync() {
    var payload = [];
    cart.forEach(function (i) {
      var p = i.product;
      payload.push({ product_id: i.id, quantity: i.qty, kind: i.kind, name: p.name, price: p.price, stock: p.stock, image: p.image || "",
        near_stock: p.near_stock, near_price: p.near_price, near_percent: p.near_percent,
        near_expires: p.near_expires, later_expires: p.later_expires });
    });
    hidden.value = JSON.stringify(payload);
  }

  /* ---------- cart actions ---------- */
  function addProduct(p, kind) {
    var item = makeItem(p, kind, 1);
    if (item.stock <= 0) { notify(p.name + " is out of stock.", "warning"); return; }
    var existing = cart.get(item.key);
    if (existing) {
      if (existing.qty >= existing.stock) { notify("Only " + existing.stock + " of " + existing.name + " in stock.", "warning"); return; }
      existing.qty += 1;
    } else {
      cart.set(item.key, item);
    }
    render();
  }

  function setQty(id, qty) {
    var item = cart.get(String(id));
    if (!item) return;
    qty = parseInt(qty, 10);
    if (isNaN(qty) || qty < 1) qty = 1;
    if (qty > item.stock) { qty = item.stock; notify("Only " + item.stock + " in stock.", "warning"); }
    item.qty = qty;
    render();
  }

  /** Move a line to the other stock (near expiry <-> later date), as many units as that stock has. */
  function switchStock(key) {
    var item = cart.get(key);
    var other = makeItem(item.product, item.kind === "near" ? "later" : "near", 0);
    other = cart.get(other.key) || other;
    var units = Math.min(item.qty, other.stock - other.qty);
    if (units < item.qty) {
      notify("Only " + other.stock + " " + (other.kind === "near" ? "near-expiry " : "later-date ") + item.name + " in stock.", "warning");
    }
    if (units <= 0) return;
    other.qty += units;
    item.qty -= units;
    cart.set(other.key, other);
    if (item.qty === 0) cart.delete(key);
    render();
  }

  cartList.addEventListener("click", function (e) {
    var row = e.target.closest("[data-cart-item]");
    if (!row) return;
    var id = row.dataset.id, item = cart.get(id);
    if (e.target.closest("[data-qty-inc]")) setQty(id, item.qty + 1);
    else if (e.target.closest("[data-qty-dec]")) { if (item.qty > 1) setQty(id, item.qty - 1); }
    else if (e.target.closest("[data-item-switch]")) switchStock(id);
    else if (e.target.closest("[data-item-remove]")) { cart.delete(id); render(); }
  });
  cartList.addEventListener("change", function (e) {
    var row = e.target.closest("[data-cart-item]");
    if (!e.target.matches("[data-item-qty]") || !row) return;   // an item that is sliding out is ignored
    setQty(row.dataset.id, e.target.value);
  });
  if (discountInput) discountInput.addEventListener("input", render);

  /* ---------- product search ---------- */
  var timer, controller, activeIndex = -1, lastResults = [];

  function closeResults() { clearTimeout(timer); if (controller) controller.abort(); resultsBox.classList.add("hidden"); resultsBox.innerHTML = ""; activeIndex = -1; searchInput.setAttribute("aria-expanded", "false"); }

  function showResults(list) {
    lastResults = [];                      // [{product, kind}], a product with both kinds of stock gives two rows
    list.forEach(function (p) {
      if (unitsOf(p, "near") > 0) lastResults.push({ product: p, kind: "near" });
      if (unitsOf(p, "later") > 0 || unitsOf(p, "near") <= 0) lastResults.push({ product: p, kind: "later" });
    });
    resultsBox.innerHTML = "";
    activeIndex = -1;
    if (!list.length) {
      var li = document.createElement("li");
      li.className = "px-3 py-4 text-sm text-moss text-center";
      li.textContent = "No products found.";
      resultsBox.appendChild(li);
    }
    lastResults.forEach(function (row, idx) {
      var p = row.product, units = unitsOf(p, row.kind);
      var li = document.createElement("li");
      li.setAttribute("role", "option");
      li.dataset.index = idx;
      var out = units <= 0;
      li.className = "flex items-center gap-3 px-3 py-2 rounded-xl cursor-pointer hover:shadow-neu-inset-sm" + (out ? " opacity-50" : "");
      var img = document.createElement("img");
      img.className = "product-thumb h-9 w-9"; img.width = 36; img.height = 36; img.alt = "";
      img.src = p.image || placeholder;
      var text = document.createElement("div");
      text.className = "flex-1 min-w-0";
      var name = document.createElement("p"); name.className = "font-semibold truncate"; name.textContent = p.name;
      var meta = document.createElement("p"); meta.className = "text-xs text-moss";
      meta.textContent = (p.sku ? p.sku + " · " : "") + (out ? "Out of stock" : units + " in stock");
      text.append(name, meta);
      if (kindLabel(p, row.kind)) {
        var which = document.createElement("p");
        which.className = "text-xs font-semibold " + (row.kind === "near" ? "text-warning" : "text-moss");
        which.textContent = kindLabel(p, row.kind);
        text.appendChild(which);
      }
      var price = document.createElement("span"); price.className = "font-bold tabular-nums"; price.textContent = money(toCents(row.kind === "near" ? p.near_price : p.price));
      li.append(img, text, price);
      resultsBox.appendChild(li);
    });
    resultsBox.classList.remove("hidden");
    searchInput.setAttribute("aria-expanded", "true");
  }

  function search(term) {
    if (controller) controller.abort();
    controller = new AbortController();
    fetch(searchUrl + "?q=" + encodeURIComponent(term), {
      headers: { "X-Requested-With": "XMLHttpRequest", "Accept": "application/json" },
      credentials: "same-origin",
      signal: controller.signal,
    })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (data) { showResults(data.results || []); })
      .catch(function (err) { if (err.name !== "AbortError") notify("Couldn't search products. Check your connection and try again.", "error"); });
  }

  searchInput.addEventListener("input", function () {
    clearTimeout(timer);
    var term = searchInput.value.trim();
    if (term.length < 1) { closeResults(); return; }
    timer = setTimeout(function () { search(term); }, 200);
  });

  function pick(idx) {
    var row = lastResults[idx];
    if (!row) return;
    addProduct(row.product, row.kind);
    searchInput.value = "";
    closeResults();
    searchInput.focus();
  }

  resultsBox.addEventListener("click", function (e) {
    var li = e.target.closest("li[data-index]");
    if (li) pick(parseInt(li.dataset.index, 10));
  });

  searchInput.addEventListener("keydown", function (e) {
    var items = resultsBox.querySelectorAll("li[data-index]");
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      if (!items.length) return;
      e.preventDefault();
      activeIndex = (activeIndex + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length;
      items.forEach(function (li, i) { li.classList.toggle("shadow-neu-inset-sm", i === activeIndex); });
      items[activeIndex].scrollIntoView({ block: "nearest" });
    } else if (e.key === "Enter") {
      e.preventDefault();                       // Enter in the search box must never submit the invoice
      if (activeIndex >= 0) pick(activeIndex);
      else if (lastResults.length === 1) pick(0);
    } else if (e.key === "Escape") {
      closeResults();
    }
  });
  document.addEventListener("click", function (e) {
    if (!resultsBox.contains(e.target) && e.target !== searchInput) closeResults();
  });

  /* ---------- customer search (nobody picked = walk-in customer) ---------- */
  var customerInput = document.getElementById("customer-search");
  var customerBox = document.getElementById("customer-results");
  var customerCard = document.getElementById("customer-selected");
  var customerField = form.querySelector('input[name="customer"]');
  var customerClear = customerCard.querySelector("[data-customer-clear]");
  var customer = null;       // {id, name, phone, initials}, or null for a walk-in customer
  var customerTimer, customerController, customerResults = [], customerTerm = "", customerActive = -1;

  function setCustomer(c) {
    if (voucher && String(c ? c.id : "") !== String(customer ? customer.id : "")) {
      setVoucher(null);
      notify("The voucher was removed because the customer changed.", "warning");
    }
    customer = c;
    customerField.value = c ? c.id : "";
    customerCard.querySelector("[data-customer-initials]").textContent = c ? c.initials : "W";
    customerCard.querySelector("[data-customer-name]").textContent = c ? c.name : "Walk-in customer";
    customerCard.querySelector("[data-customer-meta]").textContent =
      c ? c.phone || "No phone number" : "Default. Search above to choose a saved customer.";
    customerClear.classList.toggle("hidden", !c);
  }

  function closeCustomers() {
    clearTimeout(customerTimer);
    if (customerController) customerController.abort();
    customerBox.classList.add("hidden");
    customerBox.innerHTML = "";
    customerResults = [];
    customerTerm = "";
    customerActive = -1;
    customerInput.setAttribute("aria-expanded", "false");
    customerInput.removeAttribute("aria-activedescendant");
  }

  function showCustomers(list, term) {
    customerResults = list;
    customerTerm = term;
    customerActive = -1;
    customerBox.innerHTML = "";
    customerInput.removeAttribute("aria-activedescendant");
    if (!list.length) {
      var empty = document.createElement("li");
      empty.className = "px-3 py-4 text-sm text-moss text-center";
      empty.textContent = "No customers found.";
      customerBox.appendChild(empty);
    }
    list.forEach(function (c, idx) {
      var li = document.createElement("li");
      li.id = "customer-option-" + idx;
      li.setAttribute("role", "option");
      li.dataset.index = idx;
      li.className = "flex items-center gap-3 px-3 py-2 rounded-xl cursor-pointer hover:shadow-neu-inset-sm";
      var badge = document.createElement("span");
      badge.className = "avatar avatar-initials h-9 w-9 text-sm"; badge.setAttribute("aria-hidden", "true"); badge.textContent = c.initials;
      var text = document.createElement("div");
      text.className = "flex-1 min-w-0";
      var name = document.createElement("p"); name.className = "font-semibold truncate"; name.textContent = c.name;
      var phone = document.createElement("p"); phone.className = "text-xs text-moss"; phone.textContent = c.phone || "No phone number";
      text.append(name, phone);
      li.append(badge, text);
      customerBox.appendChild(li);
    });
    customerBox.classList.remove("hidden");
    customerInput.setAttribute("aria-expanded", "true");
  }

  function searchCustomers(term) {
    if (customerController) customerController.abort();
    customerController = new AbortController();
    fetch(form.dataset.customerSearchUrl + "?q=" + encodeURIComponent(term), {
      headers: { "X-Requested-With": "XMLHttpRequest", "Accept": "application/json" },
      credentials: "same-origin",
      signal: customerController.signal,
    })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (data) { showCustomers(data.results || [], term); })
      .catch(function (err) { if (err.name !== "AbortError") notify("Couldn't search customers. Check your connection and try again.", "error"); });
  }

  function pickCustomer(idx) {
    if (!customerResults[idx]) return;
    setCustomer(customerResults[idx]);
    customerInput.value = "";
    closeCustomers();
  }

  customerInput.addEventListener("input", function () {
    clearTimeout(customerTimer);
    var term = customerInput.value.trim();
    if (!term) { closeCustomers(); return; }
    customerTimer = setTimeout(function () { searchCustomers(term); }, 200);
  });

  customerInput.addEventListener("keydown", function (e) {
    var items = customerBox.querySelectorAll("li[data-index]");
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      if (!items.length) return;
      e.preventDefault();
      if (customerActive < 0) customerActive = e.key === "ArrowDown" ? 0 : items.length - 1;
      else customerActive = (customerActive + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length;
      items.forEach(function (li, i) {
        li.classList.toggle("shadow-neu-inset-sm", i === customerActive);
        li.setAttribute("aria-selected", i === customerActive ? "true" : "false");
      });
      customerInput.setAttribute("aria-activedescendant", items[customerActive].id);
      items[customerActive].scrollIntoView({ block: "nearest" });
    } else if (e.key === "Enter") {
      e.preventDefault();                       // Enter in the search box must never submit the invoice
      if (customerTerm !== customerInput.value.trim()) return;   // the list is still for the older text
      if (customerActive >= 0) pickCustomer(customerActive);
      else if (customerResults.length === 1) pickCustomer(0);
    } else if (e.key === "Escape" || e.key === "Tab") {
      closeCustomers();
    }
  });

  customerBox.addEventListener("click", function (e) {
    var li = e.target.closest("li[data-index]");
    if (li) pickCustomer(parseInt(li.dataset.index, 10));
  });
  customerClear.addEventListener("click", function () { setCustomer(null); customerInput.focus(); });
  document.addEventListener("click", function (e) {
    if (!customerBox.contains(e.target) && e.target !== customerInput) closeCustomers();
  });

  // Start from what the server sent: walk-in, or the picked customer after a validation error.
  setCustomer(customerCard.dataset.id ? {
    id: customerCard.dataset.id, name: customerCard.dataset.name,
    phone: customerCard.dataset.phone, initials: customerCard.dataset.initials,
  } : null);

  /* ---------- voucher (the button is only on the manager's page) ---------- */
  function setVoucher(v) {
    voucher = v;
    voucherField.value = v ? v.id : "";
    voucherCard.classList.toggle("hidden", !v);
    voucherCard.querySelector("[data-voucher-name]").textContent = v ? v.name : "";
    voucherCard.querySelector("[data-voucher-percent]").textContent = v ? v.percent + "% off" : "";
    render();
  }

  function showVouchers(list) {
    var box = document.getElementById("voucher-options");
    box.innerHTML = "";
    if (!list.length) {
      var empty = document.createElement("p");
      empty.className = "text-sm text-moss text-center";
      empty.textContent = "No vouchers available.";
      box.appendChild(empty);
    }
    list.forEach(function (v) {
      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "neu-btn w-full" + (v.used_on ? " opacity-50" : "");
      btn.disabled = !!v.used_on;
      var text = document.createElement("span"); text.className = "flex-1 min-w-0 text-left";
      var name = document.createElement("span"); name.className = "block font-semibold truncate"; name.textContent = v.name;
      text.appendChild(name);
      if (v.used_on) {
        var used = document.createElement("span"); used.className = "block text-xs text-moss";
        used.textContent = "Already used on " + v.used_on;
        text.appendChild(used);
      }
      var percent = document.createElement("span"); percent.className = "badge-ok"; percent.textContent = v.percent + "% off";
      btn.append(text, percent);
      btn.addEventListener("click", function () { setVoucher(v); voucherDialog.close(); });
      box.appendChild(btn);
    });
    document.getElementById("voucher-customer").textContent = customer.name;
    if (!voucherDialog.open) voucherDialog.showModal();
  }

  if (voucherField) {
    voucherOpen.addEventListener("click", function () {
      if (!customer) {
        notify("Choose a saved customer first. Walk-in customers can't use vouchers.", "warning");
        customerInput.focus();
        return;
      }
      var forId = String(customer.id);
      voucherOpen.disabled = true;
      fetch(form.dataset.voucherUrl.replace("/0/", "/" + forId + "/"), {
        headers: { "X-Requested-With": "XMLHttpRequest", "Accept": "application/json" },
        credentials: "same-origin",
      })
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
        .then(function (data) { if (customer && String(customer.id) === forId) showVouchers(data.results || []); })
        .catch(function () { notify("Couldn't load the vouchers. Check your connection and try again.", "error"); })
        .then(function () { voucherOpen.disabled = false; });
    });
    voucherCard.querySelector("[data-voucher-clear]").addEventListener("click", function () { setVoucher(null); voucherOpen.focus(); });
  }

  /* ---------- submit ---------- */
  form.addEventListener("submit", function (e) {
    sync();
    customerField.value = customer ? customer.id : "";   // always send exactly what the screen shows
    if (voucherField) voucherField.value = voucher ? voucher.id : "";
    if (customerInput.value.trim()) {                    // typed a name but never picked it from the list
      e.preventDefault();
      notify("Pick the customer from the list, or clear the customer search.", "warning");
      customerInput.focus();
      return;
    }
    if (cart.size === 0) { e.preventDefault(); notify("Add at least one product to the invoice.", "error"); return; }
    if (discountInput && discountInput.classList.contains("is-invalid")) {
      e.preventDefault(); notify("The discount can't be more than the subtotal.", "error");
    }
  });

  function notify(text, type) { if (window.showToast) window.showToast(text, type); }

  /* ---------- restore the cart after a server-side validation error ---------- */
  try {
    var saved = JSON.parse(hidden.value || "[]");
    saved.forEach(function (i) {
      i.id = i.product_id;
      i.name = i.name || "Product #" + i.product_id;
      var item = makeItem(i, i.kind === "near" ? "near" : "later", parseInt(i.quantity, 10) || 1);
      cart.set(item.key, item);
    });
  } catch (err) { /* ignore broken data, start with an empty cart */ }
  if (voucherField) {        // keep the picked voucher after a validation error
    var v = voucherCard.dataset;
    setVoucher(v.id ? { id: v.id, name: v.name, percent: parseInt(v.percent, 10) } : null);
  }
  render();
})();
