# 🚀 SmartDomain — Production Deployment Guide (Render + Vercel)

Follow these steps to deploy **SmartDomain** safely using **Supabase**, **Pinecone**, **Render** (Backend), and **Vercel** (Frontend).

---

## 1. Supabase Setup (Database & Auth)
1. Open your Supabase project → **SQL Editor** → run [supabase/schema.sql](supabase/schema.sql).
2. Go to **Authentication → URL Configuration**:
   - **Site URL**: `https://your-app.vercel.app`
   - **Redirect URLs**: `https://your-app.vercel.app/**`
3. Copy from **Project Settings → API**:
   - `SUPABASE_URL`
   - `SUPABASE_ANON_KEY` (or Publishable key)
   - `SUPABASE_SERVICE_KEY` (or Secret key — backend only)
   - `SUPABASE_JWT_SECRET` (Legacy JWT secret if using HS256)

---

## 2. Pinecone Setup (Vector Database)
1. Your index `smart-domain-index` is configured (`PINECONE_INDEX_NAME=smart-domain-index`).
2. Ensure its **Dimensions** match your embedding provider:
   - `1024` for **Voyage AI** (`voyage-02` / `voyage-3`, default)
   - `1536` for **OpenAI** (`text-embedding-3-small`)
3. Copy your `PINECONE_API_KEY`.

---

## 3. Backend Deployment (Render Free Tier)
This repository includes a [render.yaml](render.yaml) Blueprint using [backend/Dockerfile](backend/Dockerfile) configured for Render's **Free** plan.

> [!NOTE]
> Render's Free tier does not include persistent disks and spins down after 15 minutes of inactivity (~30–50s cold start). Your bots, conversations, leads, and vectors remain safely persisted in **Supabase** and **Pinecone**, while local `/app/uploads` files and `knowledge_graph.db` reset on redeploy/restart (you can click **Rebuild Graph** anytime from the dashboard).

1. In Render, click **New → Blueprint** (or **New → Web Service** with Root Directory `backend` and Runtime `Docker`, Plan `Free`).
2. Set these **Environment Variables** in Render:
   - `ENVIRONMENT`: `production`
   - `SQLITE_DB_PATH`: `/app/data/smartdomain.db`
   - `UPLOADS_DIR`: `/app/uploads`
   - `BACKEND_URL`: `https://your-api.onrender.com`
   - `FRONTEND_URL`: `https://your-app.vercel.app`
   - `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_KEY`, `SUPABASE_JWT_SECRET`
   - `PINECONE_API_KEY`, `PINECONE_INDEX_NAME=smart-domain-index`
   - `VOYAGE_API_KEY` (or `OPENAI_API_KEY` for embeddings)
   - `GEMINI_API_KEY` / `OPENROUTER_API_KEY` / `ANTHROPIC_API_KEY`
   - `WIDGET_JWT_SECRET`: random string (>= 32 chars)
   - `API_KEY_ENCRYPTION_KEY`: Fernet/random string (>= 16 chars, used to encrypt user-saved provider keys)
3. Verify health check: `GET https://your-api.onrender.com/health` returns `{"status":"ok",...}`.

---

## 4. Frontend Deployment (Vercel)
1. Import the repository in **Vercel** and set **Root Directory** to `frontend`.
2. Set **Environment Variables** in Vercel:
   - `NEXT_PUBLIC_API_URL`: `https://your-api.onrender.com`
   - `NEXT_PUBLIC_APP_URL`: `https://your-app.vercel.app`
   - `NEXT_PUBLIC_SUPABASE_URL`: your Supabase project URL
   - `NEXT_PUBLIC_SUPABASE_ANON_KEY`: your Supabase anon/publishable key
3. Deploy and confirm login works at `https://your-app.vercel.app/login`.

---

## 5. Post-Deploy Security Checklist
- Every bot's **Allowed Origins** should list exact website origins (e.g. `https://example.com`) rather than `*`.
- Admin/Graph API routes enforce Supabase JWT authentication and restrict CORS to `FRONTEND_URL`.
- `/api/widget/init` and `/api/chat` enforce rate limiting, `is_active`, domain whitelisting, and origin-bound short-lived widget JWTs.
- URL ingestion blocks `localhost`, private networks, and cloud metadata IPs (SSRF protection).
