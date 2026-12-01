import os
import re
import hmac
import hashlib
import uuid
import sqlite3
import json
from functools import wraps
from pathlib import Path
from decimal import Decimal, InvalidOperation
from contextlib import contextmanager

from dotenv import load_dotenv
from flask import (
    Flask,
    request,
    jsonify,
    render_template,
    session,
    abort,
    make_response,
    redirect,
    url_for,
    flash,
)

# ==========================================
# CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY") or os.urandom(32).hex()

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=(os.getenv("STORE_HTTPS", "false").lower() == "true"),
    MAX_CONTENT_LENGTH=256 * 1024,
)

STORE_NAME = os.getenv("STORE_NAME", "PayLoom Store").strip() or "PayLoom Store"
PAYLOOM_PUBLIC_KEY = os.getenv("PAYLOOM_PUBLIC_KEY", "").strip()
PAYLOOM_SIGNING_KEY = os.getenv("PAYLOOM_SIGNING_KEY", "").strip()
PAYLOOM_SDK_URL = os.getenv(
    "PAYLOOM_SDK_URL",
    "https://payloom.pythonanywhere.com/payment.js",
).strip()
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123").strip() or "admin123"

LIVE_MODE = PAYLOOM_PUBLIC_KEY.startswith("pk_live_")
FREE_SHIPPING_THRESHOLD = 999
STANDARD_SHIPPING_FEE = 79

DB_PATH = BASE_DIR / "orders.db"

# ==========================================
# DEMO CATALOG & COUPONS (AUTO-SEEDED)
# ==========================================

SEED_PRODUCTS = [
    {
        "slug": "payloom-live-test-pass",
        "name": "PayLoom ₹1 Live UPI Test Pass",
        "tagline": "Instant ₹1 checkout item to test live PayLoom UPI & auto-UTR capture",
        "description": (
            "Designed for developers and merchants testing PayLoom integration. "
            "Complete a real ₹1 UPI payment using GPay, PhonePe, or Paytm to see instant "
            "UTR verification, sender capture, webhook logging, and automatic receipt redirection."
        ),
        "category": "Live Test",
        "price": 1,
        "compare_at_price": 1,
        "image_url": "/static/images/products/payloom-live-test-pass.svg",
        "badge": "₹1 Live Test",
        "rating": 5.0,
        "review_count": 412,
        "stock": 9999,
        "specs": [
            "Zero shipping fee",
            "Works with Live & Test PayLoom API keys",
            "Auto-captures UTR, Payer Name & UPI App",
            "Instant printable receipt on /p/success",
        ],
        "is_featured": 1,
    },
    {
        "slug": "pulse-anc-headphones",
        "name": "Pulse Studio ANC Headphones",
        "tagline": "42dB Hybrid Active Noise Cancellation · 50-Hour Battery",
        "description": (
            "Engineered with custom 40mm titanium drivers, plush memory-foam earcups, "
            "and multi-point Bluetooth 5.4. Switch effortlessly between deep focus ANC "
            "and crystal-clear transparency mode."
        ),
        "category": "Audio",
        "price": 4999,
        "compare_at_price": 6499,
        "image_url": "/static/images/products/pulse-anc-headphones.svg",
        "badge": "Bestseller",
        "rating": 4.9,
        "review_count": 238,
        "stock": 42,
        "specs": [
            "40mm Titanium Dynamic Drivers",
            "42dB Hybrid Active Noise Cancellation",
            "50 hrs playback · 10-min USB-C fast charge",
            "Dual-device Bluetooth 5.4 + 3.5mm AUX",
        ],
        "is_featured": 1,
    },
    {
        "slug": "aero-mechanical-keyboard",
        "name": "Aero 75% Mechanical Keyboard",
        "tagline": "CNC Aluminum Body · Hot-Swappable Tactile Switches · Tri-Mode",
        "description": (
            "A compact 75% wireless mechanical keyboard built for developers and creators. "
            "Features gasket-mount acoustics, PBT double-shot keycaps, a machined rotary volume knob, "
            "and instant switching across Mac, Windows, and iPad."
        ),
        "category": "Workstation",
        "price": 3499,
        "compare_at_price": 4299,
        "image_url": "/static/images/products/aero-mechanical-keyboard.svg",
        "badge": "New",
        "rating": 4.8,
        "review_count": 164,
        "stock": 35,
        "specs": [
            "75% compact layout with CNC aluminum knob",
            "Hot-swappable 5-pin tactile switches",
            "Tri-mode: 2.4GHz, Bluetooth 5.3 & USB-C",
            "4000mAh battery · Mac & Windows keycaps included",
        ],
        "is_featured": 1,
    },
    {
        "slug": "chrono-smart-watch",
        "name": "Chrono S2 Titanium Smartwatch",
        "tagline": "1.96\" AMOLED 60Hz · Dual-Band GPS · 14-Day Battery",
        "description": (
            "Crafted with an aerospace titanium bezel and sapphire-coated glass. "
            "Tracks continuous heart rate, SpO2, sleep stages, and 120+ workout modes "
            "with 5ATM water resistance."
        ),
        "category": "Wearables",
        "price": 5999,
        "compare_at_price": 7499,
        "image_url": "/static/images/products/chrono-smart-watch.svg",
        "badge": "Top Rated",
        "rating": 4.9,
        "review_count": 191,
        "stock": 28,
        "specs": [
            "1.96\" Always-On AMOLED Display (1000 nits)",
            "Dual-band L1+L5 GPS & 5ATM waterproofing",
            "14-day typical battery life",
            "Bluetooth calling & instant UPI QR display",
        ],
        "is_featured": 1,
    },
    {
        "slug": "nova-gan-charger",
        "name": "Nova 100W GaN Fast Charger",
        "tagline": "4-Port USB-C PD 3.1 · Powers Laptop, Phone & Earbuds Together",
        "description": (
            "Replace three bulky bricks with one pocket-sized 100W Gallium Nitride adapter. "
            "Intelligent power distribution charges a MacBook Pro at full speed while topping up "
            "your smartphone simultaneously."
        ),
        "category": "Accessories",
        "price": 2199,
        "compare_at_price": 2799,
        "image_url": "/static/images/products/nova-gan-charger.svg",
        "badge": "Popular",
        "rating": 4.8,
        "review_count": 310,
        "stock": 85,
        "specs": [
            "100W Max Output (3x USB-C + 1x USB-A)",
            "GaN III thermal-shield architecture",
            "Indian BIS certified with surge protection",
            "Includes 2m 100W braided USB-C cable",
        ],
        "is_featured": 0,
    },
    {
        "slug": "lumina-desk-lamp",
        "name": "Lumina Halo Desk Light Bar",
        "tagline": "Asymmetric Zero-Glare Monitor Light · Wireless Rotary Dimmer",
        "description": (
            "Illuminates your keyboard and workspace evenly with zero screen reflection. "
            "Includes a weighted aluminum wireless puck to smoothly dial brightness and "
            "color temperature from 2700K warm to 6500K daylight."
        ),
        "category": "Workstation",
        "price": 1899,
        "compare_at_price": 2499,
        "image_url": "/static/images/products/lumina-desk-lamp.svg",
        "badge": "Minimal",
        "rating": 4.7,
        "review_count": 129,
        "stock": 54,
        "specs": [
            "Ra97+ high-CRI flicker-free LEDs",
            "Wireless aluminum rotary controller",
            "Fits flat & curved monitors (0.5–4cm)",
            "USB-C powered directly from monitor or hub",
        ],
        "is_featured": 0,
    },
    {
        "slug": "echo-mini-speaker",
        "name": "Echo Mini 360° Wireless Speaker",
        "tagline": "Room-Filling 20W Acoustic Driver · IP67 Waterproof · 18hr Battery",
        "description": (
            "A sculpted acoustic fabric orb delivering punchy bass and crisp 360-degree sound. "
            "Pair two units wirelessly for true stereo separation at your desk or outdoors."
        ),
        "category": "Audio",
        "price": 2799,
        "compare_at_price": 3499,
        "image_url": "/static/images/products/echo-mini-speaker.svg",
        "badge": "Trending",
        "rating": 4.8,
        "review_count": 147,
        "stock": 60,
        "specs": [
            "20W 360° neodymium acoustic driver",
            "IP67 dust & waterproof rated",
            "18-hour continuous playback",
            "Stereo pairing + ambient LED base ring",
        ],
        "is_featured": 0,
    },
    {
        "slug": "vault-mag-powerbank",
        "name": "Vault 10K MagSafe Power Bank",
        "tagline": "10,000mAh Qi2 15W Magnetic Wireless + 30W USB-C Wired",
        "description": (
            "Ultra-slim magnetic battery pack that snaps securely onto MagSafe and Qi2 phones. "
            "Soft-touch matte finish, pass-through charging, and a crisp 4-LED battery gauge."
        ),
        "category": "Accessories",
        "price": 2499,
        "compare_at_price": 2999,
        "image_url": "/static/images/products/vault-mag-powerbank.svg",
        "badge": "Travel Pick",
        "rating": 4.7,
        "review_count": 203,
        "stock": 72,
        "specs": [
            "10,000mAh high-density lithium polymer cell",
            "15W Qi2 magnetic + 30W USB-C PD fast charge",
            "Airline cabin-safe · 14mm ultra-slim profile",
            "Smart temperature control & foreign object detection",
        ],
        "is_featured": 0,
    },
]

