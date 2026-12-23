# FACTORA Performance Benchmarks

Measured on the existing Windows laptop in the local environment.

| Operation | Median | Observed range |
|---|---:|---:|
| Classical ML repeated inference | 6.723 ms | 4.745-3033.787 ms |
| DistilBERT repeated CPU inference | 48.178 ms | 42.621-11622.964 ms |
| Analytics API | 47.937 ms | 43.306-11518.772 ms |
| MongoDB ping | 0.492 ms | 0.434-13.895 ms |
| Analytics PDF | 43.668 ms | 39.796-58.459 ms |
| Verification with explanation | 894.355 ms | 752.142-3295.965 ms |
| Limited 20-request classical load | 20/20 HTTP 200 | Controlled local test |
| Limited 4-thread classical load | 4/4 HTTP 200 | Controlled local test |
| Repeated history/analytics requests | 10/10 HTTP 200 | 5 history + 5 analytics |

The first values in some ranges include lazy model loading. Production frontend
asset size was 836,520 bytes across JavaScript and CSS assets.

No before/after comparison is claimed because pre-hardening measurements were
not available for every optimization.
