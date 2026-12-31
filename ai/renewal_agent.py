import json
import os
from pathlib import Path
from typing import Any, TypedDict

import psycopg
from dotenv import load_dotenv
from langchain_ollama import ChatOllama
from langgraph.graph import END, START, StateGraph
from pgvector.psycopg import register_vector
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

EMBEDDING_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
CHAT_MODEL_NAME = "qwen3.5:0.8b"

_embedding_model = None
_chat_model = None


class ReviewState(TypedDict, total=False):
    renewal_id: str
    question: str
    renewal: dict[str, Any]
    hazard_evidence: list[dict[str, Any]]
    guideline_evidence: list[dict[str, Any]]
    summary: str


def connect_to_database():
    required_settings = [
        "POSTGRES_DB",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
    ]
    missing = [name for name in required_settings if not os.getenv(name)]
    if missing:
        raise RuntimeError("Database settings are missing from the root .env file")

    return psycopg.connect(
        host="127.0.0.1",
        port=5433,
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
    )


def get_embedding_model():
    global _embedding_model

    if _embedding_model is None:
        _embedding_model = SentenceTransformer(EMBEDDING_MODEL_NAME)

    return _embedding_model


def get_chat_model():
    global _chat_model

    if _chat_model is None:
        _chat_model = ChatOllama(
    	    model=CHAT_MODEL_NAME,
    	    temperature=0,
    	    num_predict=520,
    	    reasoning=False,
	)

    return _chat_model


def load_review_context(state: ReviewState) -> dict[str, Any]:
    with connect_to_database() as connection:
        register_vector(connection)

        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    r.renewal_id,
                    r.property_id,
                    r.renewal_date,
                    r.sum_insured_usd,
                    r.workflow_status,
                    r.data_source,
                    c.county_fips,
                    c.county_name,
                    c.state_name
                FROM renewals AS r
                JOIN counties AS c
                    ON c.county_fips = r.county_fips
                WHERE r.renewal_id = %s
                """,
                (state["renewal_id"],),
            )
            row = cursor.fetchone()

            if row is None:
                raise ValueError(f"Renewal not found: {state['renewal_id']}")

            renewal = {
                "renewal_id": row[0],
                "property_id": row[1],
                "renewal_date": row[2].isoformat(),
                "sum_insured_usd": float(row[3]),
                "workflow_status": row[4],
                "data_source": row[5],
                "county_fips": row[6].strip(),
                "county_name": row[7],
                "state_name": row[8],
            }

            cursor.execute(
                """
                SELECT
                    peril,
                    event_count,
                    hazard_score,
                    period_start_year,
                    period_end_year
                FROM hazard_scores
                WHERE county_fips = %s
                ORDER BY hazard_score DESC, event_count DESC
                LIMIT 5
                """,
                (renewal["county_fips"],),
            )
            hazard_rows = cursor.fetchall()

            hazard_evidence = [
                {
                    "peril": hazard_row[0],
                    "event_count": hazard_row[1],
                    "hazard_score": float(hazard_row[2]),
                    "period_start_year": hazard_row[3],
                    "period_end_year": hazard_row[4],
                }
                for hazard_row in hazard_rows
            ]

            question = state.get("question") or (
                "Summarize the renewal evidence, hazard context, "
                "guideline instructions, and required senior review."
            )
            query_embedding = get_embedding_model().encode(
                question,
                normalize_embeddings=True,
            )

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
            guideline_rows = cursor.fetchall()

            guideline_evidence = [
                {
                    "source_document": guideline_row[0],
                    "section_title": guideline_row[1],
                    "chunk_index": guideline_row[2],
                    "content": guideline_row[3],
                    "similarity_score": float(guideline_row[4]),
                }
                for guideline_row in guideline_rows
            ]

    return {
        "renewal": renewal,
        "hazard_evidence": hazard_evidence,
        "guideline_evidence": guideline_evidence,
    }


def generate_review_summary(state: ReviewState) -> dict[str, str]:
    system_instructions = """
You are the StormShield synthetic demo renewal review assistant.

Use only the renewal facts, hazard evidence, and guideline excerpts supplied
in this request. Do not invent policy rules, premiums, losses, or missing facts.

The portfolio and renewal record are synthetic demo data. Hazard scores are
relative comparisons within each peril, not probabilities of future loss.

Summarize the evidence for a senior human reviewer. Do not accept or decline
the renewal, change its premium, or claim that a company policy exists.
Every case remains pending senior review.

Cite guideline statements with the source document and section title, for
example: [underwriting_guidelines.md — Senior approval].

Use these headings:
1. Renewal facts
2. Historical hazard context
3. Applicable demo guidance
4. Questions for the senior reviewer
5. Workflow status

Formatting: Use plain-text section labels. Do not use Markdown markers such as #, *, **, or backticks.
For hazard evidence, report only the exact peril, event count, score, and period supplied.
Do not calculate averages, combined scores, or changes over time.
Do not claim a trend unless year-by-year data is explicitly supplied.
If a fact is absent, say it was not provided.
Keep the complete response under 120 words. Cite only guideline sections you actually use. Always finish with: Workflow status: Pending senior review.
"""

    request = {
        "question": state.get("question", "Prepare the renewal review summary."),
        "renewal": state["renewal"],
        "hazard_evidence": state["hazard_evidence"],
        "guideline_evidence": state["guideline_evidence"],
    }

    response = get_chat_model().invoke(
        [
            ("system", system_instructions),
            ("human", json.dumps(request, indent=2)),
        ]
    )

    return {"summary": str(response.content)}


workflow = StateGraph(ReviewState)
workflow.add_node("load_review_context", load_review_context)
workflow.add_node("generate_review_summary", generate_review_summary)
workflow.add_edge(START, "load_review_context")
workflow.add_edge("load_review_context", "generate_review_summary")
workflow.add_edge("generate_review_summary", END)

renewal_review_graph = workflow.compile()


def review_renewal(
    renewal_id: str,
    question: str | None = None,
) -> ReviewState:
    initial_state: ReviewState = {"renewal_id": renewal_id}
    if question:
        initial_state["question"] = question

    return renewal_review_graph.invoke(initial_state)


if __name__ == "__main__":
    result = review_renewal("DEMO-REN-0047")
    print(result["summary"])
    print("\nRetrieved guideline citations:")
    for source in result["guideline_evidence"]:
        print(f"- {source['source_document']} — {source['section_title']}")