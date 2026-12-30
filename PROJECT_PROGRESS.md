# PRAVIZ WORKSPACE — Project Progress

> **Company:** PRAVIZ Technologies Pvt. Ltd.  
> **Database:** MongoDB 7+ (switched from MySQL per user direction)  
> **Founders:** Syed Zaid Ali (Co-Founder & CTO) & Pranjal Joshi (Co-Founder & COO)  
> **Tagline:** *"Work Smart. Learn Better. Grow Together."*

---

## Status Summary

All 6 implementation phases are **code-complete** in `f:\task_pro`.

- **Environment blocker observed:** Shell execution (`run_command`) failed with `exec: "f:\\task_pro\\powershell": executable file not found in %PATH%`. Runtime verification (`pip install`, `pytest`, `npm install`, `npm run build`, live MongoDB seeding & API smoke tests) could not be executed in this session and should be run locally once `C:\Windows\System32\WindowsPowerShell\v1.0` is restored in `%PATH%`.

---

## Phase Checklist

### Phase 1 — Foundation & MongoDB Schema
- [x] Architecture & ER/Collection diagram (`architecture.md` artifact + `README.md`)
- [x] `.env.example`, `.gitignore`, `docker-compose.yml` (`mongo:7`, `redis:7-alpine`, backend, celery worker/beat, frontend)
- [x] MongoDB config, async Motor + sync PyMongo database manager (`app/core/database.py`)
- [x] Complete index definitions for all 31 collections (`app/core/indexes.py`)
- [x] Atomic yearly sequence generator (`PRV-TASK-YYYY-0001` & `PRV-ISS-YYYY-0001`) via `find_one_and_update`
- [x] Argon2id hashing, JWT access tokens, refresh token rotation helpers, RBAC permission matrix, validated upload store, audit logger
- [x] Idempotent MongoDB seed script (`app/scripts/seed.py`) with env-driven founder passwords, `"PRAVIZ — Company Establishment & Launch"` project, 10 task categories, 9 ticket categories, and 10 branded HTML email templates

### Phase 2 — Authentication, RBAC & Team Management
- [x] `app/modules/auth/router.py` (login, refresh rotation with family reuse revocation, logout, `/me`, profile update, password change)
- [x] `app/modules/users/router.py` (users CRUD, roles, departments, activation/deactivation, workload counts, directory)
- [x] `app/modules/projects/router.py` (projects, task categories, ticket categories, tags)
- [x] Frontend AuthContext, Axios silent refresh client, ThemeContext (light/dark), responsive `AppLayout`
- [x] Pages: `LoginPage`, `TeamManagementPage`, `ProfilePage`, `SettingsPage`

### Phase 3 — Task Management
- [x] `app/modules/tasks/router.py` (CRUD, archive/soft-delete, `PRV-TASK-YYYY-0001`, multi-assignee, subtasks, checklists, comments, validated attachment upload/download, time logs, approvals/revisions, reassignment, history, search/filters/pagination, `my`/`team`/`all` scopes)
- [x] Pages: `TasksListPage` (My Tasks & All Tasks), `CreateTaskPage`, `TaskDetailsPage`, `KanbanBoardPage`, `CalendarPage`

### Phase 4 — Issue Desk / Ticket Management
- [x] `app/modules/tickets/router.py` (CRUD, `PRV-ISS-YYYY-0001`, 9 categories, assignees, public comments + permission-gated internal notes, attachments, resolve, escalate, reopen, link/unlink tasks, history)
- [x] Pages: `IssueDeskPage`, `CreateIssuePage`, `IssueDetailsPage`

### Phase 5 — Email Notifications, Celery & Reminders
- [x] `app/modules/notifications/service.py` (non-blocking in-app + queued email notifications respecting user preferences)
- [x] `app/modules/notifications/router.py` (notifications list/read/read-all, preferences GET/PUT, email logs + manual retry)
- [x] `app/tasks/celery_app.py` & `app/tasks/email_tasks.py` (SMTP sender with backoff retry, hourly approaching/overdue reminders, failed email retry beat)
- [x] Page: `NotificationsPage` (in-app tab + email delivery logs tab with retry button)

### Phase 6 — Founder Dashboard, Reports & Audit History
- [x] `app/modules/reports/router.py` (founder dashboard KPIs, CTO vs COO domain breakdown, status/priority/category aggregations, team workload report, audit logs explorer)
- [x] Pages: `DashboardPage`, `ReportsPage`
- [x] Unit smoke tests (`backend/tests/test_core.py`)
- [ ] Run `pytest`, `npm run build`, MongoDB seed, and end-to-end API/UI checks *(queued — blocked on shell PATH)*
