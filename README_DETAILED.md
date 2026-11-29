# Project Documentation

This document describes the current implementation of the Student Performance Prediction System. It is intended for developers who need to install, run, understand, or extend the application.

> This guide documents the code in the repository. It distinguishes implemented behavior from planned or research-only functionality; it does not imply that model performance has been independently validated.

## Contents

- [System Overview](#system-overview)
- [Repository Layout](#repository-layout)
- [Architecture](#architecture)
- [Data Model](#data-model)
- [Backend](#backend)
- [Frontend](#frontend)
- [AI and Early Warning](#ai-and-early-warning)
- [API Reference](#api-reference)
- [Local Setup](#local-setup)
- [Docker Setup](#docker-setup)
- [Demo Data](#demo-data)
- [Testing and Validation](#testing-and-validation)
- [Configuration](#configuration)
- [Operational Notes and Limitations](#operational-notes-and-limitations)

## System Overview

The system is a role-based academic portal for administrators, teachers, and students. The Django REST API manages accounts, classes, subjects, grades, alerts, recommendations, dashboards, and prediction requests. The React single-page application provides role-specific screens and calls the API using JWT access tokens.

The backend uses SQLite by default, with optional database URL configuration through `dj-database-url`. Scikit-learn models are loaded from local `.pkl` files when the Django `data` application starts.

## Repository Layout

```text
.
|-- backend/
|   |-- dashboard/                 Django project settings and root URLs
|   |-- data/
|   |   |-- models.py              Academic and account models
|   |   |-- serializers.py         DRF serializers
|   |   |-- permissions.py         Role-based permissions
|   |   |-- ml_utils.py             Prediction input preparation
|   |   |-- views/                  API view modules
|   |   |-- migrations/             Database schema and data migrations
|   |   |-- management/commands/    Management commands such as seed_db
|   |-- models/                     Trained model artifacts
|   |-- raw_data/                   Source CSV for demo-data import
|   |-- manage.py
|   `-- requirements.txt
|-- frontend/
|   |-- src/
|   |   |-- pages/                  Admin, teacher, and student screens
|   |   |-- components/             Shared layout and UI components
|   |   |-- services/api.js         API routes and HTTP helpers
|   |   |-- utils/auth.js           Token and session handling
|   |   |-- routes.jsx              Client-side route definitions
|   |   `-- DashboardLayout.jsx     Role-aware application shell
|   |-- package.json
|   `-- vite.config.js
|-- ml_research/                    Model research notebooks
|-- screenshots/
|-- docker-compose.yml
|-- README.md
`-- README_DETAILED.md
```

## Architecture

```mermaid
flowchart LR
    Browser[React and Material UI] -->|HTTP with JWT| API[Django REST Framework]
    API --> Auth[JWT authentication and role permissions]
    API --> DB[(SQLite by default)]
    API --> Models[Scikit-learn model artifacts]
    API --> ML[Input preparation and prediction helpers]
    ML --> DB
    Research[ML research notebooks] -. research and training inputs .-> Models
```

The frontend and backend are separate applications. In local development, Vite serves the frontend on port `5173`, while Django serves the API on port `8000`. In Docker, Nginx serves the frontend on host port `3000`, and Django/Gunicorn serves the API on host port `8000`.

## Data Model

The models are declared in `backend/data/models.py`.

| Model | Purpose and important fields |
| --- | --- |
| `Utilisateur` | Custom Django user based on `AbstractUser`. `user_type` is `admin`, `teacher`, or `student`. Also stores phone, birth date, optional student identifier `n_appogie`, and an optional class relation. Configured as Django's `AUTH_USER_MODEL`. |
| `Classe` | Class name (`nom`) and optional responsible teacher (`enseignant_responsable`). A class has students and subjects through related foreign keys. |
| `Matiere` | Subject name, coefficient, semester (1 through 4), optional class, and optional assigned teacher. |
| `Note` | Student and subject relation plus module grade (`note_module`), project/homework grade (`note_devoir_projet`), attendance-related values (`assiduite`, `presence`), and creation date. |
| `Performance` | One-to-one record for a student. Stores predicted/general average (`moyenne_generale`), category (`categorie_risque`), and calculation date. Current category values are `At risk`, `Average performance`, and `High performer`. |
| `Alerte` | Student alert message and creation date. |
| `Recommandation` | Student recommendation content, optional subject relation, and creation date. |

Key relationships:

- A student can belong to one class; a class can have many students.
- A subject can be associated with a class and a teacher.
- A `Note` connects one student to one subject.
- `Performance` has at most one current record per student.
- Alerts and recommendations can have multiple records per student.

The database schema is managed by Django migrations in `backend/data/migrations/`. Migration `0004_english_performance_categories` changes existing French performance categories and known generated French alert/recommendation text to English. Run migrations after updating the application.

## Backend

### Responsibilities

The Django project is in `backend/dashboard/`; the application and domain code are in `backend/data/`.

- `dashboard/settings.py`: installed apps, JWT authentication defaults, database, CORS, static files, and environment loading.
- `dashboard/urls.py`: mounts Django admin and includes `data.urls`.
- `data/models.py`: custom user and academic models.
- `data/serializers.py`: converts models to/from API representations.
- `data/permissions.py`: shared user-role permission classes.
- `data/views/auth.py`: login, logout, user information, profile, and password endpoints.
- `data/views/admin.py` and the `admin_*.py` modules: administrative data management.
- `data/views/teacher.py`: teacher class, grade, alert, classification, and recommendation operations.
- `data/views/student.py`: student dashboard, grades, alerts, and recommendations.
- `data/views/dashboard_stats.py` and `data/views/stats.py`: dashboard totals and chart data.
- `data/views/ml.py`: prediction, classification, recommendations, alerts, and teacher early-warning responses.
- `data/ml_utils.py`: prepares model inputs and calls the loaded models.
- `data/apps.py`: loads model files into the Django application config at startup.

### Authentication and Authorization

The API uses `JWTAuthentication` from Simple JWT. The browser sends the access token in the `Authorization: Bearer <token>` header. The frontend stores access and refresh tokens in local storage and retries a request once after refreshing an expired access token.

`data/permissions.py` provides permissions for admin-only, teacher-only, student-only, and admin-or-teacher access. The early-warning endpoint is teacher-only. For class-specific ML endpoints, the backend validates the class identifier and restricts a teacher to classes where they teach a subject or are the responsible teacher.

### Model Loading and Prediction Inputs

`data/apps.py` attempts to load these files during Django startup:

```text
backend/models/model_classification.pkl
backend/models/model_regression.pkl
```

The model files must exist and be compatible with the installed scikit-learn/joblib versions. If they cannot be loaded, prediction endpoints return an unavailable-model response or cannot produce a prediction.

`data/ml_utils.py` maintains `REQUIRED_COLUMNS`, which is intended to match the feature columns used during model training. It creates a one-row Pandas DataFrame for a student. S1 and S2 are averages of recorded `Note.note_module` values for semesters 1 and 2. Other demographic/model fields are currently supplied as fixed defaults, and `absences` is set to zero. Attendance is therefore not used as a live risk factor.

## Frontend

### Technologies and Structure

The frontend uses React 19, Vite, React Router, Material UI, Recharts, and ApexCharts.

- `src/routes.jsx`: lazy-loaded public and role-protected routes.
- `src/DashboardLayout.jsx`: shared application shell with theme, top bar, and navigation drawer.
- `src/components/`: reusable layouts, headers, route protection, tables, and UI helpers.
- `src/pages/admin/`: admin overview, AI Hub, class/student/teacher/subject management, grades, rankings, alerts, and recommendations.
- `src/pages/teacher/`: teacher dashboard, grades, analysis, and profile.
- `src/pages/student/`: student dashboard, grades, guidance/recommendations, and profile.
- `src/services/api.js`: API URLs, pagination helpers, and GET/POST/PUT/DELETE wrappers.
- `src/utils/auth.js`: login session, token refresh, user information, and logout helpers.

Routes are protected by role. Main route groups are `/admin/*`, `/teacher/*`, and `/student/*`. The teacher early-warning panel is part of `/teacher/dashboard`; the admin prediction tools are available through `/admin/ai-hub` and `/admin/predict-notes`.

### Request Flow

1. A user selects their role and signs in through `/login/:role`.
2. The frontend posts credentials to `/api/login/` and stores the returned JWT tokens.
3. `ProtectedRoute` validates the current user and required role before rendering a dashboard route.
4. `services/api.js` calls the backend through `fetchWithTokenRefresh`.
5. The backend checks authentication and role permissions before accessing protected data.

In local development, `src/config.js` points the API to `http://localhost:8000/api` when the browser host is `localhost` or `127.0.0.1`. For non-local hosts, it uses `VITE_API_BASE_URL` or `/api`.

## AI and Early Warning

### Existing Prediction Flow

The application uses pre-trained artifacts; it does not train a model during an API request. `predict_student` calls the regression model for a predicted grade and the classifier for a class index. `_update_class_predictions` stores the result in `Performance`, refreshes generated recommendations, and creates or updates a managed alert for High risk.

### Teacher Early-Warning Scan

The teacher dashboard has an **Early warning** panel with a **Run risk scan** button. It calls:

```http
POST /api/ml/teacher-early-warning/
```

The scan:

1. Finds classes taught or managed by the authenticated teacher.
2. Refreshes predictions for those classes using the existing classifier and regressor.
3. Skips students who do not have a recorded S1 or S2 grade average.
4. Maps the persisted model category to a display risk level:

   | Model category | Display risk |
   | --- | --- |
   | `At risk` | High |
   | `Average performance` | Medium |
   | `High performer` | Low |

5. Returns summary counts and a student list ordered High, Medium, then Low risk.
6. Marks High-risk predictions as alert-generated. The update logic maintains one generated alert per student and preserves unrelated alerts and teacher-authored recommendations.

The response includes the student's predicted average, performance category, risk level, explanatory factors, an explanation note, and alert status. Grade factors are the recorded S1/S2 averages and their direction of change when both exist. These factors describe model inputs and associations; they do not prove causation. No confidence score is returned.

### Important Model Assumption

The current code maps classifier output indices in this order: `0 -> At risk`, `1 -> Average performance`, and `2 -> High performer`. This order must match the model training labels. Verify it against the training notebook/model metadata before relying on the risk labels in a production or high-stakes setting. The project currently exposes risk categories from the existing model; it does not demonstrate a newly trained or calibrated early-warning model or a validated probability threshold.

## API Reference

All API routes are registered in `backend/data/urls.py`. Unless stated otherwise, protected routes require a JWT bearer token. Role permissions are enforced by the relevant view.

### Authentication

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/login/` | Authenticate username, password, and selected role; returns access and refresh tokens. |
| POST | `/api/logout/` | Logout response. The current view does not blacklist a refresh token. |
| GET | `/api/user-info/` | Return the authenticated user's role and profile identifiers. |
| POST | `/api/token/` | Simple JWT access/refresh token obtain endpoint. |
| POST | `/api/token/refresh/` | Exchange a refresh token for a new access token. |

### Dashboards and Charts

| Method | Path | Access / purpose |
| --- | --- | --- |
| GET | `/api/dashboard/admin/` | Admin overview, totals, risk count, and chart datasets. |
| GET | `/api/dashboard/teacher/` | Teacher class/student totals, average, risk count, and charts. |
| GET | `/api/dashboard/student/` | Student dashboard summary and chart data. |
| GET | `/api/charts/performance-trend/` | Performance trend chart data. |
| GET | `/api/charts/attendance-rate/` | Attendance chart data. |
| GET | `/api/charts/category-distribution/` | Performance-category distribution. |
| GET | `/api/charts/subject-success-rate/` | Subject success-rate chart data. |

### Administration

| Methods | Path | Purpose |
| --- | --- | --- |
| GET, POST | `/api/students/` and `/api/students/create/` | List or create students. |
| PUT/PATCH, DELETE | `/api/students/update/<id>/`, `/api/students/delete/<id>/` | Update or remove a student. |
| POST | `/api/students/import/` | Import students from a supported upload. |
| GET, POST | `/api/classes/`, `/api/classes/create/` | List or create classes. |
| PUT/PATCH, DELETE | `/api/classes/update/<id>/`, `/api/classes/delete/<id>/` | Update or remove a class. |
| GET, POST | `/api/enseignants/`, `/api/enseignants/create/` | List or create teachers. |
| PUT/PATCH, DELETE | `/api/enseignants/update/<id>/`, `/api/enseignants/delete/<id>/` | Update or remove a teacher. |
| POST | `/api/enseignants/import/` | Import teachers. |
| GET, POST | `/api/matieres/`, `/api/matieres/create/` | List or create subjects. |
| PUT/PATCH, DELETE | `/api/matieres/update/<id>/`, `/api/matieres/delete/<id>/` | Update or remove a subject. |
| POST | `/api/matieres/import/` | Import subjects. |
| GET | `/api/admin/matieres/`, `/api/admin/notes/`, `/api/admin/students-by-matiere/` | Admin grade-management data. |
| POST | `/api/admin/notes/create-update/`, `/api/admin/notes/delete/<id>/`, `/api/admin/notes/import/` | Create/update, delete, or import grades. |

### Machine Learning

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/ml/classify-class/` | Refresh stored predictions for a class and return its dashboard data. Requires `class_id`. |
| POST | `/api/ml/class-alerts/` | Return alerts for a class. Requires `class_id`. |
| POST | `/api/ml/class-recommendations/` | Return recommendations and orientation for a class. Requires `class_id`. |
| POST | `/api/ml/class-dashboard/` | Return stored classifications, statistics, and alerts for a class. Requires `class_id`. |
| POST | `/api/ml/teacher-early-warning/` | Teacher-only scan across the teacher's classes. The teacher identity determines scope. |
| POST | `/api/predict-grades/` | Predict grades for a class or accept raw model input. Class mode requires `class_id`; raw mode requires the configured prediction feature columns. |

### Teacher and Student Operations

| Role | Paths |
| --- | --- |
| Teacher | `/api/teacher/matieres/`, `/api/teacher/notes/`, `/api/teacher/notes/create-update/`, `/api/teacher/notes/delete/<id>/`, `/api/teacher/notes/import/`, `/api/teacher/classes/`, `/api/teacher/students-by-matiere/`, `/api/teacher/statistics/`, `/api/teacher/grade-distribution/`, `/api/teacher/alerts/`, `/api/teacher/classifications/`, `/api/teacher/recommendations/`, `/api/teacher/profile/`, `/api/teacher/update-password/` |
| Student | `/api/student/notes/`, `/api/student/dashboard/`, `/api/student/recommendations/`, `/api/student/alerts/`, `/api/student/profile/`, `/api/student/update-password/` |

Check the view implementation and serializers for exact request fields and response shapes before integrating a new client. Existing endpoint payloads are not yet documented with an OpenAPI schema.

## Local Setup

### Prerequisites

- Python 3.11 (also used by the backend Docker image)
- Node.js 18 or newer (the frontend Docker image uses Node 18)
- npm
- Git

### Backend

From the repository root:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

The development API is available at `http://localhost:8000/api/`.

### Frontend

Open a second terminal from the repository root:

```bash
cd frontend
npm install
npm run dev
```

Vite prints the local frontend URL, normally `http://localhost:5173/`. Local browser hosts automatically use the Django API at `http://localhost:8000/api`.

### Production Frontend Build

```bash
cd frontend
npm run build
npm run preview
```

The build output is written to `frontend/dist/`.

## Docker Setup

From the repository root:

```bash
docker compose up --build
```

- Frontend: `http://localhost:3000/`
- Backend: `http://localhost:8000/api/`

The Compose file mounts the backend source and SQLite file into the backend container. It does not run migrations or seed data automatically. After startup, apply migrations with:

```bash
docker compose exec backend python manage.py migrate
```

Stop the containers with `Ctrl+C`; to remove containers, use `docker compose down`. The named SQLite file on the host remains in `backend/db.sqlite3`.

## Demo Data

The management command `python manage.py seed_db` reads `backend/raw_data/student-mat.csv` and creates a demo teacher, a class, two semester subjects, students, and S1/S2 grades based on UCI student-mat data. It places imported students into one class so the dashboard and early-warning workflow have records to analyze.

Run it from `backend/` after migrations:

```bash
python manage.py seed_db
```

The command defines the demo teacher account `prof@school.com` with password `prof123`, and imported student accounts use password `student123`. These are development/demo credentials only. Do not deploy them or reuse them in production. Review the command before rerunning against a database containing user data.

## Testing and Validation

### Backend

```bash
cd backend
python manage.py check
python manage.py test data
```

The test module includes role access checks and early-warning API cases. When adding tests, cover both allowed and denied roles, invalid request data, missing model behavior, and response fields.

### Frontend

```bash
cd frontend
npm run lint
npm run build
```

Lint may report existing issues in parts of the project outside a change being worked on. The production build is a useful check for import, JSX, and bundling errors.

## Configuration

### Backend Environment

`backend/dashboard/settings.py` loads `backend/.env` when present. Common settings include:

| Variable | Purpose |
| --- | --- |
| `SECRET_KEY` | Django secret key. Supply a secure value outside local development. |
| `DEBUG` | Enables Django debug behavior when set to `1`, `true`, or `yes`. Keep disabled in production. |
| `ALLOWED_HOSTS` | Comma-separated allowed host names. |
| `DATABASE_URL` | Optional database URL parsed by `dj-database-url`; SQLite is the default when not set. |

Do not commit real secrets or production `.env` files.

### Frontend Environment

`frontend/.env.example` contains:

```env
VITE_API_BASE_URL=http://localhost:8000/api
```

The frontend uses this value for non-local hosts. Set it to the deployed API base URL when building for production. Local hosts are deliberately routed to `http://localhost:8000/api` by `src/config.js`. The current Nginx configuration serves the SPA but does not proxy `/api`, so the `/api` fallback requires a separately configured same-origin reverse proxy.

## Operational Notes and Limitations

- The early-warning feature reuses the loaded classifier and regressor; it does not train or compare Logistic Regression, Random Forest, or Gradient Boosting models at runtime.
- Verify classifier output labels against the model training notebook. Current code assumes class indices `0`, `1`, and `2` correspond to `At risk`, `Average performance`, and `High performer` respectively.
- The API does not expose a validated probability or confidence score. The UI intentionally shows risk categories and recorded grade factors, not confidence.
- The explanation lists S1/S2 grade averages and their direction of change. It is a transparent summary of recorded inputs, not SHAP, permutation importance, or a causal explanation.
- Students without any recorded S1/S2 grade average are counted as not analyzed and excluded from the prediction list.
- Model input preparation still supplies fixed defaults for most demographic columns because the current user/account models do not store the full original training feature set. `absences` is set to zero in the prediction DataFrame; the early-warning feature does not use the `presence` field as a substitute for attendance.
- Some legacy API messages, comments, and labels elsewhere in the repository may still be French. Do not assume the entire application has been localized just because category labels were migrated.
- The backend test suite and migrations must be run in an environment with the packages in `backend/requirements.txt` installed.
- Protect access tokens, personal information, grades, and prediction results. Demo credentials and debug settings are not suitable for production.

## Further Reading

- The shorter [README](README.md) provides the project summary and quick-start commands.
- `ml_research/` contains the notebooks used for exploratory analysis and model research.
- `backend/data/views/` and `backend/data/urls.py` are the source of truth for API behavior and route registration.
- `frontend/src/routes.jsx` is the source of truth for client-side routes.