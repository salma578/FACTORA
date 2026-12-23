# FACTORA frontend architecture

## Stack

- React 19
- Vite
- React Router
- Lucide React icons
- Recharts
- CSS variables and responsive CSS
- Vitest and Testing Library

## Routing

The frontend uses `BrowserRouter` and route-based lazy loading:

- `/`: Home
- `/verify`: News verification
- `/live-news`: News API latest/search
- `/history`: Verification history
- `/history/:verificationId`: Saved verification details
- `/bookmarks`: Bookmarked records
- `/models`: Actual model metrics
- `/about`: Project information
- `/settings`: Local preferences
- `*`: Custom 404

## API integration

`src/services/api.js` centralizes request handling, JSON parsing, timeout
handling, and error messages. The base URL is configured by
`VITE_API_BASE_URL`.

No API key or MongoDB URI is exposed through Vite variables.

## Theme

`ThemeContext` supports light, dark, and system modes. The selected mode is
stored in localStorage. CSS variables apply the theme across pages and charts.

## Components

Reusable components include:

- `AppLayout`
- `Logo`
- `ExplanationPanel`
- `FeatureContributionChart`
- `HighlightedArticle`
- `HistoryFilters`
- `HistoryTable`
- `HistoryPagination`
- `VerificationDetails`
- `FeedbackForm`
- `DatabaseStatus`

## Pages

The pages connect to actual backend APIs:

- Home: health, models, history count
- Verify: `/api/verify`, `/api/explain`, `/api/analyze/text`
- Live News: `/api/news/latest`, `/api/news/search`
- History: `/api/history`, database status
- Details: `/api/history/<id>`
- Bookmarks: history with bookmark filter
- Models: `/api/model-comparison`
- Settings: local preferences and backend status

## Performance

Pages are lazy-loaded. News images use lazy loading. API requests use bounded
timeouts. Charts are only rendered when actual metric data exists.
