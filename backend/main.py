import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pgvector.psycopg import register_vector
from sentence_transformers import SentenceTransformer

from psycopg.types.json import Jsonb

project_root = Path(__file__).resolve().parents[1]
load_dotenv(project_root / ".env")

app = FastAPI(title="StormShield API")

_embedding_model = None


def get_embedding_model():
    global _embedding_model

    if _embedding_model is None:
        _embedding_model = SentenceTransformer(
            "sentence-transformers/all-MiniLM-L6-v2"
        )

    return _embedding_model


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


def connect_to_database():
    required_settings = [
        "POSTGRES_DB",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
    ]
    missing = [name for name in required_settings if not os.getenv(name)]
    if missing:
        raise RuntimeError(
            "Database settings are missing from the root .env file"
        )

    return psycopg.connect(
        host="127.0.0.1",
        port=5433,
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
    )


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.get("/api/portfolio/summary")
def portfolio_summary():
    try:
        with connect_to_database() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        COUNT(*),
                        COALESCE(SUM(sum_insured_usd), 0)::double precision
                    FROM properties
                    """
                )
                property_count, total_insured_usd = cursor.fetchone()
    except Exception as error:
        raise HTTPException(
            status_code=503,
            detail="Could not read the portfolio from the database",
        ) from error

    return {
        "property_count": property_count,
        "total_insured_usd": total_insured_usd,
    }


@app.get("/api/hazards/top-counties")
def top_hazard_counties():
    try:
        with connect_to_database() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        c.county_fips,
                        c.county_name,
                        c.state_name,
                        h.peril,
                        h.hazard_score,
                        h.event_count
                    FROM hazard_scores AS h
                    JOIN counties AS c
                        ON c.county_fips = h.county_fips
                    ORDER BY
                        h.hazard_score DESC,
                        h.event_count DESC,
                        c.state_name,
                        c.county_name
                    LIMIT 5
                    """
                )
                rows = cursor.fetchall()
    except Exception as error:
        raise HTTPException(
            status_code=503,
            detail="Could not read hazard scores from the database",
        ) from error

    return {
        "items": [
            {
                "county_fips": row[0].strip(),
                "county_name": row[1],
                "state_name": row[2],
                "peril": row[3],
                "hazard_score": float(row[4]),
                "event_count": row[5],
            }
            for row in rows
        ]
    }


@app.get("/api/renewals/upcoming")
def upcoming_renewals():
    try:
        with connect_to_database() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        r.renewal_id,
                        r.property_id,
                        c.county_name,
                        c.state_name,
                        r.renewal_date,
                        r.sum_insured_usd,
                        r.workflow_status
                    FROM renewals AS r
                    JOIN counties AS c
                        ON c.county_fips = r.county_fips
                    WHERE r.renewal_date >= CURRENT_DATE
                    ORDER BY r.renewal_date, r.renewal_id
                    LIMIT 5
                    """
                )
                rows = cursor.fetchall()
    except Exception as error:
        raise HTTPException(
            status_code=503,
            detail="Could not read upcoming renewals from the database",
        ) from error

    return {
        "items": [
            {
                "renewal_id": row[0],
                "property_id": row[1],
                "county_name": row[2],
                "state_name": row[3],
                "renewal_date": row[4].isoformat(),
                "sum_insured_usd": float(row[5]),
                "workflow_status": row[6],
            }
            for row in rows
        ]
    }


@app.get("/api/guidelines/search")
def search_guidelines(
    q: str = Query(..., min_length=3, max_length=1000),
):
    try:
        query_embedding = get_embedding_model().encode(
            q,
            normalize_embeddings=True,
        )

        with connect_to_database() as connection:
            register_vector(connection)

            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        source_document,
                        section_title,
                        chunk_index,
                        content,
                        1 - (embedding <=> %s) AS similarity_score
                    FROM guideline_chunks
                    ORDER BY embedding <=> %s
                    LIMIT 3
                    """,
                    (query_embedding, query_embedding),
                )
                rows = cursor.fetchall()
    except Exception as error:
        raise HTTPException(
            status_code=503,
            detail="Could not search the guideline document",
        ) from error

    return {
        "items": [
            {
                "source_document": row[0],
                "section_title": row[1],
                "chunk_index": row[2],
                "content": row[3],
                "similarity_score": float(row[4]),
            }
            for row in rows
        ]
    }


@app.post("/api/renewals/{renewal_id}/review")
def run_renewal_review(renewal_id: str):
    try:
        # Load the AI code only when this endpoint is called.
        from ai.renewal_agent import CHAT_MODEL_NAME, review_renewal

        review = review_renewal(renewal_id)
    except ValueError as error:
        if str(error).startswith("Renewal not found:"):
            raise HTTPException(
                status_code=404,
                detail=str(error),
            ) from error

        raise HTTPException(
            status_code=503,
            detail="Could not prepare the renewal review",
        ) from error
    except Exception as error:
        raise HTTPException(
            status_code=503,
            detail=(
                "Could not generate the renewal review. Check that the "
                "database and local Ollama model are available."
            ),
        ) from error

    try:
        with connect_to_database() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO renewal_reviews (
                        renewal_id,
                        model_name,
                        summary,
                        evidence,
                        tool_trace,
                        review_status
                    )
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING review_id, generated_at, review_status
                    """,
                    (
                        renewal_id,
                        CHAT_MODEL_NAME,
                        review["summary"],
                        Jsonb(review["evidence"]),
                        Jsonb(review["trace"]),
                        "pending_review",
                    ),
                )
                review_id, generated_at, review_status = cursor.fetchone()

                cursor.execute(
                    """
                    INSERT INTO audit_log (
                        renewal_id,
                        review_id,
                        action,
                        actor,
                        details
                    )
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (
                        renewal_id,
                        review_id,
                        "ai_review_generated",
                        "system",
                        Jsonb({"model_name": CHAT_MODEL_NAME}),
                    ),
                )
    except Exception as error:
        raise HTTPException(
            status_code=503,
            detail="The review was generated but could not be saved",
        ) from error

    return {
        "review_id": review_id,
        "renewal_id": renewal_id,
        "generated_at": generated_at.isoformat(),
        "review_status": review_status,
        "summary": review["summary"],
        "evidence": review["evidence"],
        "trace": review["trace"],
    }
@app.get("/api/renewals/{renewal_id}/reviews")
def get_saved_renewal_reviews(
    renewal_id: str,
    limit: int = Query(default=10, ge=1, le=50),
):
    try:
        with connect_to_database() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        review_id,
                        renewal_id,
                        generated_at,
                        review_status,
                        model_name,
                        summary,
                        evidence,
                        tool_trace
                    FROM renewal_reviews
                    WHERE renewal_id = %s
                    ORDER BY generated_at DESC, review_id DESC
                    LIMIT %s
                    """,
                    (renewal_id, limit),
                )
                rows = cursor.fetchall()
    except Exception as error:
        raise HTTPException(
            status_code=503,
            detail="Could not read saved renewal reviews from the database",
        ) from error

    return {
        "items": [
            {
                "review_id": row[0],
                "renewal_id": row[1],
                "generated_at": row[2].isoformat(),
                "review_status": row[3],
                "model_name": row[4],
                "summary": row[5],
                "evidence": row[6],
                "trace": row[7],
            }
            for row in rows
        ]
    }