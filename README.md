# CopperTag — Merchant Deal Management System (MDMS)

<p align="center">
  <img src="static/img/coppertag-logo.png" alt="CopperTag Logo" width="180">
</p>

**CopperTag** is a **Zero-JavaScript, Server-Rendered** web platform for promotional deal discovery, side-by-side offer comparison, atomic voucher claiming, and merchant campaign management.

## Key Architectural Principles

- **Strictly Zero JavaScript**: Zero `<script>` tags, zero inline `on*` handlers, zero Node.js/npm/bundler toolchains. Enforced at runtime via `Content-Security-Policy: script-src 'none';` middleware and verified by automated pytest checks.
- **Server-Side Rendering Only**: Every workflow—GET multi-facet filtering, PostgreSQL full-text search, session-backed 4-deal comparison, Post/Redirect/Get (PRG) forms, and printable vouchers—runs on Python 3.12 + Django 5.x.
- **Pure CSS3 Design System**: Native CSS variables (`#1E3A5F` Navy, `#C2410C` Terracotta Copper, `#15803D` Success), CSS Grid, sticky desktop filter sidebar, checkbox-hack mobile drawer, native `<details>`/`<summary>` accordions, and `@media print` voucher layouts.
- **Atomic Concurrency Control**: Limited-quantity deal claims execute inside `transaction.atomic()` with `select_for_update()` row locking to prevent overselling.

## Tech Stack

- **Backend**: Python 3.12, Django 5.2, Gunicorn + Nginx
- **Database & Search**: PostgreSQL 16 (`SearchVectorField` + GIN index, partial active-deal index, `DecimalField(10, 2)`)
- **Cache, Sessions & Async**: Redis 7, Celery + Celery Beat
- **Testing**: `pytest` + `pytest-django` (22 automated tests)

## Quick Start (Local Development)

```bash
python -m venv .venv
source .venv/bin/activate  # or .venv\Scripts\activate on Windows
pip install -r requirements.txt
cp .env.example .env
docker compose up -d db redis --wait
python manage.py migrate
python manage.py seed_demo_data
python manage.py runserver
```

## Running Tests

```bash
pytest -v
```
