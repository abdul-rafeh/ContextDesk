"use client";

import type { Route } from "next";
import Link from "next/link";
import {
  Download,
  Eye,
  FileText,
  Loader2,
  MessageSquareText,
  MessagesSquare,
  Play,
  RefreshCw,
  Search,
  Trash2,
  Upload,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type ChangeEvent } from "react";

import { Button } from "@/components/ui/button";
import { MetricCard, PageHeader, StatusPill } from "@/components/dashboard/page-shell";
import {
  ApiError,
  completeDocumentUpload,
  createDocumentDownload,
  deleteDocument,
  initializeDocumentUpload,
  processDocument,
  type DocumentRead,
} from "@/lib/api";
import { createClient } from "@/lib/supabase/client";
import type { OrganizationRole } from "@/types/auth";

const MAX_UPLOAD_BYTES = 20 * 1024 * 1024;
const ACCEPTED_EXTENSIONS = [".pdf", ".txt", ".md", ".docx"];

interface DocumentManagerProps {
  organizationId: string;
  organizationName: string;
  role: OrganizationRole;
  documents: DocumentRead[];
}

function formatSize(bytes: number): string {
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  const units = ["KB", "MB", "GB"];
  let size = bytes / 1024;
  let unitIndex = 0;
  while (size >= 1024 && unitIndex < units.length - 1) {
    size /= 1024;
    unitIndex += 1;
  }
  return `${size.toFixed(size >= 10 ? 0 : 1)} ${units[unitIndex]}`;
}

function formatDate(value: string | null): string {
  if (!value) {
    return "Pending";
  }
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

function getErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    return `Request failed with status ${error.status}`;
  }
  if (error instanceof Error) {
    return error.message;
  }
  return "Something went wrong";
}

function statusLabel(status: DocumentRead["status"]): string {
  return status.replaceAll("_", " ");
}

function isProcessingStatus(status: DocumentRead["status"]): boolean {
  return status === "queued_for_processing" || status === "processing" || status === "chunking";
}

function canRetryProcessing(document: DocumentRead): boolean {
  return document.status === "uploaded" || document.status === "processing_failed";
}

function canPreviewContent(document: DocumentRead): boolean {
  return (
    document.status === "ready_for_chunking" ||
    document.status === "chunking" ||
    document.status === "ready_for_embedding" ||
    document.status === "chunking_failed"
  );
}

function statusTone(status: DocumentRead["status"]): "neutral" | "success" | "warning" | "danger" | "info" {
  if (status === "ready_for_embedding") {
    return "success";
  }
  if (status === "processing" || status === "queued_for_processing" || status === "chunking") {
    return "info";
  }
  if (status === "pending_upload" || status === "uploaded" || status === "ready_for_chunking") {
    return "warning";
  }
  if (status.includes("failed")) {
    return "danger";
  }
  return "neutral";
}

