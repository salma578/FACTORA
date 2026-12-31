# FACTORA news provider setup

FACTORA supports two selectable news retrieval providers:

- `newsapi`: local development only. The NewsAPI Developer plan is not suitable
  for public production use.
- `gdelt`: public deployment. The GDELT Project's terms allow commercial use
  without a fee and require attribution with a link to
  [gdeltproject.org](https://www.gdeltproject.org/).

Production configuration rejects `NEWS_PROVIDER=newsapi`. The Render Blueprint
selects `gdelt`; `.env.example` selects `newsapi` for local development.

## Configuration

```text
NEWS_PROVIDER=newsapi
NEWS_ENABLED=true
NEWS_API_KEY=
NEWS_API_BASE_URL=https://newsapi.org/v2
NEWS_API_TIMEOUT=15
NEWS_API_MAX_RESULTS=20
NEWS_API_LOOKBACK_DAYS=30
NEWS_API_LANGUAGE=en
NEWS_API_CACHE_TTL=900
NEWS_API_RETRIES=2
NEWS_API_CACHE_MAX_SIZE=128
```

For a deployment using GDELT, set `NEWS_PROVIDER=gdelt` and do not configure a
NewsAPI key. `NEWS_ENABLED` controls retrieval for either provider;
`NEWS_API_ENABLED` remains a backward-compatible alias. The timeout, result
limit, retry, and cache settings are shared with the selected provider.

If a NewsAPI credential was exposed, revoke it with NewsAPI before using a
replacement for local development. Enter replacement credentials only in the
ignored local `.env` file or a hosting provider's secret manager. Never put
them in a URL, source file, test fixture, or Git commit. FACTORA does not
return the key from its status endpoint. When local NewsAPI retrieval is used,
FACTORA sends the credential in the `X-Api-Key` header rather than the URL, as
recommended by NewsAPI.

## GDELT DOC API behavior and limits

- The DOC API searches the most recent three months; older date ranges are
  rejected by FACTORA rather than silently changed.
- GDELT's documentation allows up to 250 article records per request. FACTORA
  applies its configured, smaller result limit.
- Search results are article metadata and publisher links, not full article
  text. The article itself must be reviewed at its source.
- GDELT has no editorial category filter in this integration. The existing
  topic/category selection is treated as a keyword search. Country filtering
  uses GDELT source-country codes (common ISO country-code variants are mapped).
- GDELT requests are serialized to at least six seconds apart, including
  retries. Responses are cached in a bounded 128-entry cache for 15 minutes,
  and concurrent identical searches share one request.
- Transient network/5xx errors use bounded retries. HTTP 429 honors
  `Retry-After` when present and places the provider into a shared cooldown;
  absent a header, the cooldown is 30 seconds. Cooldowns are capped at 15
  minutes, and requests during cooldown fail quickly rather than adding load.
- GDELT's documentation reviewed here does not establish an uptime SLA or a
  fixed per-application quota.
- Related coverage and metadata are context, never proof that a claim is true.
  Evidence labels and relevance scores remain heuristic.

GDELT's public documentation:

- [DOC API overview and parameters](https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/)
- [Terms of use and attribution](https://www.gdeltproject.org/about.html)
- [Supported source languages](https://data.gdeltproject.org/api/v2/guides/LOOKUP-LANGUAGES.TXT)
- [Source-country codes](https://data.gdeltproject.org/api/v2/guides/LOOKUP-COUNTRIES.TXT)

## Verify configuration

Start Flask and check the provider status without making an external request:

```powershell
Invoke-RestMethod http://127.0.0.1:5000/api/news/status
```

GDELT is reported as configured without a key. A successful status response
does not prove that GDELT is reachable. This workspace's live endpoint request
timed out; mocked tests verify request construction, normalization, caching,
and error handling but cannot establish live service availability.

The credentialed NewsAPI integration test is opt-in. Only run it after rotating
any exposed key and setting `FACTORA_ENABLE_LIVE_NEWS_TESTS=true` in a trusted
local environment. It is excluded from default automated test runs.
