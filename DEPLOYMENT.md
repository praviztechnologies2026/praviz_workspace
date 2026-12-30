# Deployment Guide — GitHub + MongoDB Atlas + Vercel

> **PRAVIZ WORKSPACE** — *"Work Smart. Learn Better. Grow Together."*

Because shell access is unavailable in the authoring environment, run the Git commands below from your local Windows terminal in `f:\task_pro`.

---

## 1. Push Code to GitHub

Ensure `.env` is **never** committed (already ignored by `.gitignore`).

```powershell
cd f:\task_pro

# Optional: remove unused legacy Phase 1 MySQL/Alembic files before committing
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue `
  backend\alembic, backend\alembic.ini, `
  backend\app\models\identity.py, backend\app\models\project.py, `
  backend\app\models\task.py, backend\app\models\ticket.py, `
  backend\app\models\notification.py, backend\app\models\sequence.py

git init
git add .
git status   # Confirm .env is NOT listed
git commit -m "feat: PRAVIZ WORKSPACE full stack (MongoDB + FastAPI + React)"
git branch -M main
git remote add origin https://github.com/<your-org-or-user>/<your-repo>.git
git push -u origin main
```

---

## 2. Set Up MongoDB Atlas (Database)

1. Create a free M0 cluster on [MongoDB Atlas](https://www.mongodb.com/atlas).
2. Create a database user and save the password.
3. Under **Network Access**, allow access from your backend host (for Vercel serverless, allow `0.0.0.0/0`).
4. Copy the connection string:
   ```text
   mongodb+srv://<user>:<password>@<cluster>.mongodb.net/?retryWrites=true&w=majority
   ```
5. Seed your Atlas database **once** from your local machine:
   ```powershell
   cd f:\task_pro\backend
   $env:MONGODB_URI="mongodb+srv://<user>:<password>@<cluster>.mongodb.net/?retryWrites=true&w=majority"
   $env:MONGODB_DB_NAME="praviz_workspace"
   $env:SEED_CTO_PASSWORD="<strong-password-10+-chars>"
   $env:SEED_COO_PASSWORD="<strong-password-10+-chars>"
   $env:SEED_ADMIN_PASSWORD="<strong-password-10+-chars>"
   python -m app.scripts.seed
   ```

---

## 3. Deploy Frontend on Vercel

1. Go to [Vercel](https://vercel.com) → **Add New → Project** → import your GitHub repository.
2. Configure:
   - **Root Directory:** `frontend`
   - **Framework Preset:** `Vite`
   - **Build Command:** `npm run build`
   - **Output Directory:** `dist`
3. Add Environment Variable:
   - `VITE_API_BASE_URL` = `https://<your-backend-domain>/api/v1`
4. Click **Deploy**. (`frontend/vercel.json` handles SPA rewrites so routes like `/tasks`, `/kanban`, and `/issues/:id` work on page reload.)

---

## 4. Deploy Backend

### Option A — Deploy FastAPI on Vercel (`backend/`)
1. Create a **second Vercel project** from the **same** GitHub repository.
2. Set **Root Directory:** `backend` (`backend/vercel.json` + `backend/api/index.py` are already configured).
3. Add Environment Variables:
   - `APP_ENV=production`
   - `APP_BASE_URL=https://<your-frontend>.vercel.app`
   - `CORS_ORIGINS=https://<your-frontend>.vercel.app`
   - `MONGODB_URI=mongodb+srv://...`
   - `MONGODB_DB_NAME=praviz_workspace`
   - `JWT_SECRET_KEY=<64-char-random-secret>`
   - `COOKIE_SECURE=true`
   - `COOKIE_SAMESITE=none`
   - `EMAIL_ENABLED=false` (or `true` with `SMTP_*` env vars)
   - `UPLOAD_DIR=/tmp/praviz_uploads` *(see limitation below)*

> **Important Serverless Limitations on Vercel:**
> - **Celery Worker & Beat** (background SMTP retry queue & hourly deadline/overdue reminders) do **not** run on Vercel serverless functions.
> - **Local file uploads** written to `/tmp` on Vercel are ephemeral and cleared between cold starts.
> - For full persistent file uploads + continuous Celery/Redis reminders, host the backend (`backend/`) on **Render**, **Railway**, or **Fly.io** (using your `backend/Dockerfile` + Upstash Redis / managed Redis + S3/R2 object storage).

### Option B — Full Backend on Render / Railway (Recommended for Celery + Persistence)
- Point Render/Railway to `backend/` using `backend/Dockerfile`.
- Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
- Add the same environment variables above, attach a persistent disk for `UPLOAD_DIR=/app/storage/uploads`, and run separate worker/beat services for Celery if using Redis reminders.

---

## 5. Post-Deploy Verification
- Backend health: `https://<your-backend-domain>/health` → `"ok"`
- MongoDB probe: `https://<your-backend-domain>/api/v1/health/db` → `"mongodb_connected"`
- Frontend: `https://<your-frontend>.vercel.app` → sign in, refresh the browser on `/tasks` or `/kanban`, confirm no CORS or cookie errors in DevTools.
- **Remember:** After deploying both projects, update `VITE_API_BASE_URL` on the frontend and `CORS_ORIGINS` + `APP_BASE_URL` on the backend to match the final HTTPS domains, then redeploy.
