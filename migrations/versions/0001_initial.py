"""문서·청크·감사 로그의 초기 스키마."""

from alembic import op

from copilot.config import Settings

revision = "0001"
down_revision = None


def upgrade() -> None:
    dim = Settings().embed_dim
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("""CREATE TABLE documents (
        id uuid PRIMARY KEY, source_path varchar NOT NULL UNIQUE, title varchar NOT NULL,
        doc_type varchar NOT NULL
            CHECK(doc_type IN ('sop','manual','alarm_guide','report_8d','adr','runbook')),
        acl_roles varchar[] NOT NULL, content_hash varchar NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now())""")
    op.execute(f"""CREATE TABLE chunks (
        id uuid PRIMARY KEY, document_id uuid NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
        ordinal integer NOT NULL, heading_path varchar NOT NULL, text varchar NOT NULL,
        char_count integer NOT NULL, embedding vector({dim}) NOT NULL, embed_model varchar NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(document_id, ordinal))""")
    op.execute("""CREATE TABLE audit_logs (
        id uuid PRIMARY KEY, at timestamptz NOT NULL DEFAULT now(), user_id varchar NOT NULL,
        roles varchar[] NOT NULL, question varchar NOT NULL, answer varchar NOT NULL,
        tool_calls jsonb NOT NULL, evidence_ids jsonb NOT NULL, guard_result jsonb NOT NULL,
        llm_profile varchar NOT NULL, llm_model varchar NOT NULL, latency_ms float NOT NULL)""")
    op.execute("CREATE INDEX ix_chunks_embedding ON chunks USING hnsw (embedding vector_cosine_ops)")
    op.execute("CREATE INDEX ix_documents_acl ON documents USING gin (acl_roles)")
    op.execute("CREATE INDEX ix_chunks_document_id ON chunks (document_id)")


def downgrade() -> None:
    for table in ("audit_logs", "chunks", "documents"):
        op.drop_table(table)
