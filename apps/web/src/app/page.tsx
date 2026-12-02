import Link from "next/link";
import {
  ArrowRight,
  Bot,
  Building2,
  CheckCircle2,
  Clock3,
  DatabaseZap,
  FileText,
  LockKeyhole,
  MessagesSquare,
  Network,
  Search,
  ShieldCheck,
  Sparkles,
} from "lucide-react";

import { Button } from "@/components/ui/button";

const capabilities = [
  {
    title: "Tenant isolation",
    description:
      "Organizations, memberships, documents, chunks, retrieval, answers, and conversations are scoped by tenant.",
    icon: Building2,
  },
  {
    title: "Document pipeline",
    description:
      "Private uploads move through extraction, normalization, chunking, embeddings, and worker-backed retries.",
    icon: FileText,
  },
  {
    title: "Grounded answers",
    description:
      "RAG responses use bounded source context and backend-validated citations before answers are returned.",
    icon: Bot,
  },
  {
    title: "Operationally ready",
    description:
      "Health checks, metrics, request IDs, audit logs, CI, Docker services, workers, and runbooks are built in.",
    icon: ShieldCheck,
  },
];

const pipeline = [
  { label: "Authorize tenant", status: "Verified membership" },
  { label: "Retrieve evidence", status: "pgvector cosine search" },
  { label: "Generate answer", status: "Structured output" },
  { label: "Validate citations", status: "Backend source mapping" },
  { label: "Persist chat", status: "Idempotent messages" },
];

const metrics = [
  ["Documents", "128"],
  ["Ready chunks", "4,892"],
  ["Cited answers", "1,204"],
  ["Failed jobs", "03"],
];

const sourceCards = [
  {
    title: "Employee Handbook.pdf",
    tag: "Vacation policy",
    text: "Full-time employees receive 20 paid vacation days per calendar year.",
  },
  {
    title: "Security Guidelines.md",
    tag: "Access control",
    text: "Employees must use multi-factor authentication for all company systems.",
  },
];

