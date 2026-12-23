# FACTORA Phase 11 end-to-end test report

## Automated tests

Backend and integration suite:

```text
Ran 56 tests
OK
```

The suite includes actual ML/DL inference, database integration, XAI,
News API mocked/live tests, fallback, privacy, and unified verification tests.

Frontend suite:

```text
2 tests passed
```

Frontend lint passed and the production build passed.

## Live browser verification

An actual browser verification submitted:

- Headline: City council announces a new public transport development plan
- Article: public meeting review and community feedback example
- Explanation: enabled
- Related-news retrieval: enabled
- History: enabled

Observed result:

- Actual model: DistilBERT
- Classification: potentially_real
- Confidence: 100% in the browser display
- Evidence status: related_coverage_only
- Retrieved relevant sources: 3
- History: saved successfully
- Explanation was returned by the unified contract

The browser also confirmed:

- Live News page returned real News API articles.
- Theme switching changed the root theme.
- Model comparison route loaded.
- 390px viewport had no horizontal overflow.
- Mobile navigation opened.

## Remaining limitations

- Browser confidence display is model confidence, not factual truth.
- News API coverage and article relevance are heuristic.
- DistilBERT explanation is CPU token occlusion and can be slow.
- Public deployment requires authentication and access controls.

## Phase 14 actual checks

- Backend suite: 78 tests passed.
- Frontend suite: 4 tests passed.
- Frontend lint and production build passed.
- Live News API latest-news call returned HTTP 200 and one article.
- MongoDB ping median: 0.492 ms.
- Classical ML median: 6.723 ms after one lazy-load run.
- DistilBERT median CPU inference: 48.178 ms.
- Analytics median API response: 47.937 ms.
- Analytics PDF median generation: 43.668 ms.
- Waitress health endpoint returned HTTP 200 on port 5001.
- Responsive browser probes found no horizontal overflow at 320, 375, 425,
  768, 1024, 1440 and 1920 pixels.
- Privacy-mode report snapshots were generated without permanent history
  storage.
- A real DistilBERT browser verification returned `potentially_real`,
  `distilbert`, explanation output and a saved-history link.
- The saved record was bookmarked, appeared in the Bookmarks page, and was
  removed successfully.
- The named browser test verification was deleted after testing.
