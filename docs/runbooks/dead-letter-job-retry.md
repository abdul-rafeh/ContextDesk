# Dead-Letter Job Retry

Symptoms: job status is `dead_lettered`.

Checks:

- Inspect `last_error` and `last_error_message`.
- Verify the underlying document still belongs to the same organization.
- Fix configuration or provider issues before retrying.

Safe actions:

- Admins may call `POST /api/v1/organizations/{organization_id}/jobs/{job_id}/retry`.

Data integrity: retry reuses the existing job and does not allow arbitrary payload edits.
