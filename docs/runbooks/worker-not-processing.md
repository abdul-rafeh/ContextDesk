# Worker Not Processing

Symptoms: documents remain `queued_for_processing`, jobs remain pending, or queue delay grows.

Checks:

- Confirm the worker process is running: `python -m app.workers.document_processor --once`.
- Check `/api/v1/health/ready` on the API.
- Inspect `GET /api/v1/organizations/{organization_id}/jobs?status=pending`.
- Verify Supabase database connectivity and Storage credentials.

Safe actions:

- Restart the worker container.
- Run `python -m app.workers.scheduler --once` to recover stale running jobs.
- Retry failed/dead-lettered jobs through the admin retry endpoint.

Data integrity: do not manually edit document status without reviewing the related job row.
