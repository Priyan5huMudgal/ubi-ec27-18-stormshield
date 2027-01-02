from typing import Literal
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
import psycopg
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pgvector.psycopg import register_vector
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field
from pwdlib import PasswordHash
from sentence_transformers import SentenceTransformer


project_root = Path(__file__).resolve().parents[1]
load_dotenv(project_root / ".env")

app = FastAPI(title="StormShield API")

_embedding_model = None
_password_hash = PasswordHash.recommended()
_oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


class ReviewDecisionRequest(BaseModel):
    decision: Literal["approved", "declined", "referred"]
    note: str = Field(min_length=10, max_length=2000)

class GuidelineQuestionRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)

def create_access_token(username: str, role: str) -> tuple[str, int]:
    secret = os.getenv("JWT_SECRET_KEY")
    if not secret:
        raise RuntimeError("JWT_SECRET_KEY is missing from the root .env file")

    try:
        expires_minutes = int(
            os.getenv("JWT_ACCESS_TOKEN_EXPIRE_MINUTES", "30")
        )
    except ValueError as error:
        raise RuntimeError(
            "JWT_ACCESS_TOKEN_EXPIRE_MINUTES must be an integer"
        ) from error

    if expires_minutes < 1:
        raise RuntimeError(
            "JWT_ACCESS_TOKEN_EXPIRE_MINUTES must be at least 1"
        )

    expires_at = datetime.now(timezone.utc) + timedelta(
        minutes=expires_minutes
    )

    token = jwt.encode(
        {
            "sub": username,
            "role": role,
            "exp": expires_at,
        },
        secret,
        algorithm="HS256",
    )
    return token, expires_minutes * 60


def get_embedding_model():
    global _embedding_model

    if _embedding_model is None:
        _embedding_model = SentenceTransformer(
            "sentence-transformers/all-MiniLM-L6-v2"
        )

    return _embedding_model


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
        host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
        port=int(os.getenv("POSTGRES_PORT", "5433")),
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
    )


def get_current_user(token: str = Depends(_oauth2_scheme)) -> dict:
    secret = os.getenv("JWT_SECRET_KEY")
    if not secret:
        raise HTTPException(
            status_code=503,
            detail="JWT_SECRET_KEY is missing from the server environment",
        )

    try:
        claims = jwt.decode(token, secret, algorithms=["HS256"])
        username = claims.get("sub")
        if not isinstance(username, str) or not username:
            raise jwt.InvalidTokenError("Token has no username")
    except jwt.InvalidTokenError as error:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from error

    try:
        with connect_to_database() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT user_id, username, role, is_active
                    FROM users
                    WHERE username = %s
                    """,
                    (username,),
                )
                row = cursor.fetchone()
    except Exception as error:
        raise HTTPException(
            status_code=503,
            detail="Could not verify the account",
        ) from error

    if row is None or not row[3]:
        raise HTTPException(
            status_code=401,
            detail="Account is missing or inactive",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return {
        "user_id": row[0],
        "username": row[1],
        "role": row[2],
    }


def require_role(required_role: str):
    def check_role(current_user: dict = Depends(get_current_user)) -> dict:
        if current_user["role"] != required_role:
            raise HTTPException(
                status_code=403,
                detail="This action requires the senior reviewer role",
            )
        return current_user

    return check_role


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.post("/api/auth/login")
def login(form_data: OAuth2PasswordRequestForm = Depends()):
    username = form_data.username.strip()

    try:
        with connect_to_database() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT username, password_hash, role, is_active
                    FROM users
                    WHERE username = %s
                    """,
                    (username,),
                )
                row = cursor.fetchone()
    except Exception as error:
        raise HTTPException(
            status_code=503,
            detail="Could not check the account",
        ) from error

    if (
        row is None
        or not row[3]
        or not _password_hash.verify(form_data.password, row[1])
    ):
        raise HTTPException(
            status_code=401,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        access_token, expires_in = create_access_token(row[0], row[2])
    except RuntimeError as error:
        raise HTTPException(
            status_code=503,
            detail=str(error),
        ) from error

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": expires_in,
        "user": {
            "username": row[0],
            "role": row[2],
        },
    }


