"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { StatusPill } from "@/components/dashboard/page-shell";
import { Button } from "@/components/ui/button";
import {
  ApiError,
  embedDocument,
  rebuildDocumentEmbeddings,
  type DocumentEmbeddingStatusResponse,
} from "@/lib/api";
import { createClient } from "@/lib/supabase/client";
import type { OrganizationRole } from "@/types/auth";

interface DocumentEmbeddingsPanelProps {
  organizationId: string;
  documentId: string;
  role: OrganizationRole;
  status: DocumentEmbeddingStatusResponse;
}

export function DocumentEmbeddingsPanel({
  organizationId,
  documentId,
  role,
  status,
}: DocumentEmbeddingsPanelProps) {
  const router = useRouter();
  const [isBusy, setIsBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const canManage = role === "owner" || role === "admin";
  const canTrigger = status.status !== "processing";

  async function getAccessToken(): Promise<string | null> {
    const supabase = createClient();
    const {
      data: { session },
    } = await supabase.auth.getSession();
    return session?.access_token ?? null;
  }

  async function runEmbedding(rebuild: boolean) {
    setIsBusy(true);
    setError(null);
    try {
      const accessToken = await getAccessToken();
      if (!accessToken) {
        setError("Your session expired. Please sign in again.");
        return;
      }
      if (rebuild) {
        await rebuildDocumentEmbeddings(organizationId, documentId, accessToken);
      } else {
        await embedDocument(organizationId, documentId, accessToken);
      }
      router.refresh();
    } catch (caught) {
      if (caught instanceof ApiError) {
        setError(`Embedding request failed with status ${caught.status}.`);
      } else {
        setError("Embedding request failed.");
      }
    } finally {
      setIsBusy(false);
    }
  }

  return (
    <section className="mt-8 rounded-md border bg-card p-5 shadow-sm">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-xl font-bold">Embeddings</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            {status.embedded_chunks}/{status.total_chunks} chunks embedded / {status.model} /{" "}
            {status.dimensions} dimensions
          </p>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <StatusPill
              tone={
                status.status === "completed"
                  ? "success"
                  : status.status === "failed"
                    ? "danger"
                    : status.status === "processing"
                      ? "info"
                      : "warning"
              }
            >
              {status.status.replaceAll("_", " ")}
            </StatusPill>
            {status.last_error_category ? (
              <span className="text-xs font-medium text-destructive">
                {status.last_error_category}
              </span>
            ) : null}
          </div>
        </div>
        {canManage ? (
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => runEmbedding(false)}
              disabled={isBusy || !canTrigger}
            >
              {isBusy ? "Working..." : "Generate"}
            </Button>
            <Button type="button" onClick={() => runEmbedding(true)} disabled={isBusy || !canTrigger}>
              Rebuild
            </Button>
          </div>
        ) : null}
      </div>
      {error ? <p className="mt-3 text-sm text-destructive">{error}</p> : null}
    </section>
  );
}
