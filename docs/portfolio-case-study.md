# ContextDesk Portfolio Case Study

## Problem

Companies often have internal knowledge spread across PDFs, handbooks, policies, onboarding docs, and team notes. Employees need answers, but a generic chatbot can leak context, hallucinate, or ignore tenant boundaries.

ContextDesk solves this by combining private document ingestion, tenant-safe retrieval, and grounded answer generation with validated citations.

## What I Built

ContextDesk is a production-style AI SaaS platform with:

- Multi-tenant organizations and memberships.
- Supabase Auth with backend JWT verification.
- Private document uploads to Supabase Storage.
- Durable worker-backed document processing.
- Deterministic extraction, normalization, and chunking.
- pgvector semantic retrieval.
- OpenAI-ready embedding and generation provider adapters.
- Grounded RAG answers with structured output validation.
- Persistent conversation threads with idempotent sends.
- Operational hardening: health checks, metrics, request IDs, audit logs, CI, Docker, and runbooks.

## Technical Highlights

### Tenant Isolation

Every tenant-owned table stores `organization_id`, and route handlers derive organization access from verified membership. The frontend is not trusted for authorization.

### Grounded RAG

The system retrieves source chunks first, sends bounded context to the generation provider, and validates returned source IDs before persisting or returning citations.

### Document Pipeline

Uploads do not process documents inside the request lifecycle. A durable database job is created and a worker performs extraction and chunking. Jobs can be retried or recovered.

### Conversation Safety

Conversation history helps interpret follow-up questions, but it is not treated as factual evidence. Current retrieved sources remain mandatory for factual answers.

### Production Readiness

The platform includes liveness/readiness checks, metrics, security headers, structured logging foundations, Docker services, CI, and operational runbooks.

## Tradeoffs

- Redis is included for production parity, but PostgreSQL remains the durable job source for this version.
- Streaming chat is intentionally disabled until final citation validation can be preserved for streamed responses.
- OCR, agents, external web search, billing, and Slack integrations are intentionally out of scope.

## What I Would Build Next

- A polished hosted demo environment with seeded sample documents.
- Redis-backed distributed rate limiting.
- A small admin operations UI for job/audit visibility.
- Optional live streaming with final validated citation events.
- More E2E tests with isolated test infrastructure.