SEED_COUPONS = [
    {
        "code": "PAYLOOM10",
        "discount_type": "percent",
        "discount_value": 10,
        "min_order": 500,
        "max_discount": 1000,
        "description": "10% off orders ₹500+ (up to ₹1,000)",
    },
    {
        "code": "WELCOME200",
        "discount_type": "flat",
        "discount_value": 200,
        "min_order": 1500,
        "max_discount": 200,
        "description": "Flat ₹200 off orders ₹1,500+",
    },
    {
        "code": "FREESHIP",
        "discount_type": "shipping",
        "discount_value": 0,
        "min_order": 0,
        "max_discount": STANDARD_SHIPPING_FEE,
        "description": "Free express shipping on any order",
    },
]

FULFILLMENT_STEPS = ["PLACED", "PROCESSING", "SHIPPED", "DELIVERED"]


# ==========================================
# DATABASE & AUTO-MIGRATION
# ==========================================

@contextmanager
def get_db():
    db = sqlite3.connect(DB_PATH, timeout=10)
    db.row_factory = sqlite3.Row
    try:
        with db:
            yield db
    finally:
        db.close()


def _ensure_columns(db, table_name, columns):
    existing = {
        row["name"]
        for row in db.execute(f"PRAGMA table_info({table_name})").fetchall()
    }
    for col_name, col_def in columns:
        if col_name not in existing:
            db.execute(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}")


