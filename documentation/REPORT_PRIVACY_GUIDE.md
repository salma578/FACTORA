# PDF Report Privacy

User history preference is respected. When history storage is disabled, report
downloads use a server-issued temporary snapshot. Snapshots are in memory,
expire after 30 minutes, and are not inserted into MongoDB.

Saved verification reports use existing MongoDB records and do not rerun model
inference or News API retrieval. Article content is included only when a preview
was retained according to privacy settings.
