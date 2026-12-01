# PayLoom Store — Full-Stack Flask E-Commerce Starter Kit

A ready-to-run **Flask + SQLite** e-commerce store pre-integrated with the **[PayLoom UPI Payment Gateway](https://payloom.pythonanywhere.com)**.

Clone this repository, copy `.env.example` to `.env`, paste your `PAYLOOM_PUBLIC_KEY`, and launch a live UPI store with zero manual coding.

## Features Included

- **Responsive Storefront (`/`)**: Hero banner, live search, category filters, discount badges, ratings, and 8 pre-seeded demo products (including a **₹1 Live UPI Test Pass**) with local SVG studio product images.
- **Product Detail Page (`/product/<slug>`)**: Full specs, stock counter, quantity selector, **Add to Cart**, and **1-Click Instant PayLoom UPI** checkout.
- **Slide-Over Cart Drawer & Cart Page (`/cart`)**: Persistent cart, free-shipping progress bar, and built-in promo codes (`PAYLOOM10`, `WELCOME200`, `FREESHIP`).
- **Checkout Page (`/checkout`)**: Customer & shipping form connected directly to PayLoom's drop-in SDK (`PaymentGateway.pay(...)`).
- **Dual Payment Verification**: Captures UTR, Verified Sender Name, UPI App, and PayLoom Reference via both browser `onPaid` (`/api/payloom/complete`) and HMAC-SHA256 webhooks (`/webhook/payloom`) with automatic stock deduction.
- **Verified Receipt & Printable Invoice (`/p/success`)**: Displays Order ID, PayLoom Reference, UTR, Verified Sender, itemized breakdown, Print Invoice button, and PayLoom PDF receipt link.
- **Payment Failed / Cancelled Recovery (`/p/failed`)**: Clean retry flow back to checkout.
- **Customer Order Tracking (`/orders`)**: Lookup by Order ID, Reference, UTR, phone, or email with a 4-step fulfillment timeline (`PLACED → PROCESSING → SHIPPED → DELIVERED`).
- **Merchant Admin Dashboard (`/admin`)**: Revenue KPIs, Orders manager with fulfillment status updates, Product catalog CRUD, Promo codes list, and a **PayLoom Setup & Webhook Inspector** with 1-click copy URLs and live webhook logs.

## Quickstart

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # Paste your PAYLOOM_PUBLIC_KEY in .env
python [invalid URL]