export default function Home() {
  return (
    <main className="app-surface">
      <section className="border-b">
        <div className="mx-auto grid min-h-[calc(100vh-4rem)] max-w-7xl gap-10 px-5 py-10 md:grid-cols-[0.92fr_1.08fr] md:items-center lg:px-8">
          <div className="max-w-3xl">
            <div className="mb-5 inline-flex items-center gap-2 rounded-md border bg-card px-3 py-2 text-xs font-bold text-primary shadow-sm">
              <Sparkles aria-hidden="true" className="h-4 w-4" />
              Production-style AI knowledge support
            </div>
            <h1 className="text-4xl font-bold leading-tight text-foreground md:text-6xl">
              Internal answers with citations, tenant boundaries, and real operations.
            </h1>
            <p className="mt-6 max-w-2xl text-lg leading-8 text-muted-foreground">
              ContextDesk turns private company documents into a secure knowledge support platform:
              upload files, process them in workers, retrieve tenant-scoped evidence, and continue
              grounded conversations with citations.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Button asChild>
                <Link href="/dashboard">
                  Open dashboard
                  <ArrowRight aria-hidden="true" className="h-4 w-4" />
                </Link>
              </Button>
              <Button asChild variant="outline">
                <a href="#architecture">View architecture</a>
              </Button>
            </div>
            <div className="mt-8 grid max-w-2xl gap-3 sm:grid-cols-3">
              {["FastAPI", "Supabase", "pgvector"].map((item) => (
                <div key={item} className="rounded-md border bg-card/80 px-4 py-3 shadow-sm">
                  <p className="text-sm font-bold">{item}</p>
                  <p className="mt-1 text-xs text-muted-foreground">Production path</p>
                </div>
              ))}
            </div>
          </div>

          <HeroConsole />
        </div>
      </section>

      <section id="architecture" className="mx-auto max-w-7xl px-5 py-16 lg:px-8">
        <div className="flex flex-wrap items-end justify-between gap-5">
          <div className="max-w-2xl">
            <p className="text-xs font-bold uppercase text-primary">Architecture</p>
            <h2 className="mt-2 text-3xl font-bold">Built like an enterprise application</h2>
          </div>
          <div className="flex items-center gap-2 rounded-md border bg-card px-3 py-2 text-sm font-semibold text-muted-foreground shadow-sm">
            <Network aria-hidden="true" className="h-4 w-4" />
            Next.js / FastAPI / Supabase / OpenAI-ready
          </div>
        </div>

        <div className="mt-8 grid gap-4 md:grid-cols-2 lg:grid-cols-4">
          {capabilities.map((item) => (
            <article key={item.title} className="surface-panel rounded-md border p-5">
              <span className="flex h-10 w-10 items-center justify-center rounded-md bg-secondary text-secondary-foreground">
                <item.icon aria-hidden="true" className="h-5 w-5" />
              </span>
              <h3 className="mt-4 text-base font-bold text-card-foreground">{item.title}</h3>
              <p className="mt-3 text-sm leading-6 text-muted-foreground">{item.description}</p>
            </article>
          ))}
        </div>
      </section>

      <section id="operations" className="border-y bg-card/72">
        <div className="mx-auto grid max-w-7xl gap-8 px-5 py-16 lg:grid-cols-[0.95fr_1.05fr] lg:px-8">
          <div>
            <p className="text-xs font-bold uppercase text-primary">Operational proof</p>
            <h2 className="mt-2 text-3xl font-bold">More than a chatbot demo</h2>
            <p className="mt-4 max-w-2xl text-base leading-7 text-muted-foreground">
              The platform includes the parts recruiters expect in real backend systems: durable
              processing jobs, separate worker and scheduler processes, request correlation, audit
              logs, liveness/readiness checks, metrics, CI, Docker, and recovery runbooks.
            </p>
            <div className="mt-6 grid gap-3 sm:grid-cols-2">
              {[
                "Worker-backed document lifecycle",
                "Admin retry and dead-letter handling",
                "Validated citations before persistence",
                "No raw vectors or prompts in responses",
              ].map((item) => (
                <div key={item} className="flex items-center gap-3 rounded-md border bg-background p-3">
                  <CheckCircle2 className="h-5 w-5 text-primary" />
                  <span className="text-sm font-semibold">{item}</span>
                </div>
              ))}
            </div>
          </div>
          <div className="surface-panel rounded-md border p-5">
            <div className="flex items-center justify-between border-b pb-4">
              <div>
                <p className="text-sm font-bold">Processing jobs</p>
                <p className="mt-1 text-xs text-muted-foreground">Queue, retry, and recovery states</p>
              </div>
              <DatabaseZap className="h-5 w-5 text-primary" />
            </div>
            <div className="mt-5 space-y-3">
              {[
                ["Employee Handbook.pdf", "completed", "1 attempt"],
                ["Security Guidelines.md", "processing", "worker-7"],
                ["Benefits Plan.docx", "retry scheduled", "backoff 30s"],
              ].map(([file, status, detail]) => (
                <div key={file} className="grid grid-cols-[1fr_auto] gap-3 rounded-md border bg-background p-3">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-bold">{file}</p>
                    <p className="mt-1 text-xs text-muted-foreground">{detail}</p>
                  </div>
                  <span className="rounded-sm bg-secondary px-2 py-1 text-xs font-bold capitalize text-secondary-foreground">
                    {status}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>
    </main>
  );
}

function HeroConsole() {
  return (
    <div className="surface-panel rounded-md border p-4 md:p-5">
      <div className="flex items-center justify-between border-b pb-4">
        <div className="flex items-center gap-3">
          <span className="flex h-10 w-10 items-center justify-center rounded-md bg-foreground text-background">
            <LockKeyhole aria-hidden="true" className="h-5 w-5" />
          </span>
          <div>
            <p className="text-sm font-bold">Acme Knowledge Workspace</p>
            <p className="mt-1 text-xs text-muted-foreground">Organization scoped</p>
          </div>
        </div>
        <span className="rounded-sm bg-emerald-50 px-2 py-1 text-xs font-bold text-emerald-700 ring-1 ring-emerald-200">
          Healthy
        </span>
      </div>

      <div className="mt-4 grid gap-3 sm:grid-cols-4">
        {metrics.map(([label, value]) => (
          <div key={label} className="rounded-md border bg-background px-3 py-3">
            <p className="mono-tabular text-xl font-bold">{value}</p>
            <p className="mt-1 text-[11px] font-semibold uppercase text-muted-foreground">{label}</p>
          </div>
        ))}
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-[0.9fr_1.1fr]">
        <div className="rounded-md border bg-background p-4">
          <div className="mb-3 flex items-center gap-2">
            <Search className="h-4 w-4 text-primary" />
            <p className="text-sm font-bold">Retrieved sources</p>
          </div>
          <div className="space-y-3">
            {sourceCards.map((source, index) => (
              <div key={source.title} className="rounded-md border bg-card p-3">
                <div className="flex items-center justify-between gap-3">
                  <p className="truncate text-xs font-bold">{source.title}</p>
                  <span className="rounded-sm bg-accent px-2 py-1 text-[11px] font-bold text-accent-foreground">
                    S{index + 1}
                  </span>
                </div>
                <p className="mt-2 text-[11px] font-semibold text-primary">{source.tag}</p>
                <p className="mt-2 text-xs leading-5 text-muted-foreground">{source.text}</p>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-md border bg-background p-4">
          <div className="mb-4 flex items-center gap-2">
            <MessagesSquare className="h-4 w-4 text-primary" />
            <p className="text-sm font-bold">Grounded conversation</p>
          </div>
          <div className="space-y-3">
            <div className="ml-auto max-w-[82%] rounded-md bg-primary px-4 py-3 text-sm font-medium leading-6 text-primary-foreground">
              How many vacation days do full-time employees receive?
            </div>
            <div className="max-w-[90%] rounded-md border bg-card px-4 py-3 text-sm leading-6">
              Full-time employees receive 20 paid vacation days per calendar year.
              <span className="ml-1 font-bold text-primary">[1]</span>
            </div>
            <div className="flex items-center gap-2 rounded-md border bg-secondary px-3 py-2 text-xs font-semibold text-secondary-foreground">
              <Clock3 className="h-4 w-4" />
              Answer persisted with validated citation metadata
            </div>
          </div>
        </div>
      </div>

      <div className="mt-4 rounded-md border bg-foreground p-4 text-background">
        <p className="text-xs font-bold uppercase">RAG pipeline</p>
        <div className="mt-3 grid gap-2 md:grid-cols-5">
          {pipeline.map((step, index) => (
            <div key={step.label} className="rounded-md border border-white/15 bg-white/10 p-3">
              <p className="text-xs font-bold">
                {index + 1}. {step.label}
              </p>
              <p className="mt-2 text-[11px] leading-4 text-white/70">{step.status}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
