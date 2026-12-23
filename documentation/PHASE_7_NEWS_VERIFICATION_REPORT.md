# FACTORA Phase 7 news verification report

## Status

Phase 7 is complete. A real News API key is configured locally, the live
integration test succeeded, and live search, latest-news, and verification
endpoints were exercised.

## Implemented

- Environment-backed News API configuration.
- News API status, search, verification, and latest-news routes.
- Intelligent heuristic query generation.
- News API timeout, controlled retries, and error mapping.
- Article normalization, URL validation, duplicate removal, and timestamp
  normalization.
- In-memory cache with configurable TTL and size.
- TF-IDF/cosine, keyword, entity, and date matching relevance scores.
- Cautious supporting/conflicting/related/insufficient evidence categories.
- Combined AI prediction and evidence verification workflow.
- Verification unavailable behavior when News API is absent or unreachable.
- Minimum React verification demonstration.
- Mocked unit tests and a live test that runs only with a real key.

## Verification performed

The full project test suite passed:

```text
Ran 37 tests
OK
```

The live News API integration test now runs because the project-root `.env`
contains a configured key.

The React frontend build and lint passed:

```text
npm run build: passed
npm run lint: passed
```

The `/api/verify` endpoint was tested with a live key and returned:

- An actual local DistilBERT prediction.
- `evidence_status: related_coverage_only`.
- One relevant article from one distinct source.
- `news_api_availability.availability_status: available`.
- No fabricated article content.

## Actual live API evidence

The live integration test succeeded. A live `/api/news/search` request returned
5 articles, `/api/news/latest` returned 3 articles, and `/api/verify` returned
a real `related_coverage_only` evidence status with one relevant article and
one distinct source.

## Methodology limitations

- Search query generation and relevance scoring are heuristic.
- News API may return descriptions or truncated excerpts rather than complete
  articles.
- Supporting/conflicting classifications are cautious text-based assessments,
  not factual verdicts.
- Publisher credibility is not scored.
- Agreement between models or sources does not prove truth.
- The current service uses in-memory caching only.

## Completion

The live key remains local to `.env`, is excluded from Git, and is never
returned by API responses. Phase 7 completion criteria are satisfied.
