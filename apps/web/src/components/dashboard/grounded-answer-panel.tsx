"use client";

import Link from "next/link";
import type { Route } from "next";
import { FileText, MessageSquareText, Search } from "lucide-react";
import { useState, type FormEvent } from "react";

import { PageHeader, StatusPill } from "@/components/dashboard/page-shell";
import { Button } from "@/components/ui/button";
import {
  ApiError,
  answerQuestion,
  type GroundedAnswerCitation,
  type GroundedAnswerResponse,
} from "@/lib/api";
import { createClient } from "@/lib/supabase/client";

interface GroundedAnswerPanelProps {
  organizationId: string;
  organizationName: string;
}

export function GroundedAnswerPanel({ organizationId, organizationName }: GroundedAnswerPanelProps) {
  const [question, setQuestion] = useState("");
  const [topK, setTopK] = useState(6);
  const [minimumSimilarity, setMinimumSimilarity] = useState(0);
  const [isAsking, setIsAsking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [response, setResponse] = useState<GroundedAnswerResponse | null>(null);

  async function getAccessToken(): Promise<string> {
    const supabase = createClient();
    const {
      data: { session },
    } = await supabase.auth.getSession();
    if (!session?.access_token) {
      throw new Error("Session expired. Sign in again.");
    }
    return session.access_token;
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setResponse(null);
    const trimmed = question.trim();
    if (!trimmed) {
      setError("Enter a question.");
      return;
    }

    setIsAsking(true);
    try {
      const accessToken = await getAccessToken();
      const result = await answerQuestion(organizationId, accessToken, {
        question: trimmed,
        top_k: topK,
        minimum_similarity: minimumSimilarity,
      });
      setResponse(result);
    } catch (caught) {
      if (caught instanceof ApiError) {
        setError(`Answer failed with status ${caught.status}.`);
      } else if (caught instanceof Error) {
        setError(caught.message);
      } else {
        setError("Answer failed.");
      }
    } finally {
      setIsAsking(false);
    }
  }

  return (
    <div>
      <PageHeader
        eyebrow={organizationName}
        title="Ask your documents"
        description="Generate a one-shot answer from tenant-scoped retrieval evidence. Citations are validated by the backend before they appear here."
        actions={
          <Button asChild variant="outline">
            <Link href={`/dashboard/organizations/${organizationId}/search` as Route}>
              <Search className="h-4 w-4" />
              Search evidence
            </Link>
          </Button>
        }
      />

      <div className="mt-6 grid gap-6 lg:grid-cols-[380px_minmax(0,1fr)]">
        <form onSubmit={handleSubmit} className="rounded-md border bg-card p-5 shadow-sm">
          <div className="flex items-center gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-md bg-secondary text-secondary-foreground">
              <MessageSquareText aria-hidden="true" className="h-5 w-5" />
            </span>
            <div>
              <h2 className="font-bold">Question</h2>
              <p className="text-sm text-muted-foreground">Bounded to 2,000 characters.</p>
            </div>
          </div>
          <label htmlFor="grounded-question" className="mt-5 block text-sm font-semibold">
            Ask about uploaded knowledge
          </label>
          <textarea
            id="grounded-question"
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            rows={7}
            maxLength={2000}
            className="mt-2 w-full rounded-md border bg-background px-3 py-2 text-sm leading-6 outline-none focus:ring-2 focus:ring-ring"
          />
          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-1">
            <label className="text-sm font-semibold">
              Retrieved chunks
              <input
                type="number"
                min={1}
                max={20}
                value={topK}
                onChange={(event) => setTopK(Number(event.target.value))}
                className="mt-2 h-10 w-full rounded-md border bg-background px-3 text-sm outline-none focus:ring-2 focus:ring-ring"
              />
            </label>
            <label className="text-sm font-semibold">
              Minimum similarity
              <input
                type="number"
                min={0}
                max={1}
                step={0.05}
                value={minimumSimilarity}
                onChange={(event) => setMinimumSimilarity(Number(event.target.value))}
                className="mt-2 h-10 w-full rounded-md border bg-background px-3 text-sm outline-none focus:ring-2 focus:ring-ring"
              />
            </label>
          </div>
          {error ? <p className="mt-4 text-sm font-medium text-destructive">{error}</p> : null}
          <Button type="submit" disabled={isAsking} className="mt-5 w-full">
            {isAsking ? "Answering..." : "Generate grounded answer"}
          </Button>
        </form>

        {response ? (
          <AnswerResult organizationId={organizationId} response={response} />
        ) : (
          <div className="flex min-h-[420px] items-center justify-center rounded-md border bg-card p-8 text-center shadow-sm">
            <div className="max-w-sm">
              <FileText aria-hidden="true" className="mx-auto h-9 w-9 text-muted-foreground" />
              <h2 className="mt-4 font-bold">No answer yet</h2>
              <p className="mt-2 text-sm leading-6 text-muted-foreground">
                Ask a question after documents have been processed, chunked, and embedded.
              </p>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function AnswerResult({
  organizationId,
  response,
}: {
  organizationId: string;
  response: GroundedAnswerResponse;
}) {
  return (
    <section className="space-y-5">
      <div className="rounded-md border bg-card p-5 shadow-sm">
        <div className="mb-4 flex items-center justify-between gap-3">
          <h2 className="font-bold">Validated answer</h2>
          <StatusPill tone={response.insufficient_evidence ? "warning" : "success"}>
            {response.insufficient_evidence ? "Insufficient evidence" : "Grounded"}
          </StatusPill>
        </div>
        {response.insufficient_evidence ? (
          <p className="text-sm text-muted-foreground">{response.answer}</p>
        ) : (
          <div className="space-y-4">
            {response.segments.map((segment, index) => (
              <p key={`${segment.text}-${index}`} className="text-sm leading-6">
                {segment.text}
                {segment.citation_numbers.map((number) => (
                  <sup key={number} className="ml-1 font-semibold text-primary">
                    [{number}]
                  </sup>
                ))}
              </p>
            ))}
          </div>
        )}
      </div>

      <div className="grid gap-3 text-sm sm:grid-cols-4">
        <MetaTile label="Retrieved" value={response.metadata.retrieved_chunks} />
        <MetaTile label="Used" value={response.metadata.used_sources} />
        <MetaTile label="Model" value={response.metadata.model ?? "No generation"} />
        <MetaTile label="Latency" value={`${response.metadata.duration_ms} ms`} />
      </div>

      {response.citations.length > 0 ? (
        <div className="space-y-3">
          {response.citations.map((citation) => (
            <CitationCard
              key={`${citation.source_id}-${citation.chunk_id}`}
              organizationId={organizationId}
              citation={citation}
            />
          ))}
        </div>
      ) : null}
    </section>
  );
}

function CitationCard({
  organizationId,
  citation,
}: {
  organizationId: string;
  citation: GroundedAnswerCitation;
}) {
  return (
    <article className="rounded-md border bg-card p-4 shadow-sm">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
        <span>[{citation.number}]</span>
        <span>{citation.document_name}</span>
        <span>Similarity: {citation.similarity.toFixed(3)}</span>
        <span>Chunk #{citation.sequence_number}</span>
      </div>
      <p className="mt-3 whitespace-pre-wrap text-sm leading-6">{citation.content_preview}</p>
      <Button asChild variant="outline" size="sm" className="mt-3">
        <Link
          href={
            `/dashboard/organizations/${organizationId}/documents/${citation.document_id}` as Route
          }
        >
          Open document
        </Link>
      </Button>
    </article>
  );
}

function MetaTile({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="rounded-md border bg-card px-3 py-2 shadow-sm">
      <p className="text-xs font-semibold uppercase tracking-[0.12em] text-muted-foreground">
        {label}
      </p>
      <p className="mt-1 truncate font-bold">{value}</p>
    </div>
  );
}
