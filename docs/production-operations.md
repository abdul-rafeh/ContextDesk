# ContextDesk Production Operations

## Architecture

Browser -> Next.js -> FastAPI -> Supabase PostgreSQL -> durable document jobs -> worker -> Supabase Storage -> embedding/generation providers.

The API, worker, and scheduler use the same backend codebase with separate process commands:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
python -m app.workers.document_processor
python -m app.workers.scheduler
```

PostgreSQL remains the source of truth for job state. Redis is included in Docker Compose for local production parity and future distributed rate-limit/queue acceleration, but job durability does not depend on Redis-only state.

## Deployment

Recommended path:

1. Deploy the frontend to Vercel.
2. Deploy API, worker, and scheduler as separate containers on ECS, Render, Railway, Fly.io, or a similar container platform.
3. Use Supabase PostgreSQL and private Supabase Storage.
4. Run Alembic migrations as a single release step before starting API and workers.
5. Protect `/metrics` by network policy or platform-level internal routing.

Do not run Alembic automatically from every API or worker instance.

## Health And Metrics

- `GET /api/v1/health/live`: process liveness.
- `GET /api/v1/health/ready`: bounded readiness check for database and required config.
- `GET /metrics`: Prometheus-style counters when `METRICS_ENABLED=true`.

Readiness never calls OpenAI.

## Jobs

Document upload completion creates a durable `document_processing_jobs` row. Workers claim queued jobs with row locks, process extraction and chunking through application services, then mark jobs completed, retry-scheduled, failed, or dead-lettered.

Admin endpoints:

- `GET /api/v1/organizations/{organization_id}/jobs`
- `GET /api/v1/organizations/{organization_id}/jobs/{job_id}`
- `POST /api/v1/organizations/{organization_id}/jobs/{job_id}/retry`

The scheduler recovers stale running jobs based on `JOB_STALE_AFTER_SECONDS`.

## Audit Logs

Owner endpoint:

- `GET /api/v1/organizations/{organization_id}/audit-logs`

Audit metadata is allowlisted and must not contain prompts, raw documents, vectors, signed URLs, JWTs, or API keys.

## Migration Release Process

```bash
cd apps/api
alembic upgrade head
```

Use `ALEMBIC_DATABASE_URL` or `DATABASE_MIGRATION_URL` for migration credentials. Rollbacks must be reviewed because data-shape migrations may lose operational metadata.

## Backup And Recovery

Use Supabase project backups and point-in-time recovery according to the selected Supabase plan. Test restores in staging. Storage object recovery depends on bucket/provider settings; do not assume deleted private objects are recoverable unless configured.

## Cost Controls

Primary cost drivers are embedding tokens, generation tokens, rebuild frequency, document chunk count, provider retries, and worker concurrency. Keep `WORKER_CONCURRENCY`, provider retry counts, context budgets, and rebuild rate limits bounded.
