# YesMadam Home Salon REST API

A Django REST Framework backend for a home-salon service booking platform, built with JWT authentication, object-level access control, scoped rate limiting, atomic booking transactions, and OpenAPI documentation.

## Architecture & Security Highlights

- **Authentication & Token Lifecycle:** Phone or email login backed by `SimpleJWT` with short-lived access tokens (`15m`), refresh token rotation, and token blacklisting on rotation and logout (`/api/logout/`).
- **IDOR / BOLA Prevention:** Every user-owned endpoint (`Cart`, `Booking`, `Payment`, `Review`, location) derives the actor from `request.user` and scopes queries to `user=request.user`, returning `404` on cross-user access attempts.
- **Transactional Integrity:** Cart updates, booking checkout (`/api/book/`), and payment initiation/confirmation use `transaction.atomic()` with `select_for_update()` row locking and server-side `Decimal` total calculation.
- **Rate Limiting:** Global `AnonRateThrottle` (`30/min`) and `UserRateThrottle` (`120/min`), plus tighter `ScopedRateThrottle` limits on `auth` (`10/min`), `booking` (`15/min`), and `payment` (`10/min`).
- **Consistent Error Envelope:** Centralized DRF exception handler returning structured `{"error": {"code", "message", "details"}}` responses without exposing tracebacks or SQL errors.
- **API Documentation & Health:** OpenAPI 3 schema at `/api/schema/`, interactive Swagger UI at `/api/docs/`, and a database-backed health check at `/api/health/`.

## Tech Stack

- Python 3.11, Django 5.1, Django REST Framework
- `djangorestframework-simplejwt` (with `token_blacklist`)
- `drf-spectacular` (OpenAPI 3 / Swagger UI)
- `django-cors-headers`, `whitenoise`, `python-dotenv`, `Pillow`
- `pytest`, `pytest-django`, `ruff`, `bandit`
- SQLite (local default) or MySQL via environment variables

## Local Setup

```bash
git clone https://github.com/ad4rshp/yesmadamapirequest.git
cd yesmadamapirequest

python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
```

Update `.env` (for local development, set `DJANGO_DEBUG=True` and a local `DJANGO_SECRET_KEY`), then run migrations and seed sample data:

```bash
python manage.py migrate
python manage.py seed_demo_data
python manage.py runserver
```

- Web console: `http://127.0.0.1:8000/`
- Swagger UI: `http://127.0.0.1:8000/api/docs/`
- Health check: `http://127.0.0.1:8000/api/health/`

## Key Endpoints

| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/health/` | Public | Database connectivity check |
| `POST` | `/api/register/` | Public | Register user with password validation |
| `POST` | `/api/login/` | Public | Login with phone or email, returns JWT pair |
| `POST` | `/api/logout/` | Bearer | Blacklist refresh token |
| `POST` | `/api/token/refresh/` | Public | Rotate refresh token |
| `GET`/`PATCH` | `/api/me/` | Bearer | View or update authenticated profile |
| `POST` | `/api/set-location/` | Bearer | Update user city and coordinates |
| `GET` | `/api/cities/` | Public | List supported cities |
| `GET` | `/api/categories/` | Public | List service categories |
| `GET` | `/api/services/` | Public | List active services (`?category=`, `?search=`) |
| `GET` | `/api/cart/` | Bearer | View current user's cart and total |
| `POST` | `/api/cart/add/` | Bearer | Add active service to cart |
| `PATCH`/`DELETE` | `/api/cart/<id>/` | Bearer | Update cart item quantity or remove item |
| `GET` | `/api/timeslots/` | Bearer | Available booking slots for date & service |
| `POST` | `/api/book/` | Bearer | Atomic checkout from cart items |
| `GET` | `/api/bookings/` | Bearer | Current user's booking history |
| `POST` | `/api/bookings/<uuid>/cancel/` | Bearer | Cancel pending or confirmed booking |
| `POST` | `/api/payment/initiate/` | Bearer | Idempotent payment initiation |
| `POST` | `/api/payment/confirm/` | Bearer | Confirm payment and update booking status |
| `GET` | `/api/payment/status/` | Bearer | Check payment status for a booking |
| `POST` | `/api/rate/` | Bearer | Submit rating for a completed booking |
| `GET`/`POST`/`PATCH` | `/api/admin/*` | Staff | Manage services, users, and booking statuses |

## Verification & Security Checks

```bash
# Run test suite (auth, IDOR, state machine, rate limiting)
pytest -v

# Lint & static security scan
ruff check .
bandit -r django_api_yesmadam yes_madam_api -x yes_madam_api/tests.py,yes_madam_api/migrations

# Validate OpenAPI schema
python manage.py spectacular --validate --fail-on-warn --file NUL
```
