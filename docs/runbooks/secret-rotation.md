# Secret Rotation

Rotate secrets through the deployment platform, not source control.

Scope:

- Supabase service key
- Database URLs
- Redis URL/password
- OpenAI API key
- Error-monitoring DSN when private

After rotation:

- Restart API, worker, and scheduler.
- Verify `/api/v1/health/ready`.
- Run a staging smoke test.
