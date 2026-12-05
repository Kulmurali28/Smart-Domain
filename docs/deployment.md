# Deployment Guide

Follow [DEPLOYMENT.md](../DEPLOYMENT.md) for the full **Render + Vercel + Supabase + Pinecone** production setup.

## Quick Architecture Summary
- **Frontend**: Next.js 16 on **Vercel** (`frontend/` root directory)
- **Backend**: FastAPI + Playwright/Crawl4AI Docker container on **Render** (`render.yaml` / `backend/Dockerfile`) with persistent disk at `/app/storage`
- **Database & Auth**: **Supabase** (`supabase/schema.sql`)
- **Vector Store**: **Pinecone Serverless** (`PINECONE_INDEX_NAME`)

## Local Development
1. **Backend**:
   ```bash
   cd backend
   pip install -r requirements.txt
   playwright install chromium
   uvicorn main:app --reload --port 8000
   ```
2. **Frontend**:
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
