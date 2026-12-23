# News API setup for Phase 7

FACTORA uses the News API Everything and Top Headlines endpoints. The API key
is read only from the local `.env` file and is never returned by the backend.

## One-time account setup

1. Create a News API account at `https://newsapi.org/`.
2. Obtain your API key from the account dashboard.
3. Add this line to the project-root `.env` file:

```text
NEWS_API_KEY=your_key_here
```

Do not paste the key into source code, React files, documentation, or Git
commits. `.env` is excluded by `.gitignore`.

## Configuration

The following variables are supported:

```text
NEWS_API_KEY=
NEWS_API_BASE_URL=https://newsapi.org/v2
NEWS_API_TIMEOUT=15
NEWS_API_MAX_RESULTS=20
NEWS_API_LOOKBACK_DAYS=30
NEWS_API_LANGUAGE=en
NEWS_API_CACHE_TTL=900
NEWS_API_ENABLED=true
NEWS_API_RETRIES=2
NEWS_API_CACHE_MAX_SIZE=128
```

The backend validates that the base URL uses HTTPS and the trusted
`newsapi.org` host.

## Plan restrictions

News API plan restrictions can limit:

- Available countries and categories.
- Search date ranges.
- Historical article availability.
- Request quotas and rate limits.
- Article content length and availability.

The current implementation describes live retrieval as available coverage,
not instantaneous or complete news verification.

## Verify configuration

After adding a key, start Flask and check:

```powershell
Invoke-RestMethod http://127.0.0.1:5000/api/news/status
```

The status endpoint does not consume an external API request.

Run the live integration test:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_news_phase7.NewsPhase7Tests.test_live_news_api_integration -v
```

The test is skipped while `NEWS_API_KEY` is absent. A passing live test
confirms that the configured key can retrieve external articles.
