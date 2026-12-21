/**
 * invoice-builder.js — the "New invoice" screen (billing/invoice_create.html).
 *
 *  1. Search products as you type (GET data-search-url?q=...)
 *  2. Add items to the cart, change quantity (never more than in stock), remove items
 *  3. Live subtotal / discount / total (numbers count to their new value and flash briefly)
 *  4. Before submitting, writes the cart to the hidden field "items_json":
 *        [{"product_id": 3, "quantity": 2, "name": "...", "price": "12.50", "stock": 10, "image": "..."}]
 *     The server must ONLY trust product_id + quantity, then re-read prices and stock from the database.
 *
 * Expected JSON from the search URL:
 *   {"results": [{"id": 3, "name": "Rice 5kg", "sku": "RC-5", "price": "12.50", "stock": 10, "image": "https://..."}]}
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

  if (!hidden) {                    // keep working even if the form forgot the hidden field
    hidden = document.createElement("input");
    hidden.type = "hidden"; hidden.name = "items_json";
    form.appendChild(hidden);
  }

  /** cart: product_id -> {id, name, price (cents), stock, image, qty} */
  var cart = new Map();

  /* ---------- money helpers (work in cents to avoid floating point errors) ---------- */
  function toCents(v) { return Math.round((parseFloat(v) || 0) * 100); }
  function money(cents) { return currency + (cents / 100).toFixed(2); }

  /* ---------- animation helpers ---------- */
  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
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
  var nodes = new Map();     // product_id -> <li> already on screen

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
        node.dataset.id = item.id;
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
      if (changed) { replay(qty, "qty-pop"); replay(total, "value-flash"); }
      subtotal += item.price * item.qty;
      units += item.qty;
    });

    var discount = Math.min(Math.max(toCents(discountInput ? discountInput.value : 0), 0), subtotal);
    animateMoney("summary-subtotal", subtotal, "");
    animateMoney("summary-discount", discount, "−");
    animateMoney("summary-total", subtotal - discount, "");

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
      payload.push({ product_id: i.id, quantity: i.qty, name: i.name, price: (i.price / 100).toFixed(2), stock: i.stock, image: i.image || "" });
    });
    hidden.value = JSON.stringify(payload);
  }

  /* ---------- cart actions ---------- */
  function addProduct(p) {
    var stock = parseInt(p.stock, 10) || 0;
    if (stock <= 0) { notify(p.name + " is out of stock.", "warning"); return; }
    var existing = cart.get(String(p.id));
    if (existing) {
      if (existing.qty >= existing.stock) { notify("Only " + existing.stock + " of " + existing.name + " in stock.", "warning"); return; }
      existing.qty += 1;
    } else {
      cart.set(String(p.id), { id: p.id, name: p.name, price: toCents(p.price), stock: stock, image: p.image, qty: 1 });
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

  cartList.addEventListener("click", function (e) {
    var row = e.target.closest("[data-cart-item]");
    if (!row) return;
    var id = row.dataset.id, item = cart.get(id);
    if (e.target.closest("[data-qty-inc]")) setQty(id, item.qty + 1);
    else if (e.target.closest("[data-qty-dec]")) { if (item.qty > 1) setQty(id, item.qty - 1); }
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

  function closeResults() { resultsBox.classList.add("hidden"); resultsBox.innerHTML = ""; activeIndex = -1; searchInput.setAttribute("aria-expanded", "false"); }

  function showResults(list) {
    lastResults = list;
    resultsBox.innerHTML = "";
    activeIndex = -1;
    if (!list.length) {
      var li = document.createElement("li");
      li.className = "px-3 py-4 text-sm text-moss text-center";
      li.textContent = "No products found.";
      resultsBox.appendChild(li);
    }
    list.forEach(function (p, idx) {
      var li = document.createElement("li");
      li.setAttribute("role", "option");
      li.dataset.index = idx;
      var out = (parseInt(p.stock, 10) || 0) <= 0;
      li.className = "flex items-center gap-3 px-3 py-2 rounded-xl cursor-pointer hover:shadow-neu-inset-sm" + (out ? " opacity-50" : "");
      var img = document.createElement("img");
      img.className = "product-thumb h-9 w-9"; img.width = 36; img.height = 36; img.alt = "";
      img.src = p.image || placeholder;
      var text = document.createElement("div");
      text.className = "flex-1 min-w-0";
      var name = document.createElement("p"); name.className = "font-semibold truncate"; name.textContent = p.name;
      var meta = document.createElement("p"); meta.className = "text-xs text-moss";
      meta.textContent = (p.sku ? p.sku + " · " : "") + (out ? "Out of stock" : p.stock + " in stock");
      text.append(name, meta);
      var price = document.createElement("span"); price.className = "font-bold tabular-nums"; price.textContent = money(toCents(p.price));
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
    var p = lastResults[idx];
    if (!p) return;
    addProduct(p);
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

  /* ---------- submit ---------- */
  form.addEventListener("submit", function (e) {
    sync();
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
      cart.set(String(i.product_id), {
        id: i.product_id, name: i.name || "Product #" + i.product_id, price: toCents(i.price),
        stock: parseInt(i.stock, 10) || i.quantity, image: i.image, qty: parseInt(i.quantity, 10) || 1,
      });
    });
  } catch (err) { /* ignore broken data, start with an empty cart */ }
  render();
})();
