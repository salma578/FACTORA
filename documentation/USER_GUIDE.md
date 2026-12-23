# FACTORA user guide

## Start the application

Start Flask:

```powershell
.\.venv\Scripts\Activate.ps1
python backend\app.py
```

Start React:

```powershell
cd frontend
npm run dev
```

Open `http://127.0.0.1:5173`.

## Verify a news claim

1. Open **Verify News**.
2. Enter a headline and/or article.
3. Select an available model or automatic selection.
4. Choose explanation and history options.
5. Select **Analyze and Verify**.

The result separates:

- AI prediction and confidence
- Retrieved news evidence
- Explanation
- Linguistic descriptive statistics
- History storage status

AI confidence is not factual certainty.

## Browse live news

Open **Live News** to retrieve available headlines. Use category/country filters
or search. **Verify This News** populates the verification form.

## Manage history

Open **History** to search, filter, sort, page, open details, bookmark, or delete
saved records. Open **Bookmarks** for bookmarked records.

## Compare models

Open **AI Models** to view actual measured model metrics and available model
descriptions.

## Settings

The Settings page stores only non-sensitive UI preferences in localStorage:

- Theme
- Default model
- Explanation preference
- Save-history preference

API keys and database credentials are never stored in browser storage.

## Download PDF reports

Open a verification result and use **Download PDF Report**. Configure report
sections, then choose Preview or Download PDF. Reports are also available from
saved Verification Details, History records and the Analytics page. Article
content follows the existing privacy preference and the disclaimer is always
included.
