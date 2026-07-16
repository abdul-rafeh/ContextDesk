const DEFAULT_API_BASE_URL = "http://localhost:8000";

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export async function apiRequest<TResponse>(
  path: string,
  init?: RequestInit,
): Promise<TResponse> {
  const baseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? DEFAULT_API_BASE_URL;
  const response = await fetch(new URL(path, baseUrl), {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...init?.headers,
    },
  });

  if (!response.ok) {
    throw new ApiError(`API request failed with status ${response.status}`, response.status);
  }

  if (response.status === 204) {
    return undefined as TResponse;
  }

  return (await response.json()) as TResponse;
}

export async function apiRequestWithAccessToken<TResponse>(
  path: string,
  accessToken: string,
  init?: RequestInit,
): Promise<TResponse> {
  return apiRequest<TResponse>(path, {
    ...init,
    headers: {
      ...init?.headers,
      Authorization: `Bearer ${accessToken}`,
    },
  });
}

export interface DocumentUploadInitializeRequest {
  filename: string;
  mime_type: string;
  size_bytes: number;
}

export interface DocumentRead {
  id: string;
  organization_id: string;
  uploaded_by_user_id: string;
  original_filename: string;
  display_name: string;
  mime_type: string;
  file_extension: string;
  size_bytes: number;
  status:
    | "pending_upload"
    | "uploaded"
    | "upload_failed"
    | "queued_for_processing"
    | "processing"
    | "ready_for_chunking"
    | "chunking"
    | "ready_for_embedding"
    | "chunking_failed"
    | "processing_failed"
    | "deleting";
  failure_reason: string | null;
  created_at: string;
  updated_at: string;
  uploaded_at: string | null;
  embedding_status: "not_started" | "processing" | "completed" | "failed";
  embedding_started_at: string | null;
  embedding_completed_at: string | null;
  embedding_error: string | null;
}

export interface DocumentUploadInitializeResponse {
  document: DocumentRead;
  upload: {
    bucket: string;
    path: string;
    token: string;
    signed_url: string | null;
  };
}

export interface DocumentDownloadResponse {
  signed_url: string;
  expires_in: number;
}

export interface DocumentProcessingStatusResponse {
  document_id: string;
  document_status: DocumentRead["status"];
  job_id: string | null;
  job_status: "pending" | "processing" | "completed" | "failed" | "retry_scheduled" | null;
  attempt_count: number;
  max_attempts: number | null;
  last_error: string | null;
  last_error_message: string | null;
  queued_at: string | null;
  started_at: string | null;
  completed_at: string | null;
  character_count: number | null;
  word_count: number | null;
  page_count: number | null;
}

export interface DocumentProcessResponse {
  document: DocumentRead;
  processing: DocumentProcessingStatusResponse;
}

export interface DocumentContentResponse {
  document_id: string;
  normalized_text: string;
  character_count: number;
  word_count: number;
  page_count: number | null;
  extraction_method: string;
  content_hash: string;
  language: string | null;
  metadata_json: Record<string, unknown>;
}

export interface DocumentChunkingStatusResponse {
  document_id: string;
  document_status: DocumentRead["status"];
  total_chunks: number;
  chunking_strategy: string;
  chunking_version: string;
  document_content_id: string | null;
}

export interface DocumentChunkItem {
  id: string;
  document_id: string;
  document_content_id: string;
  sequence_number: number;
  content_preview: string;
  content_hash: string;
  character_count: number;
  token_count: number;
  start_offset: number;
  end_offset: number;
  chunking_strategy: string;
  chunking_version: string;
  created_at: string;
  updated_at: string;
}

export interface DocumentChunkListResponse {
  document_id: string;
  document_status: DocumentRead["status"];
  total: number;
  limit: number;
  offset: number;
  chunks: DocumentChunkItem[];
}

export interface DocumentEmbeddingStatusResponse {
  document_id: string;
  status: "not_started" | "processing" | "completed" | "failed";
  total_chunks: number;
  embedded_chunks: number;
  failed_chunks: number;
  provider: string;
  model: string;
  dimensions: number;
  pipeline_version: string;
  started_at: string | null;
  completed_at: string | null;
  last_error_category: string | null;
}

export interface SemanticSearchRequest {
  query: string;
  top_k?: number;
  minimum_similarity?: number;
  document_ids?: string[];
}

export interface SemanticSearchResult {
  chunk_id: string;
  document_id: string;
  document_name: string;
  sequence_number: number;
  content: string;
  content_preview: string;
  similarity: number;
  start_offset: number;
  end_offset: number;
}

export interface SemanticSearchResponse {
  query: string;
  results: SemanticSearchResult[];
  metadata: {
    result_count: number;
    provider: string;
    model: string;
    dimensions: number;
    pipeline_version: string;
    top_k: number;
    minimum_similarity: number;
    duration_ms: number;
  };
}

export interface GroundedAnswerRequest {
  question: string;
  top_k?: number;
  minimum_similarity?: number;
  document_ids?: string[];
}

export interface GroundedAnswerSegment {
  text: string;
  citation_numbers: number[];
}

