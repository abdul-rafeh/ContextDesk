# Failed Deployment Rollback

Symptoms: readiness fails after deployment, containers crash, or smoke tests fail.

Safe actions:

- Roll back to the previous container image.
- Do not automatically downgrade database migrations without review.
- If a migration failed before completion, rerun the release job after fixing the issue.
