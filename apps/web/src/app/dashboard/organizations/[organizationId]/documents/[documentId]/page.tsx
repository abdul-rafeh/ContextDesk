import { notFound, redirect } from "next/navigation";

import { DocumentChunksPanel } from "@/components/dashboard/document-chunks-panel";
import { DocumentEmbeddingsPanel } from "@/components/dashboard/document-embeddings-panel";
import { MetricCard, PageHeader, PageShell } from "@/components/dashboard/page-shell";
import {
  ApiError,
  apiRequestWithAccessToken,
  getDocumentChunkingStatus,
  getDocumentContent,
  getDocumentEmbeddingStatus,
  listDocumentChunks,
} from "@/lib/api";
import { createClient } from "@/lib/supabase/server";
import type { AuthMeResponse } from "@/types/auth";

interface DocumentContentPageProps {
  params: Promise<{
    organizationId: string;
    documentId: string;
  }>;
}

async function getAccessToken(): Promise<string> {
  const supabase = await createClient();
  const { data: claims } = await supabase.auth.getClaims();

  if (!claims) {
    redirect("/sign-in");
  }

  const {
    data: { session },
  } = await supabase.auth.getSession();

  if (!session?.access_token) {
    redirect("/sign-in");
  }

  return session.access_token;
}

export default async function DocumentContentPage({ params }: DocumentContentPageProps) {
  const { organizationId, documentId } = await params;
  const accessToken = await getAccessToken();
  const authData = await apiRequestWithAccessToken<AuthMeResponse>(
    "/api/v1/auth/me",
    accessToken,
    { cache: "no-store" },
  );
  const organization = authData.organizations.find((item) => item.id === organizationId);
  if (!organization) {
    notFound();
  }

  const content = await getDocumentContent(organizationId, documentId, accessToken).catch(
    (error: unknown) => {
      if (error instanceof ApiError && error.status === 404) {
        notFound();
      }
      throw error;
    },
  );
  const [chunkingStatus, chunkList, embeddingStatus] = await Promise.all([
    getDocumentChunkingStatus(organizationId, documentId, accessToken),
    listDocumentChunks(organizationId, documentId, accessToken),
    getDocumentEmbeddingStatus(organizationId, documentId, accessToken),
  ]);
  const preview =
    content.normalized_text.length > 12000
      ? `${content.normalized_text.slice(0, 12000)}\n\n[Preview truncated]`
      : content.normalized_text;

  return (
    <PageShell width="wide">
      <PageHeader
        eyebrow={organization.name}
        title="Document inspection"
        description="Review normalized text, chunking state, and embedding readiness for this tenant-scoped source file."
      />
      <dl className="mt-6 grid gap-4 md:grid-cols-4">
        <MetricCard label="Characters" value={content.character_count} />
        <MetricCard label="Words" value={content.word_count} />
        <MetricCard label="Pages" value={content.page_count ?? "N/A"} />
        <MetricCard label="Extractor" value={content.extraction_method} />
      </dl>
      <section className="mt-6 rounded-md border bg-card shadow-sm">
        <div className="border-b px-5 py-4">
          <h2 className="font-bold">Normalized text preview</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            This text is the source of truth for deterministic chunking.
          </p>
        </div>
        <pre className="max-h-[62vh] overflow-auto whitespace-pre-wrap p-5 text-sm leading-6">
          {preview}
        </pre>
      </section>
      <DocumentChunksPanel
        organizationId={organizationId}
        documentId={documentId}
        role={organization.role}
        status={chunkingStatus}
        chunks={chunkList}
      />
      <DocumentEmbeddingsPanel
        organizationId={organizationId}
        documentId={documentId}
        role={organization.role}
        status={embeddingStatus}
      />
    </PageShell>
  );
}
