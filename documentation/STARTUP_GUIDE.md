# FACTORA startup guide

## Prerequisites

- Python virtual environment in `.venv`
- Node.js and npm
- MongoDB Community Server 9.0.9 for history
- News API key in project-root `.env` for live retrieval

## Start with PowerShell scripts

From the project root:

```powershell
.\scripts\start_factora.ps1
```

This opens separate Flask and Vite processes.

Start individually:

```powershell
.\scripts\start_backend.ps1
.\scripts\start_frontend.ps1
```

Check services:

```powershell
.\scripts\check_services.ps1
```

Stop FACTORA processes:

```powershell
.\scripts\stop_factora.ps1
```

## Direct commands

Backend:

```powershell
.\.venv\Scripts\Activate.ps1
python backend\app.py
```

Frontend:

```powershell
cd frontend
npm run dev
```

URLs:

- React: `http://127.0.0.1:5173`
- Flask: `http://127.0.0.1:5000`
- Health: `http://127.0.0.1:5000/api/health`
