# Database Connection Exhaustion

Symptoms: readiness reports database errors, asyncpg pool timeouts, or Supabase connection limits are reached.

Checks:

- Review `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, and worker replica counts.
- Check Supabase database connection metrics.
- Verify API and worker are not both over-provisioned.

Safe actions:

- Reduce worker concurrency or replicas.
- Use Supabase pooler settings appropriate for runtime traffic.
- Keep migrations on a separate release command.
