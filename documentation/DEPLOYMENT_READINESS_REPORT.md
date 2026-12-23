# FACTORA Deployment Readiness Report

## Development commands

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements.txt
python backend\app.py
cd frontend
npm install
npm run dev
```

Local URLs:

- Website: `http://127.0.0.1:5173`
- Backend: `http://127.0.0.1:5000`
- Health: `http://127.0.0.1:5000/api/health`

Local Waitress verification:

```powershell
python -c "from waitress import serve; from backend.app import app; serve(app,host='127.0.0.1',port=5001)"
```

## Readiness

Ready for local single-user use. Public deployment is pending authentication,
production secret handling, a multi-user history authorization model, and a
final external environment deployment review.