export function DocumentManager({
  organizationId,
  organizationName,
  role,
  documents,
}: DocumentManagerProps) {
  const router = useRouter();
  const inputRef = useRef<HTMLInputElement>(null);
  const [isUploading, setIsUploading] = useState(false);
  const [busyDocumentId, setBusyDocumentId] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const canDelete = role === "admin" || role === "owner";
  const readyCount = documents.filter((document) => document.status === "ready_for_embedding").length;
  const processingCount = documents.filter((document) => isProcessingStatus(document.status)).length;

  useEffect(() => {
    if (!documents.some((document) => isProcessingStatus(document.status))) {
      return;
    }
    const interval = window.setInterval(() => router.refresh(), 4000);
    return () => window.clearInterval(interval);
  }, [documents, router]);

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

  async function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) {
      return;
    }

    setMessage(null);
    const extension = file.name.includes(".")
      ? `.${file.name.split(".").pop()?.toLowerCase()}`
      : "";
    if (!ACCEPTED_EXTENSIONS.includes(extension)) {
      setMessage("Unsupported file type.");
      event.target.value = "";
      return;
    }
    if (file.size <= 0 || file.size > MAX_UPLOAD_BYTES) {
      setMessage("File must be between 1 byte and 20 MB.");
      event.target.value = "";
      return;
    }

    setIsUploading(true);
    try {
      const accessToken = await getAccessToken();
      const upload = await initializeDocumentUpload(organizationId, accessToken, {
        filename: file.name,
        mime_type: file.type || "application/octet-stream",
        size_bytes: file.size,
      });
      const supabase = createClient();
      const { error } = await supabase.storage
        .from(upload.upload.bucket)
        .uploadToSignedUrl(upload.upload.path, upload.upload.token, file, {
          contentType: file.type || upload.document.mime_type,
          upsert: false,
        });

      if (error) {
        throw error;
      }

      await completeDocumentUpload(organizationId, upload.document.id, accessToken);
      setMessage("Upload complete.");
      router.refresh();
    } catch (error) {
      setMessage(getErrorMessage(error));
    } finally {
      setIsUploading(false);
      event.target.value = "";
    }
  }

  async function handleDownload(documentId: string) {
    setMessage(null);
    setBusyDocumentId(documentId);
    try {
      const accessToken = await getAccessToken();
      const response = await createDocumentDownload(organizationId, documentId, accessToken);
      window.open(response.signed_url, "_blank", "noopener,noreferrer");
    } catch (error) {
      setMessage(getErrorMessage(error));
    } finally {
      setBusyDocumentId(null);
    }
  }

  async function handleDelete(documentId: string) {
    setMessage(null);
    setBusyDocumentId(documentId);
    try {
      const accessToken = await getAccessToken();
      await deleteDocument(organizationId, documentId, accessToken);
      router.refresh();
    } catch (error) {
      setMessage(getErrorMessage(error));
    } finally {
      setBusyDocumentId(null);
    }
  }

  async function handleProcess(documentId: string) {
    setMessage(null);
    setBusyDocumentId(documentId);
    try {
      const accessToken = await getAccessToken();
      await processDocument(organizationId, documentId, accessToken);
      router.refresh();
    } catch (error) {
      setMessage(getErrorMessage(error));
    } finally {
      setBusyDocumentId(null);
    }
  }

  return (
    <section>
      <PageHeader
        eyebrow={organizationName}
        title="Document operations"
        description="Upload source files, monitor processing, inspect extracted content, and prepare chunks for retrieval."
        actions={
          <>
            <Button asChild type="button" variant="outline">
              <Link href={`/dashboard/organizations/${organizationId}/conversations` as Route}>
                <MessagesSquare className="h-4 w-4" />
                Conversations
              </Link>
            </Button>
            <Button asChild type="button" variant="outline">
              <Link href={`/dashboard/organizations/${organizationId}/ask` as Route}>
                <MessageSquareText className="h-4 w-4" />
                Ask
              </Link>
            </Button>
            <Button asChild type="button" variant="outline">
              <Link href={`/dashboard/organizations/${organizationId}/search` as Route}>
                <Search className="h-4 w-4" />
                Semantic search
              </Link>
            </Button>
            <input
              ref={inputRef}
              type="file"
              accept={ACCEPTED_EXTENSIONS.join(",")}
              className="hidden"
              onChange={handleFileChange}
            />
            <Button
              type="button"
              onClick={() => inputRef.current?.click()}
              disabled={isUploading}
            >
              {isUploading ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Upload className="h-4 w-4" />
              )}
              Upload
            </Button>
            <Button type="button" variant="outline" onClick={() => router.refresh()}>
              <RefreshCw className="h-4 w-4" />
              Refresh
            </Button>
          </>
        }
      />

      {message ? (
        <div className="surface-panel mt-4 rounded-md border px-4 py-3 text-sm font-medium text-muted-foreground">
          {message}
        </div>
      ) : null}

      <div className="mt-6 grid gap-4 md:grid-cols-3">
        <MetricCard label="Documents" value={documents.length} detail="Stored metadata records" />
        <MetricCard label="Retrieval-ready" value={readyCount} detail="Chunked and ready for embeddings" />
        <MetricCard label="In progress" value={processingCount} detail="Processing or chunking now" />
      </div>

      <div className="surface-panel mt-6 overflow-hidden rounded-md border">
        {documents.length ? (
          <div className="divide-y">
            <div className="hidden grid-cols-[minmax(0,1fr)_180px_150px_180px] gap-4 bg-muted/60 px-4 py-3 text-xs font-bold uppercase text-muted-foreground md:grid">
              <span>Document</span>
              <span>Status</span>
              <span>Created</span>
              <span className="text-right">Actions</span>
            </div>
            {documents.map((document) => (
              <article
                key={document.id}
                className="grid gap-4 p-4 transition-colors hover:bg-muted/35 md:grid-cols-[minmax(0,1fr)_180px_150px_180px]"
              >
                <div className="flex min-w-0 items-start gap-3">
                  <span className="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-md bg-secondary text-secondary-foreground">
                    <FileText className="h-5 w-5" />
                  </span>
                  <div className="min-w-0">
                    <h2 className="truncate font-bold">{document.display_name}</h2>
                    <p className="mt-1 text-sm text-muted-foreground">
                      {document.file_extension.toUpperCase()} / {formatSize(document.size_bytes)}
                    </p>
                    <div className="mt-3 h-1.5 w-full max-w-xs overflow-hidden rounded-sm bg-muted">
                      <div
                        className={`h-full rounded-sm ${
                          document.status === "ready_for_embedding"
                            ? "bg-primary"
                            : isProcessingStatus(document.status)
                              ? "bg-sky-500"
                              : document.status.includes("failed")
                                ? "bg-destructive"
                                : "bg-amber-500"
                        }`}
                        style={{
                          width:
                            document.status === "ready_for_embedding"
                              ? "100%"
                              : isProcessingStatus(document.status)
                                ? "66%"
                                : document.status.includes("failed")
                                  ? "42%"
                                  : "28%",
                        }}
                      />
                    </div>
                    {document.failure_reason ? (
                      <p className="mt-1 text-sm text-destructive">{document.failure_reason}</p>
                    ) : null}
                  </div>
                </div>
                <div className="text-sm">
                  <StatusPill tone={statusTone(document.status)}>{statusLabel(document.status)}</StatusPill>
                  <p className="mt-1 text-muted-foreground">{formatDate(document.uploaded_at)}</p>
                </div>
                <div className="text-sm text-muted-foreground">
                  Created
                  <br />
                  {formatDate(document.created_at)}
                </div>
                <div className="flex items-center justify-start gap-2 md:justify-end">
                  <Button
                    type="button"
                    size="icon"
                    variant="outline"
                    title="Download"
                    disabled={
                      document.status === "pending_upload" ||
                      document.status === "upload_failed" ||
                      document.status === "deleting" ||
                      busyDocumentId === document.id
                    }
                    onClick={() => handleDownload(document.id)}
                  >
                    <Download className="h-4 w-4" />
                  </Button>
                  {canRetryProcessing(document) ? (
                    <Button
                      type="button"
                      size="icon"
                      variant="outline"
                      title="Process"
                      disabled={busyDocumentId === document.id}
                      onClick={() => handleProcess(document.id)}
                    >
                      <Play className="h-4 w-4" />
                    </Button>
                  ) : null}
                  {canPreviewContent(document) ? (
                    <Button asChild size="icon" variant="outline" title="Preview">
                      <Link
                        href={
                          `/dashboard/organizations/${organizationId}/documents/${document.id}` as Route
                        }
                      >
                        <Eye className="h-4 w-4" />
                      </Link>
                    </Button>
                  ) : null}
                  {canDelete ? (
                    <Button
                      type="button"
                      size="icon"
                      variant="outline"
                      title="Delete"
                      disabled={busyDocumentId === document.id}
                      onClick={() => handleDelete(document.id)}
                    >
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  ) : null}
                </div>
              </article>
            ))}
          </div>
        ) : (
          <div className="p-8 text-center">
            <FileText className="mx-auto h-8 w-8 text-muted-foreground" />
            <h2 className="mt-3 font-semibold">No documents</h2>
            <p className="mt-2 text-sm text-muted-foreground">
              Upload PDFs, text, Markdown, or Word documents for this organization.
            </p>
          </div>
        )}
      </div>
    </section>
  );
}