def init_db():
    with get_db() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                tagline TEXT DEFAULT '',
                description TEXT DEFAULT '',
                category TEXT DEFAULT 'General',
                price INTEGER NOT NULL,
                compare_at_price INTEGER DEFAULT 0,
                image_url TEXT DEFAULT '',
                badge TEXT DEFAULT '',
                rating REAL DEFAULT 4.8,
                review_count INTEGER DEFAULT 0,
                stock INTEGER DEFAULT 50,
                specs_json TEXT DEFAULT '[]',
                is_active INTEGER DEFAULT 1,
                is_featured INTEGER DEFAULT 0,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                order_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                amount INTEGER NOT NULL,
                status TEXT DEFAULT 'PENDING',
                ref TEXT DEFAULT '',
                utr TEXT DEFAULT '',
                sender TEXT DEFAULT '',
                app TEXT DEFAULT '',
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Safely migrate existing orders table with full e-commerce columns
        _ensure_columns(
            db,
            "orders",
            [
                ("subtotal", "INTEGER DEFAULT 0"),
                ("discount_amount", "INTEGER DEFAULT 0"),
                ("shipping_amount", "INTEGER DEFAULT 0"),
                ("coupon_code", "TEXT DEFAULT ''"),
                ("fulfillment_status", "TEXT DEFAULT 'PLACED'"),
                ("customer_name", "TEXT DEFAULT ''"),
                ("customer_email", "TEXT DEFAULT ''"),
                ("customer_phone", "TEXT DEFAULT ''"),
                ("shipping_address", "TEXT DEFAULT ''"),
                ("city", "TEXT DEFAULT ''"),
                ("pincode", "TEXT DEFAULT ''"),
                ("items_json", "TEXT DEFAULT '[]'"),
                ("receipt_pdf_url", "TEXT DEFAULT ''"),
                ("verification_source", "TEXT DEFAULT ''"),
                ("stock_deducted", "INTEGER DEFAULT 0"),
                ("checkout_type", "TEXT DEFAULT 'cart'"),
                ("updated_at", "TEXT DEFAULT ''"),
            ],
        )

        db.execute("""
            CREATE TABLE IF NOT EXISTS payment_reports (
                order_id TEXT PRIMARY KEY,
                reference_code TEXT NOT NULL,
                payload TEXT NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS coupons (
                code TEXT PRIMARY KEY,
                discount_type TEXT NOT NULL,
                discount_value INTEGER NOT NULL,
                min_order INTEGER DEFAULT 0,
                max_discount INTEGER DEFAULT 0,
                description TEXT DEFAULT '',
                is_active INTEGER DEFAULT 1
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS webhook_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event TEXT DEFAULT '',
                order_id TEXT DEFAULT '',
                reference_code TEXT DEFAULT '',
                signature_valid INTEGER DEFAULT 0,
                http_status INTEGER DEFAULT 200,
                summary TEXT DEFAULT '',
                payload TEXT DEFAULT '',
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Seed demo products if catalog is empty
        prod_count = db.execute("SELECT COUNT(*) AS c FROM products").fetchone()["c"]
        if prod_count == 0:
            for item in SEED_PRODUCTS:
                db.execute(
                    """
                    INSERT INTO products (
                        slug, name, tagline, description, category,
                        price, compare_at_price, image_url, badge,
                        rating, review_count, stock, specs_json,
                        is_active, is_featured
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                    """,
                    (
                        item["slug"],
                        item["name"],
                        item["tagline"],
                        item["description"],
                        item["category"],
                        item["price"],
                        item["compare_at_price"],
                        item["image_url"],
                        item["badge"],
                        item["rating"],
                        item["review_count"],
                        item["stock"],
                        json.dumps(item["specs"]),
                        item["is_featured"],
                    ),
                )

        # Seed demo coupons if empty
        coupon_count = db.execute("SELECT COUNT(*) AS c FROM coupons").fetchone()["c"]
        if coupon_count == 0:
            for c in SEED_COUPONS:
                db.execute(
                    """
                    INSERT INTO coupons (
                        code, discount_type, discount_value, min_order,
                        max_discount, description, is_active
                    )
                    VALUES (?, ?, ?, ?, ?, ?, 1)
                    """,
                    (
                        c["code"],
                        c["discount_type"],
                        c["discount_value"],
                        c["min_order"],
                        c["max_discount"],
                        c["description"],
                    ),
                )


init_db()


# ==========================================
# HELPERS
# ==========================================

def _clean_str(value, max_len=250):
    if value is None:
        return ""
    return str(value).strip()[:max_len]


def _slugify(text):
    slug = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return slug or f"item-{uuid.uuid4().hex[:6]}"


def _serialize_product(row):
    if not row:
        return None
    try:
        specs = json.loads(row["specs_json"] or "[]")
    except Exception:
        specs = []
    compare_price = int(row["compare_at_price"] or 0)
    price = int(row["price"])
    discount_pct = 0
    if compare_price > price > 0:
        discount_pct = round(((compare_price - price) / compare_price) * 100)
    return {
        "id": row["id"],
        "slug": row["slug"],
        "name": row["name"],
        "tagline": row["tagline"],
        "description": row["description"],
        "category": row["category"],
        "price": price,
        "compare_at_price": compare_price,
        "discount_pct": discount_pct,
        "image_url": row["image_url"],
        "badge": row["badge"],
        "rating": float(row["rating"] or 4.8),
        "review_count": int(row["review_count"] or 0),
        "stock": int(row["stock"] or 0),
        "specs": specs,
        "is_active": bool(row["is_active"]),
        "is_featured": bool(row["is_featured"]),
    }


def _get_cart_raw():
    cart = session.get("cart")
    if not isinstance(cart, dict):
        return {}
    clean = {}
    for k, v in cart.items():
        try:
            qty = int(v)
            if qty > 0:
                clean[str(int(k))] = min(qty, 20)
        except (ValueError, TypeError):
            continue
    return clean


def _compute_totals(items, coupon_row=None):
    subtotal = sum(int(i["price"]) * int(i["quantity"]) for i in items)
    if not items:
        return {
            "subtotal": 0,
            "discount": 0,
            "shipping": 0,
            "total": 0,
            "coupon_code": "",
            "coupon_description": "",
            "free_shipping_gap": FREE_SHIPPING_THRESHOLD,
        }

    # Free shipping for ₹1 test pass or orders >= threshold
    only_test_pass = all(i.get("slug") == "payloom-live-test-pass" for i in items)
    shipping = 0 if (only_test_pass or subtotal >= FREE_SHIPPING_THRESHOLD) else STANDARD_SHIPPING_FEE

    discount = 0
    applied_code = ""
    applied_desc = ""

    if coupon_row and int(coupon_row["is_active"]):
        min_order = int(coupon_row["min_order"] or 0)
        if subtotal >= min_order:
            ctype = coupon_row["discount_type"]
            cval = int(coupon_row["discount_value"] or 0)
            cmax = int(coupon_row["max_discount"] or 0)
            if ctype == "percent":
                discount = round((subtotal * cval) / 100)
                if cmax > 0:
                    discount = min(discount, cmax)
            elif ctype == "flat":
                discount = min(cval, max(subtotal - 1, 0))
            elif ctype == "shipping":
                shipping = 0
            applied_code = coupon_row["code"]
            applied_desc = coupon_row["description"]

    total = max(1, subtotal - discount + shipping)
    free_shipping_gap = 0 if shipping == 0 else max(0, FREE_SHIPPING_THRESHOLD - subtotal)

    return {
        "subtotal": subtotal,
        "discount": discount,
        "shipping": shipping,
        "total": total,
        "coupon_code": applied_code,
        "coupon_description": applied_desc,
        "free_shipping_gap": free_shipping_gap,
    }


def _build_cart_state():
    raw_cart = _get_cart_raw()
    items = []
    coupon_code = _clean_str(session.get("coupon_code"), 32).upper()
    coupon_row = None

    with get_db() as db:
        if raw_cart:
            ids = [int(pid) for pid in raw_cart.keys()]
            placeholders = ",".join("?" for _ in ids)
            rows = db.execute(
                f"SELECT * FROM products WHERE id IN ({placeholders}) AND is_active = 1",
                ids,
            ).fetchall()
            row_map = {r["id"]: r for r in rows}
            for pid_str, qty in raw_cart.items():
                pid = int(pid_str)
                row = row_map.get(pid)
                if not row or int(row["stock"]) <= 0:
                    continue
                clamped_qty = min(qty, int(row["stock"]))
                items.append({
                    "product_id": row["id"],
                    "slug": row["slug"],
                    "name": row["name"],
                    "category": row["category"],
                    "price": int(row["price"]),
                    "image_url": row["image_url"],
                    "quantity": clamped_qty,
                    "line_total": int(row["price"]) * clamped_qty,
                    "stock": int(row["stock"]),
                })

        if coupon_code:
            coupon_row = db.execute(
                "SELECT * FROM coupons WHERE code = ? AND is_active = 1",
                (coupon_code,),
            ).fetchone()

    totals = _compute_totals(items, coupon_row)
    return {
        "items": items,
        "item_count": sum(i["quantity"] for i in items),
        **totals,
    }


def _is_payloom_approved(data):
    review_status = _clean_str(data.get("review_status")).lower()
    recon_status = _clean_str(data.get("reconciliation_status")).upper()
    event_name = _clean_str(data.get("event")).lower()
    status_text = _clean_str(data.get("status")).lower()
    if review_status == "approved" or recon_status == "SUCCESS":
        return True
    if event_name in ("payment.approved", "payment.test_approved", "payment.cod_confirmed"):
        return True
    if bool(data.get("auto_approved")):
        return True
    if "approved" in status_text or "verified" in status_text or "confirmed" in status_text:
        return True
    return False


def _deduct_order_stock_once(db, order_row):
    """Idempotently deduct inventory once per approved order."""
    if not order_row or int(order_row["stock_deducted"] or 0) == 1:
        return
    try:
        items = json.loads(order_row["items_json"] or "[]")
    except Exception:
        items = []
    for item in items:
        pid = item.get("product_id")
        qty = int(item.get("quantity") or 1)
        if pid and qty > 0:
            db.execute(
                "UPDATE products SET stock = MAX(0, stock - ?) WHERE id = ?",
                (qty, pid),
            )
    db.execute(
        "UPDATE orders SET stock_deducted = 1 WHERE order_id = ?",
        (order_row["order_id"],),
    )


def _record_session_order(order_id):
    recent = session.get("recent_orders")
    if not isinstance(recent, list):
        recent = []
    recent = [oid for oid in recent if oid != order_id]
    recent.insert(0, order_id)
    session["recent_orders"] = recent[:10]
    session["order_id"] = order_id


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("is_admin"):
            return redirect(url_for("admin_login", next=request.path))
        return fn(*args, **kwargs)
    return wrapper


@app.context_processor
def inject_globals():
    cart_raw = _get_cart_raw()
    return {
        "store_name": STORE_NAME,
        "payloom_sdk_url": PAYLOOM_SDK_URL,
        "payloom_configured": bool(PAYLOOM_PUBLIC_KEY),
        "live_mode": LIVE_MODE,
        "cart_count": sum(cart_raw.values()),
        "free_shipping_threshold": FREE_SHIPPING_THRESHOLD,
    }


# ==========================================
# STOREFRONT & PRODUCT PAGES
# ==========================================

@app.get("/")
def home():
    selected_category = _clean_str(request.args.get("category"), 40)
    search_q = _clean_str(request.args.get("q"), 80)

    with get_db() as db:
        categories = [
            r["category"]
            for r in db.execute(
                "SELECT DISTINCT category FROM products WHERE is_active = 1 ORDER BY CASE WHEN category = 'Live Test' THEN 0 ELSE 1 END, category"
            ).fetchall()
        ]

        query = "SELECT * FROM products WHERE is_active = 1"
        params = []
        if selected_category and selected_category.lower() != "all":
            query += " AND category = ?"
            params.append(selected_category)
        if search_q:
            query += " AND (name LIKE ? OR tagline LIKE ? OR category LIKE ?)"
            like = f"%{search_q}%"
            params.extend([like, like, like])
        query += " ORDER BY CASE WHEN slug = 'payloom-live-test-pass' THEN 0 ELSE 1 END, is_featured DESC, id ASC"

        products = [_serialize_product(r) for r in db.execute(query, params).fetchall()]
        coupons = db.execute("SELECT * FROM coupons WHERE is_active = 1").fetchall()

    return render_template(
        "index.html",
        products=products,
        categories=categories,
        selected_category=selected_category or "All",
        search_q=search_q,
        coupons=coupons,
    )


@app.get("/product/<slug>")
def product_detail(slug):
    with get_db() as db:
        row = db.execute(
            "SELECT * FROM products WHERE slug = ? AND is_active = 1",
            (slug,),
        ).fetchone()
        if not row:
            abort(404)
        product = _serialize_product(row)
        related_rows = db.execute(
            "SELECT * FROM products WHERE is_active = 1 AND slug != ? ORDER BY (category = ?) DESC, is_featured DESC LIMIT 4",
            (slug, product["category"]),
        ).fetchall()
        related = [_serialize_product(r) for r in related_rows]

    return render_template("product.html", product=product, related=related)


@app.get("/cart")
def cart_page():
    cart = _build_cart_state()
    with get_db() as db:
        coupons = db.execute("SELECT * FROM coupons WHERE is_active = 1").fetchall()
    return render_template("cart.html", cart=cart, coupons=coupons)


@app.get("/checkout")
def checkout_page():
    cart = _build_cart_state()
    if not cart["items"]:
        return redirect(url_for("home"))
    with get_db() as db:
        coupons = db.execute("SELECT * FROM coupons WHERE is_active = 1").fetchall()
    return render_template("checkout.html", cart=cart, coupons=coupons)


# ==========================================
# CUSTOMER ORDER TRACKING (/orders)
# ==========================================

@app.get("/orders")
def orders_page():
    query_term = _clean_str(request.args.get("q"), 120)
    recent_ids = session.get("recent_orders") or []
    matched_orders = []

    with get_db() as db:
        if query_term:
            rows = db.execute(
                """
                SELECT * FROM orders
                WHERE order_id = ? OR ref = ? OR utr = ? OR customer_email = ? OR customer_phone = ?
                ORDER BY created_at DESC LIMIT 20
                """,
                (query_term, query_term, query_term, query_term, query_term),
            ).fetchall()
        elif recent_ids:
            placeholders = ",".join("?" for _ in recent_ids)
            rows = db.execute(
                f"SELECT * FROM orders WHERE order_id IN ({placeholders}) ORDER BY created_at DESC",
                recent_ids,
            ).fetchall()
        else:
            rows = []

        for r in rows:
            try:
                items = json.loads(r["items_json"] or "[]")
            except Exception:
                items = []
            step_idx = (
                FULFILLMENT_STEPS.index(r["fulfillment_status"])
                if r["fulfillment_status"] in FULFILLMENT_STEPS
                else 0
            )
            matched_orders.append({
                "order": dict(r),
                "items": items,
                "step_index": step_idx,
            })

    return render_template(
        "orders.html",
        orders=matched_orders,
        query_term=query_term,
        fulfillment_steps=FULFILLMENT_STEPS,
    )


# ==========================================
# CATALOG & CART JSON APIs
# ==========================================

@app.get("/api/products")
def api_products():
    category = _clean_str(request.args.get("category"), 40)
    q = _clean_str(request.args.get("q"), 80)
    with get_db() as db:
        sql = "SELECT * FROM products WHERE is_active = 1"
        params = []
        if category and category.lower() != "all":
            sql += " AND category = ?"
            params.append(category)
        if q:
            sql += " AND (name LIKE ? OR tagline LIKE ?)"
            params.extend([f"%{q}%", f"%{q}%"])
        sql += " ORDER BY is_featured DESC, id ASC"
        rows = db.execute(sql, params).fetchall()
    return jsonify(products=[_serialize_product(r) for r in rows])


@app.get("/api/cart")
def api_cart_get():
    return jsonify(_build_cart_state())


@app.post("/api/cart/add")
def api_cart_add():
    body = request.get_json(silent=True) or {}
    product_id = body.get("product_id")
    slug = _clean_str(body.get("slug"), 120)
    try:
        qty = max(1, min(20, int(body.get("quantity", 1))))
    except (ValueError, TypeError):
        qty = 1

    with get_db() as db:
        if product_id:
            row = db.execute(
                "SELECT * FROM products WHERE id = ? AND is_active = 1",
                (int(product_id),),
            ).fetchone()
        elif slug:
            row = db.execute(
                "SELECT * FROM products WHERE slug = ? AND is_active = 1",
                (slug,),
            ).fetchone()
        else:
            return jsonify(error="Missing product_id or slug"), 400

    if not row:
        return jsonify(error="Product not found"), 404
    if int(row["stock"]) <= 0:
        return jsonify(error="Product is out of stock"), 400

    cart = _get_cart_raw()
    key = str(row["id"])
    cart[key] = min(int(row["stock"]), cart.get(key, 0) + qty)
    session["cart"] = cart
    session.modified = True

    state = _build_cart_state()
    state["message"] = f"Added {row['name']} to cart."
    return jsonify(state)


@app.post("/api/cart/update")
def api_cart_update():
    body = request.get_json(silent=True) or {}
    try:
        product_id = str(int(body.get("product_id")))
        qty = int(body.get("quantity", 0))
    except (ValueError, TypeError):
        return jsonify(error="Invalid product_id or quantity"), 400

    cart = _get_cart_raw()
    if qty <= 0:
        cart.pop(product_id, None)
    else:
        with get_db() as db:
            row = db.execute(
                "SELECT stock FROM products WHERE id = ? AND is_active = 1",
                (int(product_id),),
            ).fetchone()
        if not row:
            cart.pop(product_id, None)
        else:
            cart[product_id] = min(int(row["stock"]), min(qty, 20))

    session["cart"] = cart
    session.modified = True
    return jsonify(_build_cart_state())


@app.post("/api/cart/clear")
def api_cart_clear():
    session["cart"] = {}
    session.pop("coupon_code", None)
    session.modified = True
    return jsonify(_build_cart_state())


@app.post("/api/cart/coupon")
def api_cart_coupon():
    body = request.get_json(silent=True) or {}
    code = _clean_str(body.get("code"), 32).upper()

    if not code:
        session.pop("coupon_code", None)
        session.modified = True
        state = _build_cart_state()
        state["message"] = "Coupon removed."
        return jsonify(state)

    with get_db() as db:
        coupon = db.execute(
            "SELECT * FROM coupons WHERE code = ? AND is_active = 1",
            (code,),
        ).fetchone()

    if not coupon:
        return jsonify(error=f"Coupon '{code}' is invalid or expired."), 400

    cart_now = _build_cart_state()
    if cart_now["subtotal"] < int(coupon["min_order"] or 0):
        return jsonify(
            error=f"Coupon '{code}' requires a minimum order of ₹{coupon['min_order']}."
        ), 400

    session["coupon_code"] = code
    session.modified = True
    state = _build_cart_state()
    state["message"] = f"Applied {code}: {coupon['description']}"
    return jsonify(state)


# ==========================================
# CREATE CHECKOUT ORDER (CART OR QUICK BUY)
# ==========================================

@app.post("/api/checkout")
def create_checkout():
    if not PAYLOOM_PUBLIC_KEY:
        return jsonify(
            error="PayLoom API key is not configured. Add PAYLOOM_PUBLIC_KEY to your .env file."
        ), 503

    body = request.get_json(silent=True) or {}
    customer_name = _clean_str(body.get("customerName") or body.get("customer_name"), 120)
    customer_email = _clean_str(body.get("customerEmail") or body.get("customer_email"), 120)
    customer_phone = _clean_str(body.get("customerPhone") or body.get("customer_phone"), 30)
    shipping_address = _clean_str(body.get("shippingAddress") or body.get("shipping_address"), 250)
    city = _clean_str(body.get("city"), 80)
    pincode = _clean_str(body.get("pincode"), 20)

    quick_product_id = body.get("product_id")
    quick_slug = _clean_str(body.get("slug"), 120)

    checkout_type = "cart"
    items = []
    totals = None

    if quick_product_id or quick_slug:
        checkout_type = "quick_buy"
        try:
            qty = max(1, min(10, int(body.get("quantity", 1))))
        except (ValueError, TypeError):
            qty = 1
        with get_db() as db:
            if quick_product_id:
                row = db.execute(
                    "SELECT * FROM products WHERE id = ? AND is_active = 1",
                    (int(quick_product_id),),
                ).fetchone()
            else:
                row = db.execute(
                    "SELECT * FROM products WHERE slug = ? AND is_active = 1",
                    (quick_slug,),
                ).fetchone()
        if not row:
            return jsonify(error="Selected product was not found."), 404
        if int(row["stock"]) < qty:
            return jsonify(error="Not enough stock available."), 400
        items = [{
            "product_id": row["id"],
            "slug": row["slug"],
            "name": row["name"],
            "category": row["category"],
            "price": int(row["price"]),
            "image_url": row["image_url"],
            "quantity": qty,
            "line_total": int(row["price"]) * qty,
        }]
        totals = _compute_totals(items, None)
    else:
        cart_state = _build_cart_state()
        if cart_state["items"]:
            items = cart_state["items"]
            totals = cart_state
        else:
            # Fallback to ₹1 Live Test Pass so direct POST /api/checkout always works cleanly
            checkout_type = "quick_buy"
            with get_db() as db:
                row = db.execute(
                    "SELECT * FROM products WHERE slug = 'payloom-live-test-pass' AND is_active = 1"
                ).fetchone()
            if not row:
                return jsonify(error="Your cart is empty."), 400
            items = [{
                "product_id": row["id"],
                "slug": row["slug"],
                "name": row["name"],
                "category": row["category"],
                "price": int(row["price"]),
                "image_url": row["image_url"],
                "quantity": 1,
                "line_total": int(row["price"]),
            }]
            totals = _compute_totals(items, None)

    order_id = f"ORD-{uuid.uuid4().hex[:10].upper()}"
    if len(items) == 1:
        title = items[0]["name"]
        if items[0]["quantity"] > 1:
            title = f"{title} × {items[0]['quantity']}"
    else:
        title = f"{items[0]['name']} + {len(items) - 1} more item(s)"

    full_address = ", ".join(p for p in [shipping_address, city, pincode] if p)

    with get_db() as db:
        db.execute(
            """
            INSERT INTO orders (
                order_id, title, amount, subtotal, discount_amount,
                shipping_amount, coupon_code, status, fulfillment_status,
                sender, customer_name, customer_email, customer_phone,
                shipping_address, city, pincode, items_json, checkout_type
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'PENDING', 'PLACED', ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                order_id,
                title,
                int(totals["total"]),
                int(totals["subtotal"]),
                int(totals["discount"]),
                int(totals["shipping"]),
                totals.get("coupon_code", ""),
                customer_name,
                customer_name,
                customer_email,
                customer_phone,
                shipping_address,
                city,
                pincode,
                json.dumps(items),
                checkout_type,
            ),
        )

    _record_session_order(order_id)

    response = jsonify({
        "apiKey": PAYLOOM_PUBLIC_KEY,
        "amount": int(totals["total"]),
        "title": title,
        "orderId": order_id,
        "customerName": customer_name,
        "customerPhone": customer_phone,
        "shippingAddress": full_address,
    })
    response.headers["Cache-Control"] = "no-store"
    return response


# ==========================================
# PAYLOOM SDK CALLBACK (onPaid)
# ==========================================

@app.post("/api/payloom/complete")
def payloom_complete():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="Invalid payment payload"), 400

    order_id = _clean_str(data.get("order_id") or session.get("order_id"), 128)
    if not order_id:
        return jsonify(error="Missing order ID"), 400

    reference = _clean_str(data.get("reference_code") or data.get("ref"), 128)
    if not reference:
        return jsonify(error="Invalid payment reference"), 400

    allowed_fields = (
        "reference_code",
        "order_id",
        "amount",
        "currency",
        "status",
        "review_status",
        "reconciliation_status",
        "verification_source",
        "event",
        "utr",
        "matched_payer",
        "matched_source",
        "customer_name",
        "customer_phone",
        "shipping_address",
        "method",
        "receipt_pdf_url",
    )

    payment_data = {}
    for field in allowed_fields:
        val = data.get(field)
        if isinstance(val, (str, int, float, bool)):
            payment_data[field] = str(val)[:250]

    cust = data.get("customer")
    if isinstance(cust, dict):
        if cust.get("name") and not payment_data.get("customer_name"):
            payment_data["customer_name"] = _clean_str(cust.get("name"), 120)
        if cust.get("phone") and not payment_data.get("customer_phone"):
            payment_data["customer_phone"] = _clean_str(cust.get("phone"), 40)
        if cust.get("shipping_address") and not payment_data.get("shipping_address"):
            payment_data["shipping_address"] = _clean_str(cust.get("shipping_address"), 250)

    is_approved = _is_payloom_approved(data)
    new_status = "APPROVED" if is_approved else "PENDING_REVIEW"

    utr_val = _clean_str(payment_data.get("utr"), 64)
    sender_val = _clean_str(
        payment_data.get("matched_payer") or payment_data.get("customer_name"),
        120,
    )
    app_val = _clean_str(
        payment_data.get("matched_source") or payment_data.get("method"),
        80,
    )
    cust_phone = _clean_str(payment_data.get("customer_phone"), 40)
    ship_addr = _clean_str(payment_data.get("shipping_address"), 250)
    pdf_url = _clean_str(payment_data.get("receipt_pdf_url"), 250)
    ver_source = _clean_str(payment_data.get("verification_source"), 80)

    cleared_cart = False
    with get_db() as db:
        order = db.execute(
            "SELECT * FROM orders WHERE order_id = ?",
            (order_id,),
        ).fetchone()

        if not order:
            return jsonify(error="Order not found"), 404

        db.execute(
            """
            INSERT INTO payment_reports (order_id, reference_code, payload)
            VALUES (?, ?, ?)
            ON CONFLICT(order_id) DO UPDATE SET
                reference_code = excluded.reference_code,
                payload = excluded.payload
            """,
            (order_id, reference, json.dumps(payment_data)),
        )

        db.execute(
            """
            UPDATE orders
            SET
                status = CASE WHEN status = 'APPROVED' THEN 'APPROVED' ELSE ? END,
                ref = CASE WHEN ? != '' THEN ? ELSE ref END,
                utr = CASE WHEN ? != '' THEN ? ELSE utr END,
                sender = CASE WHEN ? != '' THEN ? ELSE sender END,
                app = CASE WHEN ? != '' THEN ? ELSE app END,
                customer_phone = CASE WHEN customer_phone = '' AND ? != '' THEN ? ELSE customer_phone END,
                shipping_address = CASE WHEN shipping_address = '' AND ? != '' THEN ? ELSE shipping_address END,
                receipt_pdf_url = CASE WHEN ? != '' THEN ? ELSE receipt_pdf_url END,
                verification_source = CASE WHEN ? != '' THEN ? ELSE verification_source END,
                updated_at = CURRENT_TIMESTAMP
            WHERE order_id = ?
            """,
            (
                new_status,
                reference, reference,
                utr_val, utr_val,
                sender_val, sender_val,
                app_val, app_val,
                cust_phone, cust_phone,
                ship_addr, ship_addr,
                pdf_url, pdf_url,
                ver_source, ver_source,
                order_id,
            ),
        )

        if is_approved:
            _deduct_order_stock_once(db, order)
            if (order["checkout_type"] or "cart") == "cart":
                cleared_cart = True

    if cleared_cart:
        session["cart"] = {}
        session.pop("coupon_code", None)

    _record_session_order(order_id)
    session["last_ref"] = reference
    session.modified = True

    return jsonify({
        "received": True,
        "approved": is_approved,
        "order_id": order_id,
        "reference_code": reference,
        "redirect_to": url_for("payment_success", order_id=order_id, ref=reference),
    }), 200


