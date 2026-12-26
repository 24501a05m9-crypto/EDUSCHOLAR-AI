# EduScholar AI — Frontend (React + Vite)

Responsive React + Vite frontend for **EduScholar AI**, integrated with the FastAPI + MongoDB Atlas backend.

## Setup

```powershell
cd "frontend"
Copy-Item .env.example .env
npm install
```

Configure `VITE_API_BASE_URL` in `.env` (defaults to `http://127.0.0.1:8000/api/v1`).

## Run Development Server

```powershell
npm run dev
```

## Production Build

```powershell
npm run build
npm run preview
```

## Routes

- **Public:** `/`, `/about`, `/scholarships`, `/scholarships/:scholarshipId`, `/login`, `/register`
- **Student (`STUDENT`):** `/student/dashboard`, `/student/profile`, `/student/eligibility`, `/student/saved`, `/student/applications`
- **Admin (`ADMIN`):** `/admin`, `/admin/users`, `/admin/institutions`, `/admin/scholarships`, `/admin/applications`, `/admin/audit-logs`
