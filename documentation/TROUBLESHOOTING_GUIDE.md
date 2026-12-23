# FACTORA troubleshooting

## Backend unreachable

- Run `scripts\check_services.ps1`.
- Start `scripts\start_backend.ps1`.
- Verify port 5000 is not occupied.

## Frontend unreachable

- Start `scripts\start_frontend.ps1`.
- Verify `http://127.0.0.1:5173`.

## MongoDB unavailable

- Check `Get-Service MongoDB`.
- Start the MongoDB Windows service if necessary.
- Run `/api/database/status`.
- Predictions can continue even if history storage fails.

## News API unavailable

- Verify `NEWS_API_KEY` in project-root `.env` without printing or sharing it.
- Check `/api/news/status`.
- AI prediction remains available during News API failures.

## DistilBERT unavailable

- Verify `models\distilbert\` contains weights and tokenizer files.
- Use the selected classical model fallback.
- `/api/verify` must disclose fallback status.

## History not saved

- Check `history_saved` and `history_warning`.
- Verify MongoDB and `/api/database/status`.
- Confirm `save_history=true`.

## No frontend data

- Check browser console for network errors.
- Confirm CORS origins include the React origin.
- Confirm `VITE_API_BASE_URL=http://127.0.0.1:5000`.
