import getpass
import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
QUESTIONS_FILE = ROOT / "ai" / "guideline_eval_questions.json"
RESULTS_FILE = ROOT / "ai" / "guideline_eval_results.json"
API_BASE = "http://127.0.0.1:8000"
NOT_FOUND = "Not found in the available sources."


def post_json(path, payload, token=None, form=False):
    if form:
        data = urllib.parse.urlencode(payload).encode("utf-8")
        content_type = "application/x-www-form-urlencoded"
    else:
        data = json.dumps(payload).encode("utf-8")
        content_type = "application/json"

    headers = {"Content-Type": content_type}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    request = urllib.request.Request(
        f"{API_BASE}{path}",
        data=data,
        headers=headers,
        method="POST",
    )

    with urllib.request.urlopen(request, timeout=600) as response:
        return json.loads(response.read().decode("utf-8"))


def ask_yes_no(prompt):
    while True:
        answer = input(f"{prompt} [y/n]: ").strip().lower()
        if answer in {"y", "yes"}:
            return True
        if answer in {"n", "no"}:
            return False
        print("Enter y or n.")


def main():
    username = input("Senior demo username: ").strip()
    password = getpass.getpass("Password: ")

    try:
        login = post_json(
            "/api/auth/login",
            {
                "username": username,
                "password": password,
                "grant_type": "password",
            },
            form=True,
        )
    except urllib.error.HTTPError as error:
        print(f"Login failed: HTTP {error.code}")
        print(error.read().decode("utf-8", errors="replace"))
        return

    token = login["access_token"]
    questions = json.loads(QUESTIONS_FILE.read_text(encoding="utf-8"))
    results = []

    for item in questions:
        print(f"\n{item['id']}: {item['question']}")

        try:
            response = post_json(
                "/api/chat",
                {"question": item["question"]},
                token=token,
            )
        except urllib.error.HTTPError as error:
            print(f"Request failed: HTTP {error.code}")
            print(error.read().decode("utf-8", errors="replace"))
            return

        answer = str(response.get("answer", "")).strip()
        sources = response.get("sources", [])
        source_titles = {
            source.get("section_title", "").strip()
            for source in sources
        }
        expected_sections = set(item.get("expected_sections", []))
        retrieval_hit = bool(expected_sections & source_titles)

        print(f"Answer: {answer}")
        print(
            "Sources: "
            + (
                ", ".join(
                    f"{source.get('source_document')} — "
                    f"{source.get('section_title')}"
                    for source in sources
                )
                if sources
                else "(none)"
            )
        )

        if item["answerable"]:
            answer_correct = ask_yes_no(
                f"Is the answer supported by this expected answer: "
                f"{item['expected_answer']}"
            )
            citation_valid = ask_yes_no(
                "Does the answer cite the relevant guideline document and section?"
            )
        else:
            answer_correct = answer == NOT_FOUND
            citation_valid = True
            print(
                "Unanswerable check: "
                + ("PASS" if answer_correct else "FAIL")
            )

        results.append(
            {
                "id": item["id"],
                "question": item["question"],
                "answerable": item["answerable"],
                "expected_sections": item.get("expected_sections", []),
                "answer": answer,
                "sources": sources,
                "retrieval_hit": retrieval_hit,
                "answer_correct": answer_correct,
                "citation_valid": citation_valid,
            }
        )

    answerable = [item for item in results if item["answerable"]]
    unanswerable = [item for item in results if not item["answerable"]]

    metrics = {
        "question_count": len(results),
        "answerable_count": len(answerable),
        "unanswerable_count": len(unanswerable),
        "retrieval_hit_rate": (
            sum(item["retrieval_hit"] for item in answerable) / len(answerable)
            if answerable
            else 0
        ),
        "answer_correctness_rate": (
            sum(item["answer_correct"] for item in results) / len(results)
            if results
            else 0
        ),
        "citation_rate": (
            sum(item["citation_valid"] for item in answerable) / len(answerable)
            if answerable
            else 0
        ),
        "unanswerable_decline_rate": (
            sum(item["answer_correct"] for item in unanswerable)
            / len(unanswerable)
            if unanswerable
            else 0
        ),
    }

    report = {
        "evaluated_at_utc": datetime.now(timezone.utc).isoformat(),
        "metrics": metrics,
        "results": results,
    }
    RESULTS_FILE.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    print("\nEvaluation metrics:")
    for name, value in metrics.items():
        if name.endswith("_rate"):
            print(f"{name}: {value:.1%}")
        else:
            print(f"{name}: {value}")
    print(f"Saved results to: {RESULTS_FILE}")


if __name__ == "__main__":
    main()