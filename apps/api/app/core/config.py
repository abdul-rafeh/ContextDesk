from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

API_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = Path(__file__).resolve().parents[4]


class Settings(BaseSettings):
    app_name: str = "ContextDesk API"
    app_env: str = "development"
    app_version: str = "0.1.0"
    public_frontend_url: str = "http://localhost:3000"
    api_v1_prefix: str = "/api/v1"
    database_url: str = Field(
        default="postgresql+asyncpg://postgres:password@localhost:5432/postgres"
    )
    alembic_database_url: str = ""
    database_migration_url: str = ""
    backend_cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:3000"]
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_pool_timeout_seconds: int = 30
    db_pool_recycle_seconds: int = 1800
    supabase_url: str = ""
    supabase_secret_key: str = ""
    supabase_service_role_key: str = ""
    supabase_jwt_issuer: str = ""
    supabase_jwt_audience: str = "authenticated"
    supabase_jwks_url: str = ""
    supabase_jwks_cache_ttl_seconds: int = 600
    supabase_documents_bucket: str = "contextdesk-documents"
    document_max_upload_bytes: int = 20 * 1024 * 1024
    document_upload_url_ttl_seconds: int = 7200
    document_download_url_ttl_seconds: int = 120
    document_max_extracted_characters: int = 5_000_000
    document_min_extracted_characters: int = 20
    document_processing_max_attempts: int = 3
    document_processing_retry_base_seconds: int = 30
    document_worker_poll_seconds: int = 3
    document_worker_batch_size: int = 1
    document_worker_id: str = ""
    document_temp_directory: str = ""
    chunk_size_tokens: int = 500
    chunk_overlap_tokens: int = 75
    chunk_min_tokens: int = 40
    chunking_strategy: str = "recursive_text"
    chunking_version: str = "v1"
    embedding_provider: str = "openai"
    openai_api_key: str = ""
    embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int = 1536
    embedding_batch_size: int = 64
    embedding_max_retries: int = 3
    embedding_pipeline_version: str = "v1"
    semantic_search_default_top_k: int = 5
    semantic_search_max_top_k: int = 20
    semantic_search_default_min_similarity: float = 0.0
    semantic_search_max_query_characters: int = 2000
    semantic_search_candidate_multiplier: int = 3
    semantic_search_max_candidates: int = 100
    semantic_search_max_document_filters: int = 50
    semantic_search_max_results_per_document: int = 3
    generation_provider: str = "openai"
    generation_model: str = "gpt-4.1-mini"
    generation_max_output_tokens: int = 700
    generation_temperature: float = 0.0
    generation_request_timeout_seconds: int = 60
    generation_max_retries: int = 2
    rag_prompt_version: str = "v1"
    rag_retrieval_top_k: int = 6
    rag_minimum_similarity: float | None = None
    rag_max_question_characters: int = 2000
    rag_max_sources: int = 8
    rag_max_sources_per_document: int = 3
    rag_max_context_tokens: int = 6000
    rag_reserved_output_tokens: int = 700
    rag_max_segments: int = 6
    chat_max_user_message_characters: int = 4000
    chat_max_history_messages: int = 12
    chat_max_history_tokens: int = 2000
    chat_max_title_characters: int = 80
    chat_allow_one_active_generation: bool = True
    chat_streaming_enabled: bool = False
    chat_stream_heartbeat_seconds: int = 15
    chat_default_page_size: int = 30
    chat_max_page_size: int = 100
    redis_url: str = ""
    queue_name: str = "contextdesk"
    worker_concurrency: int = 1
    worker_max_jobs_per_process: int = 0
    job_default_max_attempts: int = 5
    job_retry_base_seconds: int = 5
    job_retry_max_seconds: int = 900
    job_heartbeat_seconds: int = 30
    job_stale_after_seconds: int = 600
    abandoned_upload_max_age_hours: int = 24
    rate_limit_enabled: bool = False
    rate_limit_search_requests_per_minute: int = 30
    rate_limit_generation_requests_per_minute: int = 10
    rate_limit_rebuild_requests_per_hour: int = 10
    metrics_enabled: bool = True
    metrics_path: str = "/metrics"
    audit_logging_enabled: bool = True
    error_monitoring_enabled: bool = False
    error_monitoring_dsn: str = ""
    document_pipeline_async_enabled: bool = True
    request_id_header: str = "X-Request-ID"
    max_request_id_length: int = 128

    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", API_DIR / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @field_validator("backend_cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("rag_minimum_similarity", mode="before")
    @classmethod
    def parse_optional_similarity(cls, value: str | float | None) -> float | None:
        if value == "":
            return None
        if isinstance(value, str):
            return float(value)
        return value

    @model_validator(mode="after")
    def validate_chunking_settings(self) -> "Settings":
        if self.chunk_size_tokens <= 0:
            raise ValueError("CHUNK_SIZE_TOKENS must be greater than 0")
        if self.chunk_overlap_tokens < 0:
            raise ValueError("CHUNK_OVERLAP_TOKENS must be greater than or equal to 0")
        if self.chunk_overlap_tokens >= self.chunk_size_tokens:
            raise ValueError("CHUNK_OVERLAP_TOKENS must be smaller than CHUNK_SIZE_TOKENS")
        if self.chunk_min_tokens < 0:
            raise ValueError("CHUNK_MIN_TOKENS must be greater than or equal to 0")
        if self.chunk_min_tokens > self.chunk_size_tokens:
            raise ValueError("CHUNK_MIN_TOKENS must be smaller than or equal to CHUNK_SIZE_TOKENS")
        if self.chunking_strategy != "recursive_text":
            raise ValueError("CHUNKING_STRATEGY must be recursive_text")
        if not self.chunking_version.strip():
            raise ValueError("CHUNKING_VERSION cannot be empty")
        if self.embedding_provider not in {"openai", "fake"}:
            raise ValueError("EMBEDDING_PROVIDER must be openai or fake")
        if not self.embedding_model.strip():
            raise ValueError("EMBEDDING_MODEL cannot be empty")
        if self.embedding_dimensions != 1536:
            raise ValueError(
                "EMBEDDING_DIMENSIONS must be 1536 until a new vector-dimension migration exists"
            )
        if self.embedding_batch_size <= 0:
            raise ValueError("EMBEDDING_BATCH_SIZE must be greater than 0")
        if self.embedding_batch_size > 2048:
            raise ValueError("EMBEDDING_BATCH_SIZE must be less than or equal to 2048")
        if self.embedding_max_retries < 0:
            raise ValueError("EMBEDDING_MAX_RETRIES must be greater than or equal to 0")
        if self.embedding_max_retries > 10:
            raise ValueError("EMBEDDING_MAX_RETRIES must be less than or equal to 10")
        if not self.embedding_pipeline_version.strip():
            raise ValueError("EMBEDDING_PIPELINE_VERSION cannot be empty")
        if self.semantic_search_default_top_k <= 0:
            raise ValueError("SEMANTIC_SEARCH_DEFAULT_TOP_K must be greater than 0")
        if self.semantic_search_max_top_k <= 0:
            raise ValueError("SEMANTIC_SEARCH_MAX_TOP_K must be greater than 0")
        if self.semantic_search_default_top_k > self.semantic_search_max_top_k:
            raise ValueError(
                "SEMANTIC_SEARCH_DEFAULT_TOP_K must be less than or equal to "
                "SEMANTIC_SEARCH_MAX_TOP_K"
            )
        if not 0.0 <= self.semantic_search_default_min_similarity <= 1.0:
            raise ValueError("SEMANTIC_SEARCH_DEFAULT_MIN_SIMILARITY must be between 0 and 1")
        if self.semantic_search_max_query_characters <= 0:
            raise ValueError("SEMANTIC_SEARCH_MAX_QUERY_CHARACTERS must be greater than 0")
        if self.semantic_search_candidate_multiplier <= 0:
            raise ValueError("SEMANTIC_SEARCH_CANDIDATE_MULTIPLIER must be greater than 0")
        if self.semantic_search_max_candidates < self.semantic_search_max_top_k:
            raise ValueError(
                "SEMANTIC_SEARCH_MAX_CANDIDATES must be greater than or equal to "
                "SEMANTIC_SEARCH_MAX_TOP_K"
            )
        if self.semantic_search_max_document_filters <= 0:
            raise ValueError("SEMANTIC_SEARCH_MAX_DOCUMENT_FILTERS must be greater than 0")
        if self.semantic_search_max_results_per_document <= 0:
            raise ValueError("SEMANTIC_SEARCH_MAX_RESULTS_PER_DOCUMENT must be greater than 0")
        if self.generation_provider not in {"openai", "fake"}:
            raise ValueError("GENERATION_PROVIDER must be openai or fake")
        if not self.generation_model.strip():
            raise ValueError("GENERATION_MODEL cannot be empty")
        if self.generation_max_output_tokens <= 0:
            raise ValueError("GENERATION_MAX_OUTPUT_TOKENS must be greater than 0")
        if self.generation_request_timeout_seconds <= 0:
            raise ValueError("GENERATION_REQUEST_TIMEOUT_SECONDS must be greater than 0")
        if self.generation_max_retries < 0 or self.generation_max_retries > 5:
            raise ValueError("GENERATION_MAX_RETRIES must be between 0 and 5")
        if self.generation_temperature < 0.0 or self.generation_temperature > 2.0:
            raise ValueError("GENERATION_TEMPERATURE must be between 0 and 2")
        if not self.rag_prompt_version.strip():
            raise ValueError("RAG_PROMPT_VERSION cannot be empty")
        if self.rag_retrieval_top_k <= 0:
            raise ValueError("RAG_RETRIEVAL_TOP_K must be greater than 0")
        if self.rag_retrieval_top_k > self.semantic_search_max_top_k:
            raise ValueError("RAG_RETRIEVAL_TOP_K must not exceed SEMANTIC_SEARCH_MAX_TOP_K")
        if (
            self.rag_minimum_similarity is not None
            and not 0.0 <= self.rag_minimum_similarity <= 1.0
        ):
            raise ValueError("RAG_MINIMUM_SIMILARITY must be between 0 and 1 when configured")
        if self.rag_max_question_characters <= 0:
            raise ValueError("RAG_MAX_QUESTION_CHARACTERS must be greater than 0")
        if self.rag_max_sources <= 0:
            raise ValueError("RAG_MAX_SOURCES must be greater than 0")
        if self.rag_max_sources_per_document <= 0:
            raise ValueError("RAG_MAX_SOURCES_PER_DOCUMENT must be greater than 0")
        if self.rag_max_context_tokens <= 0:
            raise ValueError("RAG_MAX_CONTEXT_TOKENS must be greater than 0")
        if self.rag_reserved_output_tokens <= 0:
            raise ValueError("RAG_RESERVED_OUTPUT_TOKENS must be greater than 0")
        if self.rag_max_context_tokens <= self.rag_reserved_output_tokens:
            raise ValueError("RAG_MAX_CONTEXT_TOKENS must exceed RAG_RESERVED_OUTPUT_TOKENS")
        if self.rag_max_segments <= 0 or self.rag_max_segments > 20:
            raise ValueError("RAG_MAX_SEGMENTS must be between 1 and 20")
        if self.chat_max_user_message_characters <= 0:
            raise ValueError("CHAT_MAX_USER_MESSAGE_CHARACTERS must be greater than 0")
        if self.chat_max_history_messages < 0:
            raise ValueError("CHAT_MAX_HISTORY_MESSAGES must be greater than or equal to 0")
        if self.chat_max_history_tokens <= 0:
            raise ValueError("CHAT_MAX_HISTORY_TOKENS must be greater than 0")
        if self.chat_max_title_characters <= 0:
            raise ValueError("CHAT_MAX_TITLE_CHARACTERS must be greater than 0")
        if self.chat_stream_heartbeat_seconds <= 0:
            raise ValueError("CHAT_STREAM_HEARTBEAT_SECONDS must be greater than 0")
        if self.chat_default_page_size <= 0:
            raise ValueError("CHAT_DEFAULT_PAGE_SIZE must be greater than 0")
        if self.chat_max_page_size < self.chat_default_page_size:
            raise ValueError("CHAT_MAX_PAGE_SIZE must be greater than or equal to default")
        if self.db_pool_size <= 0:
            raise ValueError("DB_POOL_SIZE must be greater than 0")
        if self.db_max_overflow < 0:
            raise ValueError("DB_MAX_OVERFLOW must be greater than or equal to 0")
        if self.db_pool_timeout_seconds <= 0:
            raise ValueError("DB_POOL_TIMEOUT_SECONDS must be greater than 0")
        if self.db_pool_recycle_seconds <= 0:
            raise ValueError("DB_POOL_RECYCLE_SECONDS must be greater than 0")
        if not self.queue_name.strip():
            raise ValueError("QUEUE_NAME cannot be empty")
        if self.worker_concurrency <= 0:
            raise ValueError("WORKER_CONCURRENCY must be greater than 0")
        if self.worker_max_jobs_per_process < 0:
            raise ValueError("WORKER_MAX_JOBS_PER_PROCESS must be greater than or equal to 0")
        if self.job_default_max_attempts <= 0:
            raise ValueError("JOB_DEFAULT_MAX_ATTEMPTS must be greater than 0")
        if self.job_retry_base_seconds <= 0:
            raise ValueError("JOB_RETRY_BASE_SECONDS must be greater than 0")
        if self.job_retry_max_seconds < self.job_retry_base_seconds:
            raise ValueError("JOB_RETRY_MAX_SECONDS must be greater than or equal to base")
        if self.job_heartbeat_seconds <= 0:
            raise ValueError("JOB_HEARTBEAT_SECONDS must be greater than 0")
        if self.job_stale_after_seconds <= self.job_heartbeat_seconds:
            raise ValueError("JOB_STALE_AFTER_SECONDS must exceed JOB_HEARTBEAT_SECONDS")
        if self.abandoned_upload_max_age_hours <= 0:
            raise ValueError("ABANDONED_UPLOAD_MAX_AGE_HOURS must be greater than 0")
        if self.rate_limit_search_requests_per_minute <= 0:
            raise ValueError("RATE_LIMIT_SEARCH_REQUESTS_PER_MINUTE must be greater than 0")
        if self.rate_limit_generation_requests_per_minute <= 0:
            raise ValueError("RATE_LIMIT_GENERATION_REQUESTS_PER_MINUTE must be greater than 0")
        if self.rate_limit_rebuild_requests_per_hour <= 0:
            raise ValueError("RATE_LIMIT_REBUILD_REQUESTS_PER_HOUR must be greater than 0")
        if not self.metrics_path.startswith("/"):
            raise ValueError("METRICS_PATH must start with /")
        if self.max_request_id_length <= 0 or self.max_request_id_length > 256:
            raise ValueError("MAX_REQUEST_ID_LENGTH must be between 1 and 256")
        if self.app_env.lower() == "production":
            if "*" in self.backend_cors_origins:
                raise ValueError("BACKEND_CORS_ORIGINS cannot contain * in production")
            if not self.public_frontend_url:
                raise ValueError("PUBLIC_FRONTEND_URL is required in production")
            if self.generation_provider == "openai" and not self.openai_api_key:
                raise ValueError("OPENAI_API_KEY is required when GENERATION_PROVIDER=openai")
            if self.embedding_provider == "openai" and not self.openai_api_key:
                raise ValueError("OPENAI_API_KEY is required when EMBEDDING_PROVIDER=openai")
        return self

    @property
    def is_development(self) -> bool:
        return self.app_env.lower() == "development"

    @property
    def migration_database_url(self) -> str:
        return self.database_migration_url or self.alembic_database_url or self.database_url

    @property
    def resolved_supabase_storage_key(self) -> str:
        return self.supabase_secret_key or self.supabase_service_role_key

    @property
    def resolved_supabase_jwt_issuer(self) -> str:
        if self.supabase_jwt_issuer:
            return self.supabase_jwt_issuer.rstrip("/")
        if self.supabase_url:
            return f"{self.supabase_url.rstrip('/')}/auth/v1"
        return ""

    @property
    def resolved_supabase_jwks_url(self) -> str:
        if self.supabase_jwks_url:
            return self.supabase_jwks_url
        if self.supabase_url:
            return f"{self.supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json"
        return ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
