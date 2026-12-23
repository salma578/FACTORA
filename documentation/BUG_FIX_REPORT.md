# FACTORA Bug Fix Report

| ID | Severity | Issue | Root cause | Fix | Status |
|---|---|---|---|---|---|
| BUG-14-001 | High | Unsaved report snapshots could return verification-not-found | Saved-ID branch ran before snapshot lookup | Snapshot lookup now takes precedence | Fixed |
| BUG-14-002 | Medium | PDF preview/download runtime referenced stale helper | `download` helper was removed but component call remained | Direct Blob preview/download implementation | Fixed |
| BUG-14-003 | Medium | Analytics tests reused stale database manager | Analytics service was not rebound when app manager changed | Service rebinding on active manager | Fixed |
| BUG-14-004 | Medium | 1024px and 375px horizontal overflow | Intrinsic chart/table and navigation widths | Added overflow and intrinsic-size constraints | Fixed |
| BUG-14-005 | Low | Example environment enabled debug mode | `.env.example` used FLASK_DEBUG=1 | Changed to FLASK_DEBUG=0 | Fixed |
| BUG-14-006 | Medium | Expensive operations lacked resource protection | No request-level limiting | Added bounded in-memory rate limiter | Fixed |