# ==========================================
# SUCCESS RECEIPT PAGE (/p/success)
# ==========================================

@app.get("/p/success")
def payment_success():
    ref = _clean_str(request.args.get("ref") or session.get("last_ref"), 128)
    req_order_id = _clean_str(request.args.get("order_id"), 128)
    sess_order_id = _clean_str(session.get("order_id"), 128)

    order = None
    report = None

    with get_db() as db:
        lookup_order_id = req_order_id or sess_order_id
        if lookup_order_id:
            order = db.execute(
                "SELECT * FROM orders WHERE order_id = ?",
                (lookup_order_id,),
            ).fetchone()
            report = db.execute(
                "SELECT * FROM payment_reports WHERE order_id = ?",
                (lookup_order_id,),
            ).fetchone()

        if not order and ref:
            order = db.execute(
                "SELECT * FROM orders WHERE ref = ?",
                (ref,),
            ).fetchone()
            if order:
                report = db.execute(
                    "SELECT * FROM payment_reports WHERE order_id = ?",
                    (order["order_id"],),
                ).fetchone()
            else:
                report = db.execute(
                    "SELECT * FROM payment_reports WHERE reference_code = ?",
                    (ref,),
                ).fetchone()
                if report:
                    order = db.execute(
                        "SELECT * FROM orders WHERE order_id = ?",
                        (report["order_id"],),
                    ).fetchone()

    saved = {}
    if report:
        try:
            saved = json.loads(report["payload"])
        except Exception:
            saved = {}

    if not order and not report and not ref and not req_order_id:
        return redirect(url_for("home"))

    query_status = _clean_str(request.args.get("status"), 80).lower()
    approved = bool(
        (order and order["status"] == "APPROVED")
        or _is_payloom_approved(saved)
        or query_status in ("approved", "paid", "success", "cod confirmed")
    )

    items = []
    if order:
        try:
            items = json.loads(order["items_json"] or "[]")
        except Exception:
            items = []

    resolved_order_id = (
        (order["order_id"] if order else "")
        or req_order_id
        or saved.get("order_id")
        or "—"
    )
    resolved_ref = (
        (order["ref"] if order and order["ref"] else "")
        or saved.get("reference_code")
        or ref
        or "—"
    )
    resolved_amount = (
        order["amount"]
        if order
        else (saved.get("amount") or _clean_str(request.args.get("amount"), 32) or 1)
    )
    resolved_utr = (
        (order["utr"] if order and order["utr"] else "")
        or saved.get("utr")
        or _clean_str(request.args.get("utr"), 64)
        or "Auto-Verified (No UTR)"
    )
    resolved_sender = (
        (order["sender"] if order and order["sender"] else "")
        or saved.get("matched_payer")
        or saved.get("customer_name")
        or _clean_str(request.args.get("customer_name"), 120)
        or "Verified UPI Payer"
    )
    resolved_app = (
        (order["app"] if order and order["app"] else "")
        or saved.get("matched_source")
        or saved.get("method")
        or _clean_str(request.args.get("method"), 64)
        or "UPI"
    )
    resolved_phone = (
        (order["customer_phone"] if order and order["customer_phone"] else "")
        or saved.get("customer_phone")
        or _clean_str(request.args.get("customer_phone"), 40)
        or ""
    )
    resolved_email = (order["customer_email"] if order and order["customer_email"] else "")
    address_parts = []
    if order:
        for field in ("shipping_address", "city", "pincode"):
            if order[field]:
                address_parts.append(order[field])
    resolved_address = (
        ", ".join(address_parts)
        or saved.get("shipping_address")
        or _clean_str(request.args.get("shipping_address"), 250)
        or ""
    )

    payment = {
        "title": (order["title"] if order else "PayLoom Order"),
        "reference_code": resolved_ref,
        "order_id": resolved_order_id,
        "amount": resolved_amount,
        "subtotal": (order["subtotal"] if order and order["subtotal"] else resolved_amount),
        "discount_amount": (order["discount_amount"] if order else 0),
        "shipping_amount": (order["shipping_amount"] if order else 0),
        "coupon_code": (order["coupon_code"] if order else ""),
        "currency": saved.get("currency") or _clean_str(request.args.get("currency"), 8) or "INR",
        "status": "Payment Approved" if approved else (saved.get("status") or "Pending Verification"),
        "fulfillment_status": (order["fulfillment_status"] if order else "PLACED"),
        "utr": resolved_utr,
        "sender_name": resolved_sender,
        "payment_app": resolved_app.upper() if resolved_app.lower() in ("upi", "cod") else resolved_app,
        "customer_phone": resolved_phone,
        "customer_email": resolved_email,
        "shipping_address": resolved_address,
        "receipt_pdf_url": (order["receipt_pdf_url"] if order and order["receipt_pdf_url"] else saved.get("receipt_pdf_url", "")),
        "created_at": (order["created_at"] if order else ""),
        "items": items,
    }

    response = make_response(
        render_template("success.html", payment=payment, approved=approved),
        200,
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


# ==========================================
# FAILED / CANCELLED PAGE (/p/failed)
# ==========================================

@app.get("/p/failed")
def payment_failed():
    order_id = _clean_str(request.args.get("order_id") or session.get("order_id"), 128)
    reason = _clean_str(request.args.get("reason"), 160)
    response = make_response(
        render_template("failed.html", order_id=order_id, reason=reason),
        200,
    )
    response.headers["Cache-Control"] = "no-store"
    return response


# ==========================================
# SERVER-TO-SERVER PAYLOOM WEBHOOK
# ==========================================

def verify_signature(raw_body, signature):
    if not PAYLOOM_SIGNING_KEY:
        return False
    expected = hmac.new(
        PAYLOOM_SIGNING_KEY.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    provided = (signature or "").replace("sha256=", "").strip()
    return hmac.compare_digest(expected, provided)


def _log_webhook(event, order_id, ref, sig_valid, status_code, summary, raw_text):
    try:
        with get_db() as db:
            db.execute(
                """
                INSERT INTO webhook_logs (
                    event, order_id, reference_code, signature_valid,
                    http_status, summary, payload
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    _clean_str(event, 64),
                    _clean_str(order_id, 128),
                    _clean_str(ref, 128),
                    1 if sig_valid else 0,
                    int(status_code),
                    _clean_str(summary, 240),
                    (raw_text or "")[:2000],
                ),
            )
    except Exception:
        pass


@app.post("/webhook/payloom")
def payloom_webhook():
    raw_body = request.get_data()
    raw_text = raw_body.decode("utf-8", errors="replace")

    if not PAYLOOM_SIGNING_KEY:
        _log_webhook("config_error", "", "", False, 503, "Signing key not configured", raw_text)
        return jsonify(error="Webhook signing key not configured"), 503

    signature = request.headers.get("X-PayLoom-Signature", "")
    if not verify_signature(raw_body, signature):
        _log_webhook("invalid_signature", "", "", False, 401, "HMAC signature mismatch", raw_text)
        return jsonify(error="Invalid webhook signature"), 401

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        _log_webhook("invalid_json", "", "", True, 400, "Malformed JSON payload", raw_text)
        return jsonify(error="Invalid webhook payload"), 400

    event = _clean_str(data.get("event"), 64)
    order_id = _clean_str(data.get("order_id"), 128)
    reference = _clean_str(data.get("reference_code") or data.get("ref"), 128)

    if event == "webhook.test_ping":
        _log_webhook(event, order_id, reference, True, 200, "Test ping verified", raw_text)
        return jsonify(received=True, event=event, status="ok"), 200

    if not order_id:
        _log_webhook(event, "", reference, True, 400, "Missing order_id", raw_text)
        return jsonify(error="Missing order ID"), 400

    allowed_events = (
        ("payment.approved", "payment.cod_confirmed")
        if LIVE_MODE
        else ("payment.approved", "payment.test_approved", "payment.cod_confirmed")
    )
    if event not in allowed_events:
        _log_webhook(event, order_id, reference, True, 200, f"Ignored event: {event}", raw_text)
        return jsonify(received=True, message="Event recorded"), 200

    with get_db() as db:
        order = db.execute(
            "SELECT * FROM orders WHERE order_id = ?",
            (order_id,),
        ).fetchone()
        if not order:
            _log_webhook(event, order_id, reference, True, 404, "Order not found", raw_text)
            return jsonify(error="Unknown order"), 404

        try:
            paid_amount = Decimal(str(data.get("amount", "")))
            if not paid_amount.is_finite():
                raise ValueError("Invalid amount")
        except (InvalidOperation, ValueError):
            _log_webhook(event, order_id, reference, True, 400, "Invalid amount", raw_text)
            return jsonify(error="Invalid payment amount"), 400

        if paid_amount != Decimal(str(order["amount"])):
            _log_webhook(event, order_id, reference, True, 400, "Amount mismatch", raw_text)
            return jsonify(error="Payment amount mismatch"), 400

        if not reference:
            _log_webhook(event, order_id, "", True, 400, "Missing reference_code", raw_text)
            return jsonify(error="Missing payment reference"), 400

        utr_val = _clean_str(data.get("utr"), 64)
        sender_val = _clean_str(
            data.get("matched_payer") or data.get("customer_name") or data.get("sender"),
            120,
        )
        app_val = _clean_str(
            data.get("matched_source") or data.get("method") or data.get("app"),
            80,
        )

        db.execute(
            """
            UPDATE orders
            SET
                status = 'APPROVED',
                ref = ?,
                utr = CASE WHEN ? != '' THEN ? ELSE utr END,
                sender = CASE WHEN ? != '' THEN ? ELSE sender END,
                app = CASE WHEN ? != '' THEN ? ELSE app END,
                updated_at = CURRENT_TIMESTAMP
            WHERE order_id = ?
            """,
            (
                reference,
                utr_val, utr_val,
                sender_val, sender_val,
                app_val, app_val,
                order_id,
            ),
        )
        _deduct_order_stock_once(db, order)

    _log_webhook(event, order_id, reference, True, 200, "Order approved via webhook", raw_text)
    return jsonify(received=True), 200


# ==========================================
# MERCHANT ADMIN DASHBOARD (/admin)
# ==========================================

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if session.get("is_admin"):
        return redirect(url_for("admin_dashboard"))
    error = ""
    if request.method == "POST":
        password = request.form.get("password", "")
        if hmac.compare_digest(password, ADMIN_PASSWORD):
            session["is_admin"] = True
            next_url = request.args.get("next") or url_for("admin_dashboard")
            if not next_url.startswith("/"):
                next_url = url_for("admin_dashboard")
            return redirect(next_url)
        error = "Incorrect admin password."
    return render_template(
        "admin_login.html",
        error=error,
        using_default_password=(ADMIN_PASSWORD == "admin123"),
    )


@app.post("/admin/logout")
def admin_logout():
    session.pop("is_admin", None)
    return redirect(url_for("home"))


@app.get("/admin")
@admin_required
def admin_dashboard():
    active_tab = _clean_str(request.args.get("tab"), 24) or "orders"
    with get_db() as db:
        orders = [
            dict(r)
            for r in db.execute(
                "SELECT * FROM orders ORDER BY created_at DESC LIMIT 100"
            ).fetchall()
        ]
        products = [
            _serialize_product(r)
            for r in db.execute("SELECT * FROM products ORDER BY id ASC").fetchall()
        ]
        coupons = [
            dict(r)
            for r in db.execute("SELECT * FROM coupons ORDER BY code ASC").fetchall()
        ]
        webhooks = [
            dict(r)
            for r in db.execute(
                "SELECT * FROM webhook_logs ORDER BY id DESC LIMIT 40"
            ).fetchall()
        ]

    approved_orders = [o for o in orders if o["status"] == "APPROVED"]
    pending_orders = [o for o in orders if o["status"] != "APPROVED"]
    total_revenue = sum(int(o["amount"] or 0) for o in approved_orders)

    base_url = request.host_url.rstrip("/")
    setup_urls = {
        "success_url": f"{base_url}/p/success",
        "cancel_url": f"{base_url}/p/failed",
        "webhook_url": f"{base_url}/webhook/payloom",
    }

    return render_template(
        "admin.html",
        active_tab=active_tab,
        orders=orders,
        products=products,
        coupons=coupons,
        webhooks=webhooks,
        stats={
            "revenue": total_revenue,
            "approved_count": len(approved_orders),
            "pending_count": len(pending_orders),
            "product_count": len(products),
            "webhook_count": len(webhooks),
        },
        setup_urls=setup_urls,
        has_public_key=bool(PAYLOOM_PUBLIC_KEY),
        has_signing_key=bool(PAYLOOM_SIGNING_KEY),
        using_default_password=(ADMIN_PASSWORD == "admin123"),
        fulfillment_steps=FULFILLMENT_STEPS + ["CANCELLED"],
    )


@app.post("/admin/orders/<order_id>/fulfillment")
@admin_required
def admin_update_fulfillment(order_id):
    new_stage = _clean_str(request.form.get("fulfillment_status"), 32).upper()
    if new_stage not in FULFILLMENT_STEPS + ["CANCELLED"]:
        flash("Invalid fulfillment status.", "error")
        return redirect(url_for("admin_dashboard", tab="orders"))

    with get_db() as db:
        db.execute(
            "UPDATE orders SET fulfillment_status = ?, updated_at = CURRENT_TIMESTAMP WHERE order_id = ?",
            (new_stage, order_id),
        )
    flash(f"Order {order_id} marked as {new_stage}.", "success")
    return redirect(url_for("admin_dashboard", tab="orders"))


@app.post("/admin/products")
@admin_required
def admin_create_product():
    name = _clean_str(request.form.get("name"), 120)
    category = _clean_str(request.form.get("category"), 40) or "Accessories"
    tagline = _clean_str(request.form.get("tagline"), 160)
    description = _clean_str(request.form.get("description"), 600)
    badge = _clean_str(request.form.get("badge"), 30)
    image_url = _clean_str(request.form.get("image_url"), 250) or "/static/images/products/payloom-live-test-pass.svg"

    try:
        price = max(1, int(request.form.get("price", 99)))
        compare_at = max(price, int(request.form.get("compare_at_price") or price))
        stock = max(0, int(request.form.get("stock", 25)))
    except (ValueError, TypeError):
        flash("Price and stock must be valid numbers.", "error")
        return redirect(url_for("admin_dashboard", tab="products"))

    if not name:
        flash("Product name is required.", "error")
        return redirect(url_for("admin_dashboard", tab="products"))

    slug = _slugify(name)
    with get_db() as db:
        exists = db.execute("SELECT id FROM products WHERE slug = ?", (slug,)).fetchone()
        if exists:
            slug = f"{slug}-{uuid.uuid4().hex[:4]}"
        db.execute(
            """
            INSERT INTO products (
                slug, name, tagline, description, category,
                price, compare_at_price, image_url, badge, stock, specs_json, is_active
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '[]', 1)
            """,
            (slug, name, tagline, description, category, price, compare_at, image_url, badge, stock),
        )

    flash(f"Added product '{name}'.", "success")
    return redirect(url_for("admin_dashboard", tab="products"))


@app.post("/admin/products/<int:product_id>/update")
@admin_required
def admin_update_product(product_id):
    try:
        price = max(1, int(request.form.get("price", 1)))
        stock = max(0, int(request.form.get("stock", 0)))
    except (ValueError, TypeError):
        flash("Invalid price or stock value.", "error")
        return redirect(url_for("admin_dashboard", tab="products"))

    is_active = 1 if request.form.get("is_active") == "1" else 0
    with get_db() as db:
        db.execute(
            "UPDATE products SET price = ?, stock = ?, is_active = ? WHERE id = ?",
            (price, stock, is_active, product_id),
        )
    flash("Product updated.", "success")
    return redirect(url_for("admin_dashboard", tab="products"))


# ==========================================
# FAVICON & HEALTH CHECK
# ==========================================

@app.get("/favicon.ico")
def favicon():
    return "", 204


@app.get("/health")
def health():
    return jsonify({
        "status": "online",
        "store": STORE_NAME,
        "gateway": "PayLoom",
        "configured": bool(PAYLOOM_PUBLIC_KEY),
        "live_mode": LIVE_MODE,
    })


# ==========================================
# START APPLICATION
# ==========================================

if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    app.run(
        host="127.0.0.1",
        port=port,
        debug=(os.getenv("FLASK_DEBUG", "false").lower() == "true"),
    )
