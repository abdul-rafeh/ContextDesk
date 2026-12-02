"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { StatusPill } from "@/components/dashboard/page-shell";
import { Button } from "@/components/ui/button";
import {
  ApiError,
  type DocumentChunkListResponse,
  type DocumentChunkingStatusResponse,
  rebuildDocumentChunks,
} from "@/lib/api";
import { createClient } from "@/lib/supabase/client";
import type { OrganizationRole } from "@/types/auth";

interface DocumentChunksPanelProps {
  organizationId: string;
  documentId: string;
  role: OrganizationRole;
  status: DocumentChunkingStatusResponse;
  chunks: DocumentChunkListResponse;
}

export function DocumentChunksPanel({
  organizationId,
  documentId,
  role,
  status,
  chunks,
}: DocumentChunksPanelProps) {
  const router = useRouter();
  const [isRebuilding, setIsRebuilding] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const canRebuild = role === "owner" || role === "admin";

  async function handleRebuild() {
    setIsRebuilding(true);
    setError(null);
    try {
      const supabase = createClient();
      const {
        data: { session },
      } = await supabase.auth.getSession();
      if (!session?.access_token) {
        setError("Your session expired. Please sign in again.");
        return;
      }
      await rebuildDocumentChunks(organizationId, documentId, session.access_token);
      router.refresh();
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 409) {
        setError("This document is not currently eligible for chunk rebuilding.");
      } else {
        setError("Could not rebuild chunks.");
      }
    } finally {
      setIsRebuilding(false);
    }
  }

  return (
    <section className="surface-panel mt-8 rounded-md border">
      <div className="flex flex-col gap-4 border-b px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-xl font-bold">Chunks</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            {status.total_chunks} chunks / {status.chunking_strategy} / {status.chunking_version}
          </p>
          <div className="mt-2">
            <StatusPill tone={status.document_status === "ready_for_embedding" ? "success" : "info"}>
              {status.document_status.replaceAll("_", " ")}
            </StatusPill>
          </div>
        </div>
        {canRebuild ? (
          <Button type="button" onClick={handleRebuild} disabled={isRebuilding}>
            {isRebuilding ? "Rebuilding..." : "Rebuild chunks"}
          </Button>
        ) : null}
      </div>
      {error ? <p className="px-5 pt-4 text-sm text-destructive">{error}</p> : null}
      <div className="space-y-3 p-5">
        {chunks.chunks.length > 0 ? (
          chunks.chunks.map((chunk) => (
            <article key={chunk.id} className="rounded-md border bg-background p-4">
              <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
                <span>#{chunk.sequence_number}</span>
                <span>{chunk.token_count} tokens</span>
                <span>{chunk.character_count} chars</span>
                <span>
                  offsets {chunk.start_offset}-{chunk.end_offset}
                </span>
              </div>
              <p className="mt-3 whitespace-pre-wrap text-sm leading-6">{chunk.content_preview}</p>
            </article>
          ))
        ) : (
          <p className="rounded-md border bg-background p-4 text-sm text-muted-foreground">
            No chunks have been created for this document yet.
          </p>
        )}
      </div>
    </section>
  );
}
