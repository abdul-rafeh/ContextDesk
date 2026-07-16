# ContextDesk Architecture

ContextDesk is a monorepo with a Next.js frontend, FastAPI backend, Supabase PostgreSQL database, private Supabase Storage, and separate worker/scheduler processes.

## System Diagram

```mermaid
flowchart TB
    User["Employee"] --> Web["Next.js Web App"]
    Web --> API["FastAPI API"]
    API --> Auth["Supabase Auth JWT"]
    API --> DB[("Supabase PostgreSQL")]
    DB --> Vector["pgvector document_chunks.embedding"]
    API --> Storage["Private Supabase Storage"]
    API --> Jobs[("document_processing_jobs")]
    Jobs --> Worker["Document Worker"]
    Worker --> Storage
    Worker --> Extract["Extraction / normalization"]
    Extract --> Chunk["Deterministic chunking"]
    Chunk --> Embed["Embedding provider abstraction"]
    Embed --> Vector
    API --> Retrieval["Tenant-scoped semantic retrieval"]
    Retrieval --> Generate["Grounded generation provider"]
    Generate --> Citations["Validated citations"]
    Citations --> Chat[("Persistent conversations")]
    Scheduler["Scheduler"] --> Jobs
```

## Tenant Model

```mermaid
erDiagram
    organizations ||--o{ organization_memberships : has
    users ||--o{ organization_memberships : joins
    organizations ||--o{ documents : owns
    documents ||--o{ document_chunks : chunks
    organizations ||--o{ conversations : owns
    conversations ||--o{ conversation_messages : contains
    conversation_messages ||--o{ message_citations : cites
```

Every tenant-owned query includes `organization_id`. URL organization IDs are treated as untrusted input; FastAPI derives the authorized organization from the verified user membership.

## RAG Flow

```mermaid
sequenceDiagram
    participant User
    participant API
    participant Retrieval
    participant DB
    participant Provider

    User->>API: Ask question
    API->>API: Verify JWT and organization membership
    API->>Retrieval: Prepare bounded query
    Retrieval->>DB: pgvector search scoped by organization_id
    DB-->>Retrieval: Ranked chunks
    Retrieval-->>API: Source passages
    API->>Provider: Current question + bounded source context
    Provider-->>API: Structured answer JSON
    API->>API: Validate source IDs and citation requirements
    API-->>User: Answer + validated citations
```

## Operations Flow

```mermaid
flowchart LR
    Upload["Upload completed"] --> Job["Durable job row"]
    Job --> Claim["Worker claims with row lock"]
    Claim --> Extract["Extract text"]
    Extract --> Normalize["Normalize text"]
    Normalize --> Chunk["Create chunks"]
    Chunk --> Ready["Ready for embedding"]
    Claim --> Retry["Retry scheduled"]
    Retry --> Job
    Claim --> Dead["Dead-lettered"]
    Dead --> Admin["Admin retry"]
    Admin --> Job
```

## Design Decisions

- PostgreSQL is the durable source of truth for jobs. Redis is included for production parity and future distributed queue/rate-limit backing.
- Previous assistant messages are conversation context, not factual evidence.
- Citations are persisted only after backend validation succeeds.
- Provider SDK objects do not cross adapter boundaries.
- Workers and schedulers are separate processes from the API.
