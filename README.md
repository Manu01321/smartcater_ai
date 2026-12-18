# SMARTCATER AI

**Intelligent Catering Management and Workforce Allocation System**

SMARTCATER AI is a full-stack SaaS platform that connects **Clients**, **Caterers (Super Admins)**, **Head Chefs**, and **Suppliers** across the complete catering lifecycle—from event booking and Caterer approval to explainable Machine Learning workforce estimation, candidate matching, procurement, permission-gated GPS delivery tracking, and a live 11-stage event timeline.

---

## Key Features

- **Role-Based Access Control (RBAC) & JWT Auth**
  - Four strictly isolated roles: `CATERER` (Super Admin), `CLIENT`, `HEAD_CHEF`, and `SUPPLIER`.
  - Stateless JWT authentication (`SimpleJWT`) with rotating and blacklisted refresh tokens on logout.
  - Public registration is restricted to `CLIENT`, `HEAD_CHEF`, and `SUPPLIER` (`CATERER` accounts are provisioned via `createsuperuser`).
- **Caterer-Gated Booking Workflow**
  - Clients submit event details, menu selections, and venue GPS coordinates (`PENDING`, Stage 1).
  - Only the Caterer can `APPROVE`, `REJECT`, or `REQUEST_MODIFICATION`.
  - Approving a booking unlocks Stage 2 and triggers workforce & ingredient prediction (Stage 3).
- **Explainable Machine Learning Engine**
  - **Cold-start safe:** Launches with a transparent, deterministic rule-based baseline (never random predictions).
  - **Supervised ML pipeline:** Trains a Scikit-learn `MultiOutputRegressor(RandomForestRegressor)` model using `Pandas`, `NumPy`, `Joblib`, and `Matplotlib` (`actual_vs_predicted.png` and `feature_importance.png`).
  - Refuses training on fewer than 30 real completed events unless `--bootstrap` / `allow_bootstrap=true` is explicitly selected, and records post-event actual staffing counts for continuous retraining.
- **Intelligent Workforce & Supplier Allocation**
  - Scores and ranks Head Chefs (skills, experience, guest capacity, Haversine distance, date/time overlap, rating) and Suppliers (ingredient stock match, daily delivery capacity, radius, rating).
  - Supports Accept/Reject workflows with automatic fallback backup recommendations when an assignee rejects.
- **Procurement & Permission-Gated GPS Tracking**
  - Manages supplier inventory with atomic stock deduction when orders move to `PREPARING` (Stage 6).
  - Live delivery and authorized Head Chef GPS coordinates are hidden by default and visible only while location sharing is explicitly enabled (`DISPATCHED` orders auto-disable sharing upon `DELIVERED`).
- **Real-Time 11-Stage Tracking & Interactive Maps**
  - **Django Channels + Daphne ASGI** streams live stage updates (`ws/bookings/<booking_id>/`) and personal notifications (`ws/notifications/`) over JWT-authenticated WebSockets.
  - **OpenStreetMap + Leaflet** renders interactive venue pins, live delivery markers with Haversine ETA, and click-on-map coordinate selection.
- **Finance, Reviews & Audit Governance**
  - Caterer payment ledger, revenue/procurement/margin summary, post-Stage-11 Client reviews (auto-updating Chef/Supplier ratings), and immutable `AuditLog` tracking.

---

## Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend** | Python 3.14, Django 6.1, Django REST Framework, SimpleJWT, Django Channels, Daphne |
| **Database** | PostgreSQL (primary via `psycopg`), SQLite fallback (`USE_SQLITE=True` for local dev/tests) |
| **Machine Learning** | Pandas, NumPy, Scikit-learn, Joblib, Matplotlib |
| **Frontend** | React 19, Vite, Tailwind CSS v4, React Router, Axios, Lucide Icons, Leaflet (OpenStreetMap) |
| **Real-Time** | WebSockets (Redis Channel Layer or In-Memory Layer for local dev) |

---

## Project Structure

