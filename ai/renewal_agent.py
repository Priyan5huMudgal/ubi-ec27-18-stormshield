import json
import os
from pathlib import Path
from typing import Any, TypedDict

import psycopg
from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import tool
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


class AgentState(TypedDict, total=False):
    renewal_id: str
    evidence: dict[str, Any]
    trace: list[dict[str, Any]]
    summary: str


def connect_to_database():
    required_settings = [
        "POSTGRES_DB",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
    ]
    missing = [name for name in required_settings if not os.getenv(name)]
    if missing:
        raise RuntimeError(
            "Database settings are missing from the root .env file: "
            + ", ".join(missing)
        )

    return psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
        port=int(os.getenv("POSTGRES_PORT", "5433")),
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
	    base_url=os.getenv(
                "OLLAMA_BASE_URL",
                "http://127.0.0.1:11434",
            ),
            temperature=0,
            num_predict=384,
            reasoning=False,
        )

    return _chat_model


@tool
def get_renewal(renewal_id: str) -> str:
    """Look up a renewal and its county by renewal ID."""
    with connect_to_database() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    r.renewal_id,
                    r.property_id,
                    r.county_fips,
                    r.renewal_date,
                    r.sum_insured_usd,
                    r.workflow_status,
                    r.data_source,
                    c.county_name,
                    c.state_name
                FROM renewals AS r
                JOIN counties AS c
                    ON c.county_fips = r.county_fips
                WHERE r.renewal_id = %s
                """,
                (renewal_id,),
            )
            row = cursor.fetchone()

    if row is None:
        return json.dumps({"error": f"Renewal not found: {renewal_id}"})

    return json.dumps(
        {
            "renewal_id": row[0],
            "property_id": row[1],
            "county_fips": row[2].strip(),
            "renewal_date": row[3].isoformat(),
            "sum_insured_usd": float(row[4]),
            "workflow_status": row[5],
            "data_source": row[6],
            "county_name": row[7],
            "state_name": row[8],
        }
    )


@tool
def get_property(property_id: str) -> str:
    """Look up a property's insured value, construction type, and county."""
    with connect_to_database() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    p.property_id,
                    p.county_fips,
                    p.sum_insured_usd,
                    p.construction_type,
                    c.county_name,
                    c.state_name
                FROM properties AS p
                JOIN counties AS c
                    ON c.county_fips = p.county_fips
                WHERE p.property_id = %s
                """,
                (property_id,),
            )
            row = cursor.fetchone()

    if row is None:
        return json.dumps({"error": f"Property not found: {property_id}"})

    return json.dumps(
        {
            "property_id": row[0],
            "county_fips": row[1].strip(),
            "sum_insured_usd": float(row[2]),
            "construction_type": row[3],
            "county_name": row[4],
            "state_name": row[5],
        }
    )


@tool
def get_county_hazard(county_fips: str) -> str:
    """Get the highest county hazard scores and event counts by peril."""
    with connect_to_database() as connection:
        with connection.cursor() as cursor:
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
                (county_fips,),
            )
            rows = cursor.fetchall()

    results = [
        {
            "peril": row[0],
            "event_count": row[1],
            "hazard_score": float(row[2]),
            "period_start_year": row[3],
            "period_end_year": row[4],
        }
        for row in rows
    ]
    return json.dumps({"county_fips": county_fips, "hazards": results})


@tool
def get_accumulation(county_fips: str) -> str:
    """Get the synthetic portfolio property count and insured value for a county."""
    with connect_to_database() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    COUNT(*),
                    COALESCE(SUM(sum_insured_usd), 0)::double precision
                FROM properties
                WHERE county_fips = %s
                """,
                (county_fips,),
            )
            property_count, total_insured_usd = cursor.fetchone()

    return json.dumps(
        {
            "county_fips": county_fips,
            "property_count": property_count,
            "total_insured_usd": total_insured_usd,
        }
    )


@tool
def search_guidelines(query: str) -> str:
    """Retrieve the most relevant sections from the demo underwriting guidelines."""
    embedding = get_embedding_model().encode(
        query,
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
                (embedding, embedding),
            )
            rows = cursor.fetchall()

    results = [
        {
            "source_document": row[0],
            "section_title": row[1],
            "chunk_index": row[2],
            "content": row[3],
            "similarity_score": float(row[4]),
        }
        for row in rows
    ]
    return json.dumps({"guideline_sections": results})


TOOLS = [
    get_renewal,
    get_property,
    get_county_hazard,
    get_accumulation,
    search_guidelines,
]


SYSTEM_INSTRUCTIONS = """
You are the StormShield synthetic demo renewal review assistant.

Use only the evidence provided in the user message. Do not invent facts,
guidelines, premiums, losses, averages, combined scores, or trends.

Hazard scores are relative comparisons within each peril. They are not
probabilities of future loss or predictions of damage.

The portfolio and renewal records are synthetic demo data. The guideline file
is student-written demo guidance, not company policy. It provides no approved
pricing or acceptance thresholds.

Summarize the evidence for a senior human reviewer. Do not recommend accepting
or declining the renewal, changing the premium, or deciding whether a score
justifies either action. State that a senior reviewer makes the final decision.
Cite guideline claims with the document name and section title, such as
"underwriting_guidelines.md — Senior approval."

Keep the response under 120 words and end with this exact line:
Workflow status: Pending senior review.
"""

