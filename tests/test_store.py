import hashlib
import hmac
import json
import os
import tempfile
import unittest
from pathlib import Path

# Point test suite to an isolated temporary SQLite database before importing app
_tmp_dir = tempfile.TemporaryDirectory()
os.environ.setdefault("PAYLOOM_PUBLIC_KEY", "pk_test_demo_123456")
os.environ.setdefault("PAYLOOM_SIGNING_KEY", "whsec_test_secret_123456")
os.environ.setdefault("ADMIN_PASSWORD", "admin123")

import app as store_app  # noqa: E402


class PayLoomStoreTestCase(unittest.TestCase):
    def setUp(self):
        self.db_file = Path(_tmp_dir.name) / f"test_{self._testMethodName}.db"
        store_app.DB_PATH = self.db_file
        store_app.PAYLOOM_PUBLIC_KEY = "pk_test_demo_123456"
        store_app.PAYLOOM_SIGNING_KEY = "whsec_test_secret_123456"
        store_app.LIVE_MODE = False
        store_app.init_db()
        store_app.app.config["TESTING"] = True
        self.client = store_app.app.test_client()

    def _sign(self, payload_bytes):
        digest = hmac.new(
            store_app.PAYLOOM_SIGNING_KEY.encode("utf-8"),
            payload_bytes,
            hashlib.sha256,
        ).hexdigest()
        return f"sha256={digest}"

    def test_storefront_and_product_pages(self):
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"PayLoom", res.data)
        self.assertIn(b"Pulse Studio ANC Headphones", res.data)

        pdp = self.client.get("/product/pulse-anc-headphones")
        self.assertEqual(pdp.status_code, 200)
        self.assertIn(b"42dB Hybrid Active Noise Cancellation", pdp.data)

        api_res = self.client.get("/api/products?category=Audio")
        self.assertEqual(api_res.status_code, 200)
        prods = api_res.get_json()["products"]
        self.assertGreaterEqual(len(prods), 2)

    def test_cart_coupons_checkout_and_onpaid_flow(self):
        # Add headphones (₹4,999) to cart
        prods = self.client.get("/api/products").get_json()["products"]
        headphones = next(p for p in prods if p["slug"] == "pulse-anc-headphones")
        initial_stock = headphones["stock"]

        add_res = self.client.post(
            "/api/cart/add",
            json={"product_id": headphones["id"], "quantity": 1},
        )
        self.assertEqual(add_res.status_code, 200)
        self.assertEqual(add_res.get_json()["subtotal"], 4999)

        # Apply PAYLOOM10 (10% off -> ₹500 off)
        coup_res = self.client.post("/api/cart/coupon", json={"code": "PAYLOOM10"})
        self.assertEqual(coup_res.status_code, 200)
        cart_state = coup_res.get_json()
        self.assertEqual(cart_state["discount"], 500)
        self.assertEqual(cart_state["total"], 4499)

        # Create checkout order
        chk = self.client.post(
            "/api/checkout",
            json={
                "customerName": "Suman M",
                "customerEmail": "suman@example.com",
                "customerPhone": "9876543210",
                "shippingAddress": "12 MG Road",
                "city": "Bengaluru",
                "pincode": "560001",
            },
        )
        self.assertEqual(chk.status_code, 200)
        cfg = chk.get_json()
        self.assertEqual(cfg["amount"], 4499)
        order_id = cfg["orderId"]

        # Simulate PayLoom onPaid callback
        complete = self.client.post(
            "/api/payloom/complete",
            json={
                "order_id": order_id,
                "reference_code": "PLM-TEST-998877",
                "amount": 4499,
                "review_status": "approved",
                "reconciliation_status": "SUCCESS",
                "utr": "432198765432",
                "matched_payer": "SUMAN M",
                "matched_source": "PhonePe",
            },
        )
        self.assertEqual(complete.status_code, 200)
        self.assertTrue(complete.get_json()["approved"])

        # Cart should be cleared after approved cart checkout
        self.assertEqual(self.client.get("/api/cart").get_json()["item_count"], 0)

        # Stock should be deducted once
        updated = next(
            p for p in self.client.get("/api/products").get_json()["products"]
            if p["id"] == headphones["id"]
        )
        self.assertEqual(updated["stock"], initial_stock - 1)

        # Success page renders verified UTR & sender even without session cookie
        fresh_client = store_app.app.test_client()
        succ = fresh_client.get(f"/p/success?order_id={order_id}&ref=PLM-TEST-998877")
        self.assertEqual(succ.status_code, 200)
        self.assertIn(b"432198765432", succ.data)
        self.assertIn(b"SUMAN M", succ.data)
        self.assertIn(b"PhonePe", succ.data)

        # Order tracker finds the order by UTR
        track = fresh_client.get("/orders?q=432198765432")
        self.assertEqual(track.status_code, 200)
        self.assertIn(order_id.encode(), track.data)

    def test_quick_buy_and_signed_webhook(self):
        # Quick buy ₹1 Live Test Pass
        chk = self.client.post("/api/checkout", json={"slug": "payloom-live-test-pass"})
        self.assertEqual(chk.status_code, 200)
        order_id = chk.get_json()["orderId"]
        self.assertEqual(chk.get_json()["amount"], 1)

        # Test ping webhook with valid signature
        ping_bytes = json.dumps({"event": "webhook.test_ping"}).encode("utf-8")
        ping_res = self.client.post(
            "/webhook/payloom",
            data=ping_bytes,
            headers={
                "Content-Type": "application/json",
                "X-PayLoom-Signature": self._sign(ping_bytes),
            },
        )
        self.assertEqual(ping_res.status_code, 200)

        # Reject invalid signature
        bad_res = self.client.post(
            "/webhook/payloom",
            data=ping_bytes,
            headers={
                "Content-Type": "application/json",
                "X-PayLoom-Signature": "sha256=invalid",
            },
        )
        self.assertEqual(bad_res.status_code, 401)

        # Valid payment.approved webhook approves order
        pay_bytes = json.dumps({
            "event": "payment.approved",
            "order_id": order_id,
            "reference_code": "PLM-HOOK-1122",
            "amount": 1,
            "utr": "556677889900",
            "matched_payer": "TEST USER",
            "matched_source": "GPay",
        }).encode("utf-8")
        hook_res = self.client.post(
            "/webhook/payloom",
            data=pay_bytes,
            headers={
                "Content-Type": "application/json",
                "X-PayLoom-Signature": self._sign(pay_bytes),
            },
        )
        self.assertEqual(hook_res.status_code, 200)

        succ = self.client.get(f"/p/success?order_id={order_id}")
        self.assertEqual(succ.status_code, 200)
        self.assertIn(b"556677889900", succ.data)
        self.assertIn(b"TEST USER", succ.data)

    def test_failed_page_and_admin_dashboard(self):
        fail_res = self.client.get("/p/failed?order_id=ORD-CANCELLED1")
        self.assertEqual(fail_res.status_code, 200)
        self.assertIn(b"ORD-CANCELLED1", fail_res.data)

        # Admin redirects to login when unauthenticated
        unauth = self.client.get("/admin")
        self.assertEqual(unauth.status_code, 302)

        # Login to admin
        login = self.client.post(
            "/admin/login",
            data={"password": "admin123"},
            follow_redirects=True,
        )
        self.assertEqual(login.status_code, 200)
        self.assertIn(b"Merchant Admin Dashboard", login.data)

        # Create a new product from admin
        create_prod = self.client.post(
            "/admin/products",
            data={
                "name": "USB-C Studio Hub",
                "category": "Accessories",
                "price": "1299",
                "compare_at_price": "1799",
                "stock": "15",
            },
            follow_redirects=True,
        )
        self.assertEqual(create_prod.status_code, 200)
        self.assertIn(b"USB-C Studio Hub", create_prod.data)

        # Setup tab renders copyable URLs
        setup = self.client.get("/admin?tab=setup")
        self.assertEqual(setup.status_code, 200)
        self.assertIn(b"/p/success", setup.data)
        self.assertIn(b"/webhook/payloom", setup.data)


if __name__ == "__main__":
    unittest.main()