```text
smartcater_ai/
├── .env.example
├── .gitignore
├── README.md
├── backend/
│   ├── manage.py
│   ├── requirements/base.txt
│   ├── config/
│   │   ├── asgi.py                 # HTTP + Channels WebSocket router
│   │   ├── urls.py                 # /api/v1/ root router
│   │   └── settings/{base.py, dev.py, prod.py}
│   ├── apps/
│   │   ├── common/                 # UUID base model, AuditLog, exceptions, Haversine helper
│   │   ├── accounts/               # Custom User, JWT auth, 4 role profiles, RBAC permissions
│   │   ├── bookings/               # MenuItems, FunctionBookings, Locations, Approval gate
│   │   ├── ml_engine/              # Rule baseline, dataset loader, Sklearn trainer, Joblib inference
│   │   ├── workforce/              # Candidate scoring, Chef/Supplier assignments, rejection fallback
│   │   ├── procurement/            # Inventory, IngredientRequirements, Orders, DeliveryTracking
│   │   ├── tracking/               # 11-stage EventProgress engine, WS middleware & consumers
│   │   ├── notifications/          # Persistent + WebSocket notifications
│   │   └── reports/                # Payments, Financial Summary, Reviews, Audit Logs
│   ├── ml_artifacts/               # Bootstrap dataset, model metadata, Matplotlib plots
│   └── tests/                      # Schema, RBAC workflow, ML pipeline & WebSocket tests
└── frontend/
    ├── package.json
    ├── vite.config.js
    └── src/
        ├── api/                    # Axios client with auto-refresh & grouped API services
        ├── context/AuthContext.jsx
        ├── hooks/useWebSocket.js
        ├── routes/ProtectedRoute.jsx
        ├── components/             # Light SaaS shell, EventTimeline, LiveEventMap (Leaflet)
        └── pages/                  # auth/, caterer/, client/, chef/, supplier/
```

---

## Local Setup & Running the Application

### 1. Backend Setup (Windows PowerShell)

```powershell
# Create & activate virtual environment
python -m venv backend\.venv
.\backend\.venv\Scripts\Activate.ps1

# Install dependencies
pip install -r backend\requirements\base.txt

# Configure environment (copy .env.example -> .env and set DB credentials or USE_SQLITE=True)
Copy-Item .env.example .env
```

Run migrations and create the **Caterer (Super Admin)** account:

```powershell
# Set USE_SQLITE="True" if PostgreSQL is not running locally
$env:USE_SQLITE="True"
.\backend\.venv\Scripts\python.exe backend\manage.py migrate
.\backend\.venv\Scripts\python.exe backend\manage.py createsuperuser
```

Start the Django + Daphne ASGI server (serves both REST API and WebSockets on port `8000`):

```powershell
$env:USE_SQLITE="True"
.\backend\.venv\Scripts\python.exe backend\manage.py runserver
```

### 2. Frontend Setup (Second Terminal)

```powershell
cd frontend
npm install
npm run dev
```

Open **`http://localhost:5173`** in your browser:
- **Caterer Login:** `http://localhost:5173/login` (use the `createsuperuser` credentials)
- **Client / Head Chef / Supplier Signup:** `http://localhost:5173/register`

---

## Machine Learning Training & Testing

Train the Scikit-learn multi-output model using the bootstrap dataset (or real completed events once 30+ exist):

```powershell
$env:USE_SQLITE="True"
.\backend\.venv\Scripts\python.exe backend\manage.py train_workforce_model --bootstrap
```

Run the backend test suite (schema constraints, end-to-end 11-stage RBAC API workflow, ML pipeline, and ASGI WebSockets):

```powershell
$env:USE_SQLITE="True"
.\backend\.venv\Scripts\python.exe backend\manage.py test tests -v 2
```

Run frontend lint and production build:

```powershell
cd frontend
npm run lint
npm run build
```

---

## Core API & WebSocket Endpoints

| Group | Base Path | Highlights |
| :--- | :--- | :--- |
| **Auth & Profiles** | `/api/v1/auth/`, `/api/v1/profiles/` | Register, JWT Login/Refresh/Logout, Role Profiles & Caterer Directories |
| **Menus & Bookings** | `/api/v1/menus/items/`, `/api/v1/bookings/` | Booking submission, Caterer `review/`, Client `resubmit/` |
| **ML Engine** | `/api/v1/ml/` | `predict/`, `prediction/`, `prediction/approve/`, `actuals/`, `train/`, `metrics/` |
| **Workforce** | `/api/v1/workforce/` | Candidate `recommendations/`, Chef & Supplier `assignments/`, `respond/`, Chef GPS |
| **Procurement** | `/api/v1/procurement/` | `inventory/`, `ingredients/`, `orders/`, `status/`, `location/` |
| **Tracking** | `/api/v1/tracking/` | 11-stage `progress/` + `map_context`, `advance-stage/` |
| **Notifications & Reports** | `/api/v1/notifications/`, `/api/v1/reports/` | Alerts, `payments/`, `financial-summary/`, `reviews/`, `audit-logs/` |
| **WebSockets** | `ws/bookings/<booking_id>/`, `ws/notifications/` | Authenticated via `?token=<access_jwt>` |
