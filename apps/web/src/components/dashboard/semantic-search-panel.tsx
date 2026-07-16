"use client";

import Link from "next/link";
import type { Route } from "next";
import { FileSearch, MessageSquareText, Search } from "lucide-react";
import { useState, type FormEvent } from "react";

import { PageHeader } from "@/components/dashboard/page-shell";
import { Button } from "@/components/ui/button";
import {
  ApiError,
  semanticSearch,
  type SemanticSearchResponse,
  type SemanticSearchResult,
} from "@/lib/api";
import { createClient } from "@/lib/supabase/client";

interface SemanticSearchPanelProps {
  organizationId: string;
  organizationName: string;
}

export function SemanticSearchPanel({ organizationId, organizationName }: SemanticSearchPanelProps) {
  const [query, setQuery] = useState("");
  const [topK, setTopK] = useState(5);
  const [minimumSimilarity, setMinimumSimilarity] = useState(0);
  const [isSearching, setIsSearching] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [response, setResponse] = useState<SemanticSearchResponse | null>(null);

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
    const trimmed = query.trim();
    if (!trimmed) {
      setError("Enter a search query.");
      return;
    }
    setIsSearching(true);
    try {
      const accessToken = await getAccessToken();
      const result = await semanticSearch(organizationId, accessToken, {
        query: trimmed,
        top_k: topK,
        minimum_similarity: minimumSimilarity,
      });
      setResponse(result);
    } catch (caught) {
      if (caught instanceof ApiError) {
        setError(`Search failed with status ${caught.status}.`);
      } else if (caught instanceof Error) {
        setError(caught.message);
      } else {
        setError("Search failed.");
      }
    } finally {
      setIsSearching(false);
    }
  }

  return (
    <div>
      <PageHeader
        eyebrow={organizationName}
        title="Semantic retrieval"
        description="Inspect the exact passages returned by pgvector search before they are used by grounded answer generation."
        actions={
          <Button asChild variant="outline">
            <Link href={`/dashboard/organizations/${organizationId}/ask` as Route}>
              <MessageSquareText className="h-4 w-4" />
              Ask documents
            </Link>
          </Button>
        }
      />

      <div className="mt-6 grid gap-6 lg:grid-cols-[380px_minmax(0,1fr)]">
        <form onSubmit={handleSubmit} className="rounded-md border bg-card p-5 shadow-sm">
          <div className="flex items-center gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-md bg-secondary text-secondary-foreground">
              <Search aria-hidden="true" className="h-5 w-5" />
            </span>
            <div>
              <h2 className="font-bold">Retrieval query</h2>
              <p className="text-sm text-muted-foreground">Returns source passages, not answers.</p>
            </div>
          </div>
          <label htmlFor="semantic-query" className="mt-5 block text-sm font-semibold">
            Search text
          </label>
          <textarea
            id="semantic-query"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            rows={7}
            maxLength={2000}
            className="mt-2 w-full rounded-md border bg-background px-3 py-2 text-sm leading-6 outline-none focus:ring-2 focus:ring-ring"
          />
          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-1">
            <label className="text-sm font-semibold">
              Results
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
          <Button type="submit" disabled={isSearching} className="mt-5 w-full">
            {isSearching ? "Searching..." : "Search evidence"}
          </Button>
        </form>

        {response ? (
          <section className="space-y-4">
            <div className="grid gap-3 text-sm sm:grid-cols-3">
              <MetaTile label="Results" value={response.metadata.result_count} />
              <MetaTile label="Model" value={response.metadata.model} />
              <MetaTile label="Latency" value={`${response.metadata.duration_ms} ms`} />
            </div>
            <div className="space-y-3">
              {response.results.length > 0 ? (
                response.results.map((result) => (
                  <SearchResultCard
                    key={result.chunk_id}
                    organizationId={organizationId}
                    result={result}
                  />
                ))
              ) : (
                <p className="rounded-md border bg-card p-5 text-sm text-muted-foreground shadow-sm">
                  No embedded passages matched this query.
                </p>
              )}
            </div>
          </section>
        ) : (
          <div className="flex min-h-[420px] items-center justify-center rounded-md border bg-card p-8 text-center shadow-sm">
            <div className="max-w-sm">
              <FileSearch aria-hidden="true" className="mx-auto h-9 w-9 text-muted-foreground" />
              <h2 className="mt-4 font-bold">No retrieval run yet</h2>
              <p className="mt-2 text-sm leading-6 text-muted-foreground">
                Search embedded documents to inspect the exact passages available for grounded
                answers.
              </p>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function SearchResultCard({
  organizationId,
  result,
}: {
  organizationId: string;
  result: SemanticSearchResult;
}) {
  return (
    <article className="rounded-md border bg-card p-4 shadow-sm">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
        <span>{result.document_name}</span>
        <span>Similarity: {result.similarity.toFixed(3)}</span>
        <span>Chunk #{result.sequence_number}</span>
        <span>
          offsets {result.start_offset}-{result.end_offset}
        </span>
      </div>
      <p className="mt-3 whitespace-pre-wrap text-sm leading-6">{result.content_preview}</p>
      <Button asChild variant="outline" size="sm" className="mt-3">
        <Link
          href={
            `/dashboard/organizations/${organizationId}/documents/${result.document_id}` as Route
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
