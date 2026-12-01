(function () {
  const drawer = document.getElementById("cart-drawer");
  const backdrop = document.getElementById("drawer-backdrop");
  const drawerBody = document.getElementById("drawer-body");
  const drawerFoot = document.getElementById("drawer-foot");
  const cartCountBadge = document.getElementById("nav-cart-count");
  const toastEl = document.getElementById("store-toast");

  let toastTimer = null;

  function showToast(msg) {
    if (!toastEl) return;
    toastEl.textContent = msg;
    toastEl.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toastEl.classList.remove("show"), 2600);
  }

  function formatINR(num) {
    return "₹" + Number(num || 0).toLocaleString("en-IN");
  }

  function updateBadge(count) {
    if (cartCountBadge) {
      cartCountBadge.textContent = String(count || 0);
    }
  }

  function openDrawer() {
    if (!drawer || !backdrop) return;
    drawer.classList.add("open");
    backdrop.classList.add("open");
    refreshDrawer();
  }

  function closeDrawer() {
    if (!drawer || !backdrop) return;
    drawer.classList.remove("open");
    backdrop.classList.remove("open");
  }

  function renderDrawer(state) {
    updateBadge(state.item_count);
    if (!drawerBody || !drawerFoot) return;

    if (!state.items || state.items.length === 0) {
      drawerBody.innerHTML =
        '<div style="text-align:center;padding:48px 12px;color:#64748b;">' +
        '<p style="font-weight:700;color:#0f172a;margin:0 0 6px;">Your cart is empty</p>' +
        '<p style="font-size:0.86rem;margin:0 0 18px;">Try the ₹1 Live UPI Test Pass or add any demo product.</p>' +
        '<a href="/#catalog" class="btn btn-primary btn-sm" onclick="window.PayLoomStore.closeDrawer()">Browse Products</a>' +
        "</div>";
      drawerFoot.innerHTML = "";
      return;
    }

    drawerBody.innerHTML = state.items
      .map(
        (item) =>
          '<div class="drawer-item">' +
          '<img src="' +
          item.image_url +
          '" alt="' +
          item.name +
          '">' +
          '<div style="flex:1;min-width:0;">' +
          '<div style="font-weight:700;font-size:0.9rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">' +
          item.name +
          "</div>" +
          '<div style="font-size:0.82rem;color:#64748b;margin:2px 0 8px;">' +
          formatINR(item.price) +
          " each</div>" +
          '<div style="display:flex;align-items:center;justify-content:space-between;">' +
          '<div class="qty-box">' +
          '<button type="button" onclick="window.PayLoomStore.updateQty(' +
          item.product_id +
          "," +
          (item.quantity - 1) +
          ')">−</button>' +
          "<span>" +
          item.quantity +
          "</span>" +
          '<button type="button" onclick="window.PayLoomStore.updateQty(' +
          item.product_id +
          "," +
          (item.quantity + 1) +
          ')">+</button>' +
          "</div>" +
          '<strong style="font-size:0.92rem;">' +
          formatINR(item.line_total) +
          "</strong>" +
          "</div></div></div>"
      )
      .join("");

    drawerFoot.innerHTML =
      '<div class="summary-row"><span>Subtotal</span><strong>' +
      formatINR(state.subtotal) +
      "</strong></div>" +
      (state.discount > 0
        ? '<div class="summary-row" style="color:#16a34a;"><span>Discount (' +
          state.coupon_code +
          ")</span><strong>−" +
          formatINR(state.discount) +
          "</strong></div>"
        : "") +
      '<div class="summary-row"><span>Shipping</span><strong>' +
      (state.shipping === 0 ? "FREE" : formatINR(state.shipping)) +
      "</strong></div>" +
      '<div class="summary-row total"><span>Total</span><span>' +
      formatINR(state.total) +
      "</span></div>" +
      '<div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:12px;">' +
      '<a href="/cart" class="btn btn-outline btn-sm">View Cart</a>' +
      '<a href="/checkout" class="btn btn-primary btn-sm">Checkout →</a>' +
      "</div>";
  }

  async function refreshDrawer() {
    try {
      const r = await fetch("/api/cart");
      if (!r.ok) return;
      const state = await r.json();
      renderDrawer(state);
    } catch (e) {
      console.error("Failed to load cart:", e);
    }
  }

  async function addToCart(productId, quantity, openAfter) {
    try {
      const r = await fetch("/api/cart/add", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ product_id: productId, quantity: quantity || 1 }),
      });
      const data = await r.json();
      if (!r.ok) {
        showToast(data.error || "Could not add to cart.");
        return;
      }
      renderDrawer(data);
      showToast(data.message || "Added to cart");
      if (openAfter) openDrawer();
    } catch (e) {
      showToast("Network error adding to cart.");
    }
  }

  async function updateQty(productId, quantity) {
    try {
      const r = await fetch("/api/cart/update", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ product_id: productId, quantity: quantity }),
      });
      const data = await r.json();
      if (!r.ok) return;
      renderDrawer(data);
      if (window.location.pathname === "/cart") {
        window.location.reload();
      }
    } catch (e) {
      showToast("Could not update quantity.");
    }
  }

  async function applyCoupon(code) {
    try {
      const r = await fetch("/api/cart/coupon", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code: code || "" }),
      });
      const data = await r.json();
      if (!r.ok) {
        showToast(data.error || "Coupon could not be applied.");
        return false;
      }
      showToast(data.message || "Coupon updated.");
      window.location.reload();
      return true;
    } catch (e) {
      showToast("Error applying coupon.");
      return false;
    }
  }

  // Core PayLoom UPI Checkout Launcher (used for Quick Buy & Full Checkout)
  async function launchPayLoomCheckout(options) {
    const opts = options || {};
    const triggerBtn = opts.button || null;
    const msgEl = opts.messageEl || null;
    const origText = triggerBtn ? triggerBtn.textContent : "";

    if (triggerBtn) {
      triggerBtn.disabled = true;
      triggerBtn.textContent = "Opening PayLoom...";
    }
    if (msgEl) msgEl.textContent = "";

    try {
      if (typeof PaymentGateway === "undefined") {
        throw new Error("PayLoom SDK failed to load. Check your internet connection and refresh.");
      }

      const response = await fetch("/api/checkout", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(opts.payload || {}),
      });

      const config = await response.json();
      if (!response.ok) {
        throw new Error(config.error || "Could not create checkout order.");
      }

      let completed = false;

      PaymentGateway.pay({
        apiKey: config.apiKey,
        amount: Number(config.amount),
        title: config.title,
        orderId: config.orderId,
        customerName: config.customerName || undefined,
        customerPhone: config.customerPhone || undefined,
        shippingAddress: config.shippingAddress || undefined,

        onPaid: function (data) {
          if (completed) return;
          completed = true;

          const completePayload = Object.assign({}, data || {}, {
            order_id: (data && data.order_id) || config.orderId,
          });

          fetch("/api/payloom/complete", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            keepalive: true,
            body: JSON.stringify(completePayload),
          })
            .then(function (r) {
              return r.ok ? r.json() : null;
            })
            .then(function (saved) {
              if (!data || !data.redirect_url) {
                const target =
                  (saved && saved.redirect_to) ||
                  "/p/success?order_id=" +
                    encodeURIComponent(completePayload.order_id || "") +
                    "&ref=" +
                    encodeURIComponent(completePayload.reference_code || "");
                setTimeout(function () {
                  window.location.href = target;
                }, 1200);
              }
            })
            .catch(function (err) {
              console.error("Receipt save failed:", err);
            });
        },

        onStay: function () {
          if (msgEl) {
            msgEl.textContent = "Checkout closed. Click Pay whenever you're ready.";
          }
        },

        onCancel: function (info) {
          if (!info || !info.cancel_url) {
            window.location.href =
              "/p/failed?order_id=" + encodeURIComponent(config.orderId || "");
          }
        },
      });
    } catch (error) {
      const errMsg = error.message || "Checkout failed.";
      if (msgEl) msgEl.textContent = errMsg;
      showToast(errMsg);
    } finally {
      if (triggerBtn) {
        triggerBtn.disabled = false;
        triggerBtn.textContent = origText;
      }
    }
  }

  function copyText(text, label) {
    if (!navigator.clipboard) {
      showToast("Copy: " + text);
      return;
    }
    navigator.clipboard.writeText(text).then(() => {
      showToast((label || "Copied") + " copied to clipboard");
    });
  }

  // Bind global triggers
  const openBtn = document.getElementById("open-cart-btn");
  const closeBtn = document.getElementById("close-cart-btn");
  if (openBtn) openBtn.addEventListener("click", openDrawer);
  if (closeBtn) closeBtn.addEventListener("click", closeDrawer);
  if (backdrop) backdrop.addEventListener("click", closeDrawer);

  document.addEventListener("click", function (e) {
    const addBtn = e.target.closest("[data-add-cart]");
    if (addBtn) {
      e.preventDefault();
      const pid = Number(addBtn.getAttribute("data-add-cart"));
      const qtyInput = document.getElementById("pdp-qty");
      const qty = qtyInput ? Number(qtyInput.value || 1) : 1;
      addToCart(pid, qty, true);
      return;
    }

    const buyBtn = e.target.closest("[data-quick-buy]");
    if (buyBtn) {
      e.preventDefault();
      const pid = Number(buyBtn.getAttribute("data-quick-buy"));
      const qtyInput = document.getElementById("pdp-qty");
      const qty = qtyInput ? Number(qtyInput.value || 1) : 1;
      launchPayLoomCheckout({
        button: buyBtn,
        payload: { product_id: pid, quantity: qty },
      });
    }
  });

  // Dedicated checkout form handler
  const checkoutForm = document.getElementById("checkout-form");
  if (checkoutForm) {
    checkoutForm.addEventListener("submit", function (e) {
      e.preventDefault();
      const payBtn = document.getElementById("checkout-pay-btn");
      const msgEl = document.getElementById("checkout-message");
      const fd = new FormData(checkoutForm);
      launchPayLoomCheckout({
        button: payBtn,
        messageEl: msgEl,
        payload: {
          customerName: fd.get("customer_name") || "",
          customerEmail: fd.get("customer_email") || "",
          customerPhone: fd.get("customer_phone") || "",
          shippingAddress: fd.get("shipping_address") || "",
          city: fd.get("city") || "",
          pincode: fd.get("pincode") || "",
        },
      });
    });
  }

  window.PayLoomStore = {
    openDrawer,
    closeDrawer,
    addToCart,
    updateQty,
    applyCoupon,
    launchPayLoomCheckout,
    copyText,
    showToast,
  };
})();