@app.get("/api/auth/me")
def get_logged_in_user(
    current_user: dict = Depends(get_current_user),
):
    return current_user


@app.get("/api/portfolio/summary")
def portfolio_summary(
    current_user: dict = Depends(get_current_user),
):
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
def top_hazard_counties(
    current_user: dict = Depends(get_current_user),
):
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


@app.get("/api/hazards")
def search_hazards(
    q: str = Query(default="", max_length=100),
    peril: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: dict = Depends(get_current_user),
):
    search_text = q.strip()
    search_pattern = f"%{search_text}%"
    peril_filter = peril or ""

    try:
        with connect_to_database() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT COUNT(*)
                    FROM hazard_scores AS h
                    JOIN counties AS c
                        ON c.county_fips = h.county_fips
                    WHERE (
                        %s = ''
                        OR c.county_name ILIKE %s
                        OR c.state_name ILIKE %s
                        OR trim(c.county_fips) ILIKE %s
                    )
                    AND (%s = '' OR h.peril = %s)
                    """,
                    (
                        search_text,
                        search_pattern,
                        search_pattern,
                        search_pattern,
                        peril_filter,
                        peril_filter,
                    ),
                )
                total = cursor.fetchone()[0]

                cursor.execute(
                    """
                    SELECT
                        c.county_fips,
                        c.county_name,
                        c.state_name,
                        h.peril,
                        h.hazard_score,
                        h.event_count,
                        h.period_start_year,
                        h.period_end_year,
                        COALESCE(exposure.property_count, 0),
                        COALESCE(exposure.total_insured_usd, 0)::double precision
                    FROM hazard_scores AS h
                    JOIN counties AS c
                        ON c.county_fips = h.county_fips
                    LEFT JOIN (
                        SELECT
                            county_fips,
                            COUNT(*) AS property_count,
                            SUM(sum_insured_usd) AS total_insured_usd
                        FROM properties
                        GROUP BY county_fips
                    ) AS exposure
                        ON exposure.county_fips = h.county_fips
                    WHERE (
                        %s = ''
                        OR c.county_name ILIKE %s
                        OR c.state_name ILIKE %s
                        OR trim(c.county_fips) ILIKE %s
                    )
                    AND (%s = '' OR h.peril = %s)
                    ORDER BY
                        h.hazard_score DESC,
                        h.event_count DESC,
                        c.state_name,
                        c.county_name
                    LIMIT %s OFFSET %s
                    """,
                    (
                        search_text,
                        search_pattern,
                        search_pattern,
                        search_pattern,
                        peril_filter,
                        peril_filter,
                        limit,
                        offset,
                    ),
                )
                rows = cursor.fetchall()

                cursor.execute(
                    """
                    SELECT DISTINCT peril
                    FROM hazard_scores
                    ORDER BY peril
                    """
                )
                available_perils = [row[0] for row in cursor.fetchall()]
    except Exception as error:
        raise HTTPException(
            status_code=503,
            detail="Could not search county hazard scores",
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
                "period_start_year": row[6],
                "period_end_year": row[7],
                "property_count": row[8],
                "total_insured_usd": float(row[9]),
            }
            for row in rows
        ],
        "total": total,
        "available_perils": available_perils,
    }

@app.get("/api/renewals/upcoming")
def upcoming_renewals(
    current_user: dict = Depends(get_current_user),
):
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
    current_user: dict = Depends(get_current_user),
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

@app.post("/api/chat")
def ask_guidelines(
    request: GuidelineQuestionRequest,
    current_user: dict = Depends(get_current_user),
):
    question = request.question.strip()
    if len(question) < 3:
        raise HTTPException(
            status_code=422,
            detail="Question must contain at least 3 non-space characters",
        )

    try:
        query_embedding = get_embedding_model().encode(
            question,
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
            detail="Could not retrieve guideline information",
        ) from error

    if not rows or float(rows[0][3]) < 0.38:
        return {
            "question": question,
            "answer": "Not found in the available sources.",
            "sources": [],
        }

    sources = [
        {
            "source_document": row[0],
            "section_title": row[1],
            "similarity_score": float(row[3]),
        }
        for row in rows
    ]

    context = "\n\n".join(
        f"Source: {row[0]} — {row[1]}\n{row[2]}"
        for row in rows
    )

    try:
        from langchain_core.messages import HumanMessage, SystemMessage
        from langchain_ollama import ChatOllama

        model = ChatOllama(
    	    model="qwen3.5:4b",
	    base_url=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
    	    temperature=0,
    	    num_predict=160,
    	    reasoning=False,
	)
        response = model.invoke(
            [
                SystemMessage(
    			content=(
        			"You answer questions using only the supplied synthetic demo "
        			"guideline excerpts. First check whether an excerpt directly gives "
        			"the answer. If it does, answer briefly and cite the document and "
        			"section, for example [underwriting_guidelines.md — Demo referral "
        			"rules]. Do not refuse when the answer is explicitly present. "
        			"If the excerpts do not contain the answer, reply exactly: "
        			"'Not found in the available sources.' Do not invent rules or "
        			"present demo guidance as company policy."
    			)
		),
                HumanMessage(
                    content=(
                        f"Question: {question}\n\n"
                        f"Retrieved guideline excerpts:\n{context}"
                    )
                ),
            ]
        )
        answer = str(response.content).strip()
    except Exception as error:
        raise HTTPException(
            status_code=503,
            detail="Could not generate a guideline-grounded answer",
        ) from error

    if not answer:
        answer = "Not found in the available sources."

    return {
        "question": question,
        "answer": answer,
        "sources": sources,
    }

@app.post("/api/renewals/{renewal_id}/review")
def run_renewal_review(
    renewal_id: str,
    current_user: dict = Depends(get_current_user),
):
    try:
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
                        current_user["username"],
                        Jsonb(
                            {
                                "model_name": CHAT_MODEL_NAME,
                                "actor_role": current_user["role"],
                            }
                        ),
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
    current_user: dict = Depends(get_current_user),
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


@app.post("/api/renewals/{renewal_id}/reviews/{review_id}/decision")
def record_senior_decision(
    renewal_id: str,
    review_id: int,
    request: ReviewDecisionRequest,
    current_user: dict = Depends(require_role("senior_reviewer")),
):
    note = request.note.strip()
    if len(note) < 10:
        raise HTTPException(
            status_code=422,
            detail="The decision note must contain at least 10 non-space characters",
        )

    try:
        with connect_to_database() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT review_status
                    FROM renewal_reviews
                    WHERE review_id = %s AND renewal_id = %s
                    FOR UPDATE
                    """,
                    (review_id, renewal_id),
                )
                row = cursor.fetchone()

                if row is None:
                    raise HTTPException(
                        status_code=404,
                        detail="Review not found for this renewal",
                    )

                if row[0] != "pending_review":
                    raise HTTPException(
                        status_code=409,
                        detail="A decision has already been recorded for this review",
                    )

                cursor.execute(
                    """
                    UPDATE renewal_reviews
                    SET
                        review_status = %s,
                        decision_note = %s,
                        decided_by = %s,
                        decided_at = now()
                    WHERE review_id = %s AND renewal_id = %s
                    RETURNING review_status, decided_at
                    """,
                    (
                        request.decision,
                        note,
                        current_user["username"],
                        review_id,
                        renewal_id,
                    ),
                )
                review_status, decided_at = cursor.fetchone()

                cursor.execute(
                    """
                    UPDATE renewals
                    SET workflow_status = %s
                    WHERE renewal_id = %s
                    """,
                    (request.decision, renewal_id),
                )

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
                        "senior_decision_recorded",
                        current_user["username"],
                        Jsonb(
                            {
                                "decision": request.decision,
                                "note": note,
                            }
                        ),
                    ),
                )
    except HTTPException:
        raise
    except Exception as error:
        raise HTTPException(
            status_code=503,
            detail="Could not save the senior review decision",
        ) from error

    return {
        "review_id": review_id,
        "renewal_id": renewal_id,
        "review_status": review_status,
        "decision_note": note,
        "decided_by": current_user["username"],
        "decided_at": decided_at.isoformat(),
    }