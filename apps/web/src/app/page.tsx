import Link from "next/link";
import {
  ArrowRight,
  Bot,
  Building2,
  FileText,
  LockKeyhole,
  Network,
  ShieldCheck,
} from "lucide-react";

import { Button } from "@/components/ui/button";

const capabilities = [
  {
    title: "Tenant-scoped knowledge",
    description: "Every document, chunk, retrieval query, and answer stays scoped to the authorized organization.",
    icon: Building2,
  },
  {
    title: "Document operations",
    description: "Upload, process, chunk, embed, and inspect internal files through one operational surface.",
    icon: FileText,
  },
  {
    title: "Grounded answers",
    description: "Answers are generated from retrieved passages and returned with backend-validated citations.",
    icon: Bot,
  },
  {
    title: "Enterprise guardrails",
    description: "JWT verification, role checks, bounded context, provider adapters, and no secret exposure.",
    icon: ShieldCheck,
  },
];

const pipeline = [
  "Authorize organization",
  "Retrieve matching chunks",
  "Select bounded context",
  "Generate structured answer",
  "Validate citations",
];

export default function Home() {
  return (
    <main className="app-surface">
      <section className="border-b">
        <div className="mx-auto grid min-h-[calc(100vh-4rem)] max-w-7xl gap-10 px-6 py-14 md:grid-cols-[1fr_0.92fr] md:items-center lg:px-8">
          <div className="max-w-3xl">
            <p className="mb-4 text-xs font-bold uppercase tracking-[0.18em] text-primary">
              AI knowledge support for internal teams
            </p>
            <h1 className="text-4xl font-bold leading-tight tracking-tight text-foreground md:text-6xl">
              Answers from company documents, with tenant boundaries built in.
            </h1>
            <p className="mt-6 max-w-2xl text-lg leading-8 text-muted-foreground">
              ContextDesk helps teams upload internal knowledge, retrieve source passages, and ask
              grounded questions with validated citations. The platform is built around secure
              multi-tenant workflows from the first request.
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
          </div>

          <div className="rounded-md border bg-card p-5 shadow-sm">
            <div className="flex items-center justify-between border-b pb-4">
              <div>
                <p className="text-sm font-bold">Answer pipeline</p>
                <p className="mt-1 text-xs text-muted-foreground">One request, validated sources</p>
              </div>
              <LockKeyhole aria-hidden="true" className="h-5 w-5 text-primary" />
            </div>
            <div className="mt-5 space-y-3">
              {pipeline.map((item, index) => (
                <div key={item} className="flex items-center gap-3 rounded-md border bg-background p-3">
                  <span className="flex h-7 w-7 items-center justify-center rounded-sm bg-secondary text-xs font-bold text-secondary-foreground">
                    {index + 1}
                  </span>
                  <span className="text-sm font-semibold">{item}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>

      <section id="architecture" className="mx-auto max-w-7xl px-6 py-14 lg:px-8">
        <div className="flex flex-wrap items-end justify-between gap-5">
          <div className="max-w-2xl">
            <p className="text-xs font-bold uppercase tracking-[0.18em] text-primary">
              Platform capabilities
            </p>
            <h2 className="mt-2 text-3xl font-bold tracking-tight">Built for controlled knowledge workflows</h2>
          </div>
          <div className="flex items-center gap-2 text-sm font-semibold text-muted-foreground">
            <Network aria-hidden="true" className="h-4 w-4" />
            FastAPI / Supabase / Next.js / OpenAI-ready
          </div>
        </div>
        <div className="mt-8 grid gap-4 md:grid-cols-2 lg:grid-cols-4">
          {capabilities.map((item) => (
            <article key={item.title} className="rounded-md border bg-card p-5 shadow-sm">
              <item.icon aria-hidden="true" className="mb-4 h-5 w-5 text-primary" />
              <h3 className="text-base font-bold text-card-foreground">{item.title}</h3>
              <p className="mt-3 text-sm leading-6 text-muted-foreground">{item.description}</p>
            </article>
          ))}
        </div>
      </section>
    </main>
  );
}
