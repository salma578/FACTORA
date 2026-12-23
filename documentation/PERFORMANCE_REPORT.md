# FACTORA Phase 15 Performance Report

Measured in the existing local Windows environment:

| Operation | Result |
|---|---|
| Classical ML repeated inference | Median 6.723 ms after loading |
| DistilBERT CPU inference | Median 48.178 ms |
| MongoDB ping | Median 0.492 ms |
| Analytics API | Median 47.937 ms |
| Analytics PDF | Median 43.668 ms |
| Verification with explanation | Median 894.355 ms |
| Repeated classical load | 20/20 HTTP 200 |
| Limited concurrent load | 4/4 HTTP 200 |
| History/analytics repeated load | 10/10 HTTP 200 |

The frontend production assets measured 836,520 bytes across JavaScript and
CSS files.