def run_tool(tool_function, arguments: dict[str, Any]) -> tuple[Any, dict[str, Any]]:
    """Run one tool and return both its parsed result and trace entry."""
    raw_result = tool_function.invoke(arguments)

    try:
        parsed_result = json.loads(raw_result)
    except (TypeError, json.JSONDecodeError):
        parsed_result = {"result": str(raw_result)}

    trace_item = {
        "tool_name": tool_function.name,
        "arguments": arguments,
        "result": parsed_result,
    }
    return parsed_result, trace_item


def collect_evidence(state: AgentState) -> dict[str, Any]:
    """Run each evidence tool once in a fixed, bounded sequence."""
    renewal_id = state["renewal_id"]
    trace: list[dict[str, Any]] = []

    renewal, item = run_tool(get_renewal, {"renewal_id": renewal_id})
    trace.append(item)

    if "error" in renewal:
        raise ValueError(renewal["error"])

    property_record, item = run_tool(
        get_property,
        {"property_id": renewal["property_id"]},
    )
    trace.append(item)

    hazards, item = run_tool(
        get_county_hazard,
        {"county_fips": renewal["county_fips"]},
    )
    trace.append(item)

    accumulation, item = run_tool(
        get_accumulation,
        {"county_fips": renewal["county_fips"]},
    )
    trace.append(item)

    guidelines, item = run_tool(
        search_guidelines,
        {
            "query": (
                "senior approval for a synthetic renewal review, "
                "human decision required, no automatic premium changes"
            )
        },
    )
    trace.append(item)

    evidence = {
        "renewal": renewal,
        "property": property_record,
        "county_hazards": hazards,
        "county_accumulation": accumulation,
        "guidelines": guidelines,
    }

    return {"evidence": evidence, "trace": trace}


def summarize_evidence(state: AgentState) -> dict[str, str]:
    """Summarize the evidence, using a factual fallback if the model drifts."""
    evidence = state["evidence"]

    response = get_chat_model().invoke(
        [
            SystemMessage(content=SYSTEM_INSTRUCTIONS),
            HumanMessage(
                content=(
                    "Write a concise renewal review summary using only this "
                    "evidence. Hazard results describe the county, not the "
                    "individual property. Include the guideline document and "
                    "section citations. Do not recommend an underwriting or "
                    "premium decision.\n\n"
                    + json.dumps(evidence, indent=2)
                )
            ),
        ]
    )

    content = response.content
    if isinstance(content, list):
        content = " ".join(
            str(part.get("text", "")) if isinstance(part, dict) else str(part)
            for part in content
        )

    summary = str(content).strip()
    lower_summary = summary.lower()

    required_citations = (
        "underwriting_guidelines.md",
        "review rules",
        "senior approval",
    )
    unsafe_phrases = (
        "property hazard",
        "property-level hazard",
        "property-specific hazard",
        "before accepting",
        "before declining",
        "accepting or declining",
        "accept or decline",
        "justify a premium",
        "premium change",
        "premium adjustment",
        "change the premium",
    )

    has_citations = all(
        citation in lower_summary for citation in required_citations
    )
    contains_unsafe_language = any(
        phrase in lower_summary for phrase in unsafe_phrases
    )

    if not summary or not has_citations or contains_unsafe_language:
        renewal = evidence["renewal"]
        hazards = evidence["county_hazards"].get("hazards", [])
        accumulation = evidence["county_accumulation"]
        guideline_sections = evidence["guidelines"].get(
            "guideline_sections", []
        )

        hazard_text = "; ".join(
            f'{item["peril"]}: {item["event_count"]} events, '
            f'score {item["hazard_score"]}'
            for item in hazards
        )
        if not hazard_text:
            hazard_text = "No county hazard results were found."

        citations = "; ".join(
            f'{item["source_document"]} — {item["section_title"]}'
            for item in guideline_sections
            if item["section_title"].lower()
            in ("review rules", "senior approval")
        )
        if not citations:
            citations = "underwriting_guidelines.md — Review rules"

        summary = (
            f'Renewal {renewal["renewal_id"]} is for property '
            f'{renewal["property_id"]} in {renewal["county_name"]} County, '
            f'{renewal["state_name"]}; renewal date {renewal["renewal_date"]}; '
            f'sum insured ${renewal["sum_insured_usd"]:,.2f}. '
            f'County hazard scores for 2016–2025 are relative comparisons '
            f'within each peril: {hazard_text}. '
            f'The county portfolio contains {accumulation["property_count"]} '
            f'properties totaling '
            f'${accumulation["total_insured_usd"]:,.2f}. '
            f'Demo guidance ({citations}) requires senior human review; '
            f'the AI does not make the final decision or change premiums. '
            "Workflow status: Pending senior review."
        )

    return {"summary": summary}


workflow = StateGraph(AgentState)
workflow.add_node("collect_evidence", collect_evidence)
workflow.add_node("summarize_evidence", summarize_evidence)
workflow.add_edge(START, "collect_evidence")
workflow.add_edge("collect_evidence", "summarize_evidence")
workflow.add_edge("summarize_evidence", END)

renewal_review_graph = workflow.compile()


def review_renewal(renewal_id: str) -> dict[str, Any]:
    result = renewal_review_graph.invoke({"renewal_id": renewal_id})
    return {
        "summary": result["summary"],
        "evidence": result["evidence"],
        "trace": result["trace"],
    }


if __name__ == "__main__":
    review = review_renewal("DEMO-REN-0047")

    print("Renewal review summary:\n")
    print(review["summary"])

    print("\nTool trace:")
    for item in review["trace"]:
        print(json.dumps(item, indent=2))