# PRAVIZ WORKSPACE

**PRAVIZ Technologies Pvt. Ltd.**  
*"Work Smart. Learn Better. Grow Together."*

A complete, modular Task & Issue Management System built for **Syed Zaid Ali (Co-Founder & CTO)** and **Pranjal Joshi (Co-Founder & COO)** to manage company establishment and ongoing operations.

---

## Tech Stack

- **Frontend:** React 18, Vite, TypeScript, Tailwind CSS, Recharts, TanStack Query, Axios (with silent JWT refresh rotation)
- **Backend:** Python 3.12, FastAPI, Pydantic v2, Motor (async MongoDB) & PyMongo (sync Celery/seed)
- **Database:** MongoDB 7+ (31 indexed collections)
- **Auth & Security:** Argon2id password hashing, short-lived JWT access tokens, DB-backed refresh token rotation with reuse detection, backend RBAC, magic-byte file upload validation, audit logs
- **Background Jobs & Email:** Redis 7, Celery (worker + beat), SMTP with branded HTML templates (`[PRAVIZ-TASK]`, `[PRAVIZ-ISSUE]`, `[PRAVIZ-REMINDER]`) and delivery retry logs

---

## Modules Implemented (All Phases)

1. **Authentication & User Management** — Login, refresh rotation, logout, `/me`, change password, RBAC (`super_admin`, `cto`, `coo`, `project_manager`, `employee`, `freelancer`).
2. **Founder Dashboard** — KPI cards, CTO vs COO operational domain breakdown, status/priority charts, upcoming deadlines, recent activity.
3. **Task Management** — CRUD, archive/soft-delete, atomic `PRV-TASK-YYYY-0001`, multi-assignee, subtasks, checklists, comments, attachments, time logs, approvals/revisions, My/All/Team views, Kanban Board, Calendar, search/filters/pagination.
4. **Issue Desk / Ticket Management** — CRUD, atomic `PRV-ISS-YYYY-0001`, 9 categories, assignees, public comments + internal notes, attachments, resolve, reopen, escalate, task linking, complete history.
5. **Team Management** — Founder/employee/freelancer profiles, departments, role assignment, activation/deactivation, workload visibility.
6. **Email Notifications & Reminders** — Branded Jinja2 HTML templates, non-blocking Celery dispatch, hourly deadline/overdue reminder beat job, `email_logs` with manual retry, notification preferences, in-app notification center.
7. **Basic Reports & Activity History** — Team workload report, issue category charts, audit log explorer.

---

## Quick Start

### 1. Configure Environment
```powershell
Copy-Item .env.example .env
```
Populate `MONGODB_URI`, `JWT_SECRET_KEY` (generate via `python -c "import secrets; print(secrets.token_urlsafe(48))"`), and `SEED_CTO_PASSWORD`, `SEED_COO_PASSWORD`, `SEED_ADMIN_PASSWORD` (each >= 10 chars). Never commit `.env`.

### 2. Option A — Docker Compose (Recommended)
```powershell
docker compose up -d mongo redis
docker compose run --rm backend python -m app.scripts.seed
docker compose up --build
```

### 3. Option B — Local Development
**Backend**
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m app.scripts.seed
uvicorn app.main:app --reload --port 8000
```

**Celery Worker & Beat** (optional, for SMTP email & hourly reminders)
```powershell
cd backend
.\.venv\Scripts\Activate.ps1
celery -A app.tasks.celery_app worker --loglevel=info --pool=solo
celery -A app.tasks.celery_app beat --loglevel=info
```

**Tests**
```powershell
cd backend
pytest
```

**Frontend**
```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` (API docs at `http://localhost:8000/api/v1/docs`).

---

## Note on Legacy Phase 1 Files
Because the database switched from MySQL/SQLAlchemy to MongoDB during implementation and shell deletion was unavailable in the authoring session, the following legacy Phase 1 files are unused and can be safely removed locally:
- `backend/alembic.ini`
- `backend/alembic/`
- `backend/app/models/identity.py`, `project.py`, `task.py`, `ticket.py`, `notification.py`, `sequence.py`
