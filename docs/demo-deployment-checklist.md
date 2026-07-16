# Demo Deployment Checklist

Use this checklist before sharing ContextDesk publicly.

## GitHub README

- README opens with the project value proposition.
- Architecture diagram is visible near the top.
- Demo walkthrough is linked.
- Production operations are linked.
- Known limitations are explicit.

## Hosted Demo

- Frontend deployed to Vercel or equivalent.
- API deployed as a container service.
- Worker deployed as a separate service.
- Scheduler deployed as a separate service or scheduled job.
- Supabase project is separate from personal/dev data.
- Storage bucket is private.
- Demo data is safe and synthetic.

## Environment

- No secrets committed.
- Production values are injected by hosting platform.
- `NEXT_PUBLIC_` variables contain only browser-safe values.
- `OPENAI_API_KEY` exists only on backend/worker services.
- CORS allows only the deployed frontend origin.

## Demo Data

- One demo organization.
- One or two small policy documents.
- Documents are processed and embedded.
- Questions are pre-tested.
- Conversation flow is ready.

## Recording

- Browser zoom at 100% or 110%.
- Hide terminal secrets.
- Keep the walkthrough under 2 minutes.
- Show citations clearly.
- Mention tenant isolation and production operations.

## Final Smoke

```bash
BASE_URL=https://your-api.example.com ./scripts/smoke.sh
```

Verify:

- `/api/v1/health/live`
- `/api/v1/health/ready`
- Auth flow
- Upload flow
- Worker processing
- Semantic search
- Grounded answer
- Conversation follow-up
