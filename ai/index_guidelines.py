import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from pgvector.psycopg import register_vector
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parents[1]
GUIDELINE_FILE = ROOT / "docs" / "underwriting_guidelines.md"
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"


def split_into_sections(markdown):
    document_title = "Guideline"
    section_title = "Overview"
    section_lines = []
    sections = []

    for line in markdown.splitlines():
        if line.startswith("# "):
            document_title = line[2:].strip()
        elif line.startswith("## "):
            if section_lines:
                content = "\n".join(section_lines).strip()
                if content:
                    sections.append((section_title, content))
            section_title = line[3:].strip()
            section_lines = []
        else:
            section_lines.append(line)

    content = "\n".join(section_lines).strip()
    if content:
        sections.append((section_title, content))

    return [
        (title, f"{document_title}\nSection: {title}\n{content}")
        for title, content in sections
    ]


def main():
    load_dotenv(ROOT / ".env")

    required_settings = [
        "POSTGRES_DB",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
    ]
    missing = [name for name in required_settings if not os.getenv(name)]
    if missing:
        raise RuntimeError("Database settings are missing from the root .env file")

    markdown = GUIDELINE_FILE.read_text(encoding="utf-8")
    sections = split_into_sections(markdown)
    if not sections:
        raise ValueError(f"No guideline sections found in {GUIDELINE_FILE}")

    print(f"Loading local embedding model: {MODEL_NAME}")
    model = SentenceTransformer(MODEL_NAME)
    contents = [content for _, content in sections]
    embeddings = model.encode(contents, normalize_embeddings=True)

    with psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
        port=int(os.getenv("POSTGRES_PORT", "5433")),
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
    ) as connection:
        register_vector(connection)

        with connection.cursor() as cursor:
            cursor.execute(
                "DELETE FROM guideline_chunks WHERE source_document = %s",
                (GUIDELINE_FILE.name,),
            )

            for index, ((title, content), embedding) in enumerate(
                zip(sections, embeddings, strict=True),
                start=1,
            ):
                cursor.execute(
                    """
                    INSERT INTO guideline_chunks
                        (source_document, section_title, chunk_index, content, embedding)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (
                        GUIDELINE_FILE.name,
                        title,
                        index,
                        content,
                        embedding,
                    ),
                )

    print(f"Indexed {len(sections)} guideline sections")
    print("Source:", GUIDELINE_FILE.name)


if __name__ == "__main__":
    main()