export interface GroundedAnswerCitation {
  number: number;
  source_id: string;
  document_id: string;
  document_name: string;
  chunk_id: string;
  sequence_number: number;
  content_preview: string;
  similarity: number;
  start_offset: number;
  end_offset: number;
}

export interface GroundedAnswerResponse {
  question: string;
  answer: string;
  segments: GroundedAnswerSegment[];
  insufficient_evidence: boolean;
  citations: GroundedAnswerCitation[];
  metadata: {
    retrieved_chunks: number;
    used_sources: number;
    provider: string | null;
    model: string | null;
    prompt_version: string;
    retrieval_duration_ms: number;
    generation_duration_ms: number;
    duration_ms: number;
    input_tokens: number | null;
    output_tokens: number | null;
    finish_reason: string | null;
  };
}

export type ConversationStatus = "active" | "archived";
export type ConversationMessageRole = "user" | "assistant";
export type ConversationMessageStatus = "pending" | "completed" | "failed" | "cancelled";

export interface ConversationRead {
  id: string;
  organization_id: string;
  created_by_user_id: string;
  title: string;
  status: ConversationStatus;
  last_message_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ConversationListItem extends ConversationRead {
  message_count: number;
}

export interface ConversationPage {
  conversations: ConversationListItem[];
  limit: number;
  offset: number;
}

export interface MessageCitationRead {
  id: string;
  source_number: number;
  source_id: string;
  document_id: string;
  document_chunk_id: string;
  document_name_snapshot: string;
  sequence_number: number;
  content_preview: string;
  start_offset: number;
  end_offset: number;
  similarity: number;
  created_at: string;
}

export interface ConversationMessageRead {
  id: string;
  organization_id: string;
  conversation_id: string;
  user_id: string | null;
  in_reply_to_message_id: string | null;
  role: ConversationMessageRole;
  status: ConversationMessageStatus;
  content: string;
  client_message_id: string | null;
  error_category: string | null;
  insufficient_evidence: boolean;
  generation_provider: string | null;
  generation_model: string | null;
  prompt_version: string | null;
  input_tokens: number | null;
  output_tokens: number | null;
  citations: MessageCitationRead[];
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}

export interface ConversationMessagePage {
  messages: ConversationMessageRead[];
  limit: number;
  offset: number;
}

export interface ChatSendResponse {
  user_message: ConversationMessageRead;
  assistant_message: ConversationMessageRead;
}

export async function listDocuments(
  organizationId: string,
  accessToken: string,
): Promise<DocumentRead[]> {
  return apiRequestWithAccessToken<DocumentRead[]>(
    `/api/v1/organizations/${organizationId}/documents`,
    accessToken,
    { cache: "no-store" },
  );
}

export async function initializeDocumentUpload(
  organizationId: string,
  accessToken: string,
  payload: DocumentUploadInitializeRequest,
): Promise<DocumentUploadInitializeResponse> {
  return apiRequestWithAccessToken<DocumentUploadInitializeResponse>(
    `/api/v1/organizations/${organizationId}/documents/uploads`,
    accessToken,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

export async function completeDocumentUpload(
  organizationId: string,
  documentId: string,
  accessToken: string,
): Promise<DocumentRead> {
  return apiRequestWithAccessToken<DocumentRead>(
    `/api/v1/organizations/${organizationId}/documents/${documentId}/complete`,
    accessToken,
    {
      method: "POST",
      body: JSON.stringify({}),
    },
  );
}

export async function createDocumentDownload(
  organizationId: string,
  documentId: string,
  accessToken: string,
): Promise<DocumentDownloadResponse> {
  return apiRequestWithAccessToken<DocumentDownloadResponse>(
    `/api/v1/organizations/${organizationId}/documents/${documentId}/download`,
    accessToken,
    { method: "POST" },
  );
}

export async function deleteDocument(
  organizationId: string,
  documentId: string,
  accessToken: string,
): Promise<void> {
  await apiRequestWithAccessToken<void>(
    `/api/v1/organizations/${organizationId}/documents/${documentId}`,
    accessToken,
    { method: "DELETE" },
  );
}

export async function processDocument(
  organizationId: string,
  documentId: string,
  accessToken: string,
): Promise<DocumentProcessResponse> {
  return apiRequestWithAccessToken<DocumentProcessResponse>(
    `/api/v1/organizations/${organizationId}/documents/${documentId}/process`,
    accessToken,
    { method: "POST" },
  );
}

export async function getDocumentProcessingStatus(
  organizationId: string,
  documentId: string,
  accessToken: string,
): Promise<DocumentProcessingStatusResponse> {
  return apiRequestWithAccessToken<DocumentProcessingStatusResponse>(
    `/api/v1/organizations/${organizationId}/documents/${documentId}/processing`,
    accessToken,
    { cache: "no-store" },
  );
}

export async function getDocumentContent(
  organizationId: string,
  documentId: string,
  accessToken: string,
): Promise<DocumentContentResponse> {
  return apiRequestWithAccessToken<DocumentContentResponse>(
    `/api/v1/organizations/${organizationId}/documents/${documentId}/content`,
    accessToken,
    { cache: "no-store" },
  );
}

export async function chunkDocument(
  organizationId: string,
  documentId: string,
  accessToken: string,
): Promise<DocumentChunkingStatusResponse> {
  return apiRequestWithAccessToken<DocumentChunkingStatusResponse>(
    `/api/v1/organizations/${organizationId}/documents/${documentId}/chunks`,
    accessToken,
    { method: "POST" },
  );
}

export async function rebuildDocumentChunks(
  organizationId: string,
  documentId: string,
  accessToken: string,
): Promise<DocumentChunkingStatusResponse> {
  return apiRequestWithAccessToken<DocumentChunkingStatusResponse>(
    `/api/v1/organizations/${organizationId}/documents/${documentId}/chunks/rebuild`,
    accessToken,
    { method: "POST" },
  );
}

export async function getDocumentChunkingStatus(
  organizationId: string,
  documentId: string,
  accessToken: string,
): Promise<DocumentChunkingStatusResponse> {
  return apiRequestWithAccessToken<DocumentChunkingStatusResponse>(
    `/api/v1/organizations/${organizationId}/documents/${documentId}/chunks/status`,
    accessToken,
    { cache: "no-store" },
  );
}

export async function listDocumentChunks(
  organizationId: string,
  documentId: string,
  accessToken: string,
): Promise<DocumentChunkListResponse> {
  return apiRequestWithAccessToken<DocumentChunkListResponse>(
    `/api/v1/organizations/${organizationId}/documents/${documentId}/chunks`,
    accessToken,
    { cache: "no-store" },
  );
}

export async function embedDocument(
  organizationId: string,
  documentId: string,
  accessToken: string,
): Promise<DocumentEmbeddingStatusResponse> {
  return apiRequestWithAccessToken<DocumentEmbeddingStatusResponse>(
    `/api/v1/organizations/${organizationId}/documents/${documentId}/embeddings`,
    accessToken,
    { method: "POST" },
  );
}

export async function rebuildDocumentEmbeddings(
  organizationId: string,
  documentId: string,
  accessToken: string,
): Promise<DocumentEmbeddingStatusResponse> {
  return apiRequestWithAccessToken<DocumentEmbeddingStatusResponse>(
    `/api/v1/organizations/${organizationId}/documents/${documentId}/embeddings/rebuild`,
    accessToken,
    { method: "POST" },
  );
}

export async function getDocumentEmbeddingStatus(
  organizationId: string,
  documentId: string,
  accessToken: string,
): Promise<DocumentEmbeddingStatusResponse> {
  return apiRequestWithAccessToken<DocumentEmbeddingStatusResponse>(
    `/api/v1/organizations/${organizationId}/documents/${documentId}/embeddings/status`,
    accessToken,
    { cache: "no-store" },
  );
}

export async function semanticSearch(
  organizationId: string,
  accessToken: string,
  payload: SemanticSearchRequest,
): Promise<SemanticSearchResponse> {
  return apiRequestWithAccessToken<SemanticSearchResponse>(
    `/api/v1/organizations/${organizationId}/search/semantic`,
    accessToken,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

export async function answerQuestion(
  organizationId: string,
  accessToken: string,
  payload: GroundedAnswerRequest,
): Promise<GroundedAnswerResponse> {
  return apiRequestWithAccessToken<GroundedAnswerResponse>(
    `/api/v1/organizations/${organizationId}/answers`,
    accessToken,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

export async function createConversation(
  organizationId: string,
  accessToken: string,
  title?: string,
): Promise<ConversationRead> {
  return apiRequestWithAccessToken<ConversationRead>(
    `/api/v1/organizations/${organizationId}/conversations`,
    accessToken,
    {
      method: "POST",
      body: JSON.stringify({ title }),
    },
  );
}

export async function listConversations(
  organizationId: string,
  accessToken: string,
): Promise<ConversationPage> {
  return apiRequestWithAccessToken<ConversationPage>(
    `/api/v1/organizations/${organizationId}/conversations`,
    accessToken,
    { cache: "no-store" },
  );
}

export async function listConversationMessages(
  organizationId: string,
  conversationId: string,
  accessToken: string,
): Promise<ConversationMessagePage> {
  return apiRequestWithAccessToken<ConversationMessagePage>(
    `/api/v1/organizations/${organizationId}/conversations/${conversationId}/messages`,
    accessToken,
    { cache: "no-store" },
  );
}

export async function sendConversationMessage(
  organizationId: string,
  conversationId: string,
  accessToken: string,
  payload: { content: string; client_message_id: string; document_ids?: string[] },
): Promise<ChatSendResponse> {
  return apiRequestWithAccessToken<ChatSendResponse>(
    `/api/v1/organizations/${organizationId}/conversations/${conversationId}/messages`,
    accessToken,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

export async function retryConversationMessage(
  organizationId: string,
  conversationId: string,
  messageId: string,
  accessToken: string,
): Promise<ChatSendResponse> {
  return apiRequestWithAccessToken<ChatSendResponse>(
    `/api/v1/organizations/${organizationId}/conversations/${conversationId}/messages/${messageId}/retry`,
    accessToken,
    { method: "POST" },
  );
}
