# Redis Unavailable

Symptoms: local Compose marks Redis unhealthy, future distributed rate limits fail, or queue acceleration is unavailable.

Checks:

- `docker compose ps redis`
- `docker compose logs redis`
- Confirm `REDIS_URL` points to the intended environment.

Safe actions:

- Restart Redis.
- Keep document processing running from PostgreSQL-backed jobs while Redis is restored.

Data integrity: Redis is not the durable source of truth for processing jobs.
