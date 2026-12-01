(function () {
  const buyButton = document.getElementById("buy-now");
  const message = document.getElementById("checkout-message");

  if (!buyButton) return;

  buyButton.addEventListener("click", async () => {
    buyButton.disabled = true;
    buyButton.textContent = "Loading...";
    if (message) message.textContent = "";

    try {
      if (typeof PaymentGateway === "undefined") {
        throw new Error("PayLoom SDK failed to load. Please refresh and try again.");
      }

      const response = await fetch("/api/checkout", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      });

      const config = await response.json();
      if (!response.ok) {
        throw new Error(config.error || "Could not start checkout.");
      }

      let completed = false;

      PaymentGateway.pay({
        apiKey: config.apiKey,
        amount: Number(config.amount),
        title: config.title,
        orderId: config.orderId,
        customerName: config.customerName || undefined,

        onPaid: function (data) {
          if (completed) return;
          completed = true;

          const payload = Object.assign({}, data || {}, {
            order_id: (data && data.order_id) || config.orderId,
          });

          fetch("/api/payloom/complete", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            keepalive: true,
            body: JSON.stringify(payload),
          })
            .then(function (r) {
              return r.ok ? r.json() : null;
            })
            .then(function (saved) {
              // If PayLoom gateway has no Success Redirect URL set, redirect cleanly to /p/success
              if (!data || !data.redirect_url) {
                const target =
                  (saved && saved.redirect_to) ||
                  "/p/success?order_id=" +
                    encodeURIComponent(payload.order_id || "") +
                    "&ref=" +
                    encodeURIComponent(payload.reference_code || "");
                setTimeout(function () {
                  window.location.href = target;
                }, 1500);
              }
            })
            .catch(function (err) {
              console.error("Receipt capture failed:", err);
            });
        },

        onStay: function () {
          if (message) {
            message.textContent = "Checkout closed. Click Buy Now whenever you're ready.";
          }
        },

        onCancel: function (info) {
          if (message) {
            message.textContent = "Checkout cancelled.";
          }
          // Fallback redirect to /p/failed if Cancel Redirect URL isn't set on the gateway
          if (!info || !info.cancel_url) {
            window.location.href = "/p/failed";
          }
        },
      });
    } catch (error) {
      if (message) {
        message.textContent = error.message || "Checkout failed.";
      }
    } finally {
      buyButton.disabled = false;
      buyButton.textContent = "Buy Now";
    }
  });
})();
