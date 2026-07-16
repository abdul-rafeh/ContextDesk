# Migration Failure

Symptoms: Alembic release command fails.

Checks:

- Confirm migration credentials and network access.
- Review the exact failing revision.
- Ensure only one migration process is running.

Safe actions:

- Block API/worker rollout until migration succeeds.
- Restore from backup only after assessing data impact.
