# Provider Rate Limited

Symptoms: embedding or generation jobs fail with provider/rate-limit categories.

Checks:

- Confirm provider quota and billing.
- Review retry counts and rate-limit settings.
- Inspect failed jobs and generation errors without logging prompts or chunk content.

Safe actions:

- Lower worker concurrency.
- Increase backoff settings.
- Retry dead-lettered jobs after provider capacity is restored.
