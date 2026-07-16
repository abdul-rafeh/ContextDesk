# ContextDesk Demo Walkthrough

Use this script for a 2-minute portfolio demo or screen recording.

## Setup

Start the stack:

```bash
docker compose up --build api worker scheduler redis web
```

Apply migrations if needed:

```bash
cd apps/api
alembic upgrade head
```

For a low-cost demo, use fake providers:

```bash
EMBEDDING_PROVIDER=fake
GENERATION_PROVIDER=fake
```

For a live AI demo, configure `OPENAI_API_KEY`, `EMBEDDING_PROVIDER=openai`, and `GENERATION_PROVIDER=openai`.

## Demo Script

1. Open the landing page.
   - Say: “ContextDesk is a multi-tenant AI knowledge support platform for internal company documents.”

2. Sign in.
   - Show Supabase-backed auth and the authenticated dashboard.

3. Create or select an organization.
   - Say: “All documents, retrieval, conversations, and citations are scoped to this organization.”

4. Upload a small policy document.
   - Use a PDF, TXT, Markdown, or DOCX file.
   - Show the private upload flow and document status.

5. Show processing status.
   - Say: “Upload completion creates a durable processing job. A separate worker extracts and normalizes text, then chunks it.”

6. Generate embeddings.
   - Show embedding status and explain that raw vectors are never exposed in normal API responses.

7. Run semantic search.
   - Ask: “What is the vacation policy?”
   - Show retrieved source passages and similarity metadata.

8. Ask a grounded question.
   - Show the answer with citations.
   - Say: “The backend validates citation source IDs before returning the answer.”

9. Continue in conversations.
   - Ask a follow-up like “What about contractors?”
   - Show persistent messages and citations.

10. Show production operations.
    - Open `/api/v1/health/live`, `/api/v1/health/ready`, and `/metrics`.
    - Mention job retry, audit logs, Docker, CI, and runbooks.

## Good Demo Document

Use [docs/demo/acme-employee-handbook.md](demo/acme-employee-handbook.md), a synthetic policy file with clear facts.

Good questions:

- “How many vacation days do full-time employees receive?”
- “What about contractors?”
- “How far in advance should employees request vacation?”
- “What expenses need approval?”
- “What should happen if a device is stolen?”

## Video Outline

- 0:00-0:20: Product and architecture summary.
- 0:20-0:45: Auth, organization, upload.
- 0:45-1:10: Worker processing, chunks, embeddings.
- 1:10-1:35: Search and grounded answer with citations.
- 1:35-1:50: Persistent conversation follow-up.
- 1:50-2:00: Production operations and closing.
