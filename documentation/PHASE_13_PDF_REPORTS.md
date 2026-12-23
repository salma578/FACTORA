# Phase 13 PDF Reports

Phase 13 adds ReportLab PDF generation for verification and analytics reports.

## Implementation

- `backend/services/pdf_generator.py`: A4 ReportLab document generation
- `backend/services/report_service.py`: snapshot and saved-record report logic
- `backend/routes/report_routes.py`: PDF status and download endpoints
- `frontend/src/components/reports/DownloadReportButton.jsx`: download UI
- `frontend/src/services/reportService.js`: Blob download handling

## Verification

Live sample PDFs were generated and opened in the browser. The classical
verification report was 7926 bytes, the analytics report 5376 bytes, the
saved-verification report 6841 bytes, the live DistilBERT report 7915 bytes,
and the privacy-mode report 5916 bytes. Report options, preview, download,
privacy snapshots and mobile modal behavior were verified in the browser.
