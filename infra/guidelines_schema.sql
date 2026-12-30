CREATE TABLE IF NOT EXISTS guideline_chunks (
    chunk_id bigserial PRIMARY KEY,
    source_document text NOT NULL,
    section_title text NOT NULL,
    chunk_index integer NOT NULL,
    content text NOT NULL,
    embedding vector(384) NOT NULL,
    UNIQUE (source_document, chunk_index)
);