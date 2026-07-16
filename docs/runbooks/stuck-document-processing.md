# Stuck Document Processing

Symptoms: jobs remain `processing` with old `heartbeat_at` or `locked_at`.

Checks:

- Run `GET /api/v1/organizations/{organization_id}/jobs?status=processing`.
- Compare timestamps to `JOB_STALE_AFTER_SECONDS`.

Safe actions:

- Run `python -m app.workers.scheduler --once`.
- Retry dead-lettered jobs from the operations API.
