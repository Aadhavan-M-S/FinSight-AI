import re
from decimal import Decimal

from sqlalchemy import select

from ..database import Session
from ..models import Evidence
from ..retrieval import scoped_documents, serialize_evidence
from .runner import Finding, Tool, run_agent

NOTE_TOPICS = {
    "fx": r"(?:effect.{0,45}exchange rate|foreign currency translation)",
    "restricted_cash": r"restricted cash",
    "units": r"(?:in (?:thousands|millions|billions)|rounding|rounding differences)",
}


def investigate_statements(result, document_id):
    checks = dict(zip(("balance_sheet", "cash_flow"), result["checks"]))

    def summary():
        lines, sources = [], []
        for check in checks.values():
            if check.get("reason"):
                lines.append(f"{check['title']} · Insufficient evidence. {check['reason']}")
                continue
            gap, tolerance = Decimal(check["gap"]), Decimal(check["tolerance"])
            status = "Reconciled" if check["status"] == "balanced" else "Difference needs review"
            lines.append(
                f"{check['title']} · {status}. Difference {gap:,} {check['currency']} "
                f"against a {tolerance:,} {check['currency']} rounding tolerance."
            )
            sources.extend(item["citation"] for item in check["inputs"])
        return Finding("\n".join(lines), sources)

    def inspect_inputs(check_name):
        check = checks.get(check_name)
        if check is None:
            return Finding("Choose balance_sheet or cash_flow.", selectable=False)
        if check.get("reason"):
            return Finding(f"{check['title']} · {check['reason']}")
        lines = [
            f"{item['label']} · {Decimal(item['value']):,} {item['currency']}" for item in check["inputs"]
        ]
        return Finding(
            f"{check['title']}, FY{check['year']} inputs\n" + "\n".join(lines),
            [item["citation"] for item in check["inputs"]],
        )

    def inspect_notes(topic):
        pattern = NOTE_TOPICS.get(topic)
        if pattern is None:
            return Finding("Choose fx, restricted_cash, or units.", selectable=False)
        relevant_pages = {
            item["citation"]["page"] for check in checks.values() for item in check.get("inputs", [])
        }
        with Session() as db:
            document = scoped_documents(db, [document_id])[document_id]
            rows = db.scalars(
                select(Evidence).where(Evidence.document_id == document.id, Evidence.kind == "text")
            )
            matches = []
            for row in rows:
                if topic == "units" and row.page not in relevant_pages:
                    continue
                if match := re.search(pattern, row.text, re.I):
                    matches.append((row, match.start()))
            matches.sort(key=lambda item: (item[0].page not in relevant_pages, item[0].page, item[0].id))
            evidence = [
                (
                    serialize_evidence(row, document),
                    row.text[max(0, start - 65) : start + 155],
                )
                for row, start in matches[:2]
            ]
        if not evidence:
            return Finding(
                f"No supporting disclosure found for {topic.replace('_', ' ')} in the selected filing."
            )
        return Finding(
            "Potentially relevant filing excerpts. These passages alone do not establish the cause of a gap.\n"
            + "\n".join(f"p. {source['page']} · {excerpt}" for source, excerpt in evidence),
            [source for source, _ in evidence],
        )

    initial = summary()
    return run_agent(
        instructions=(
            "You are the Statement Check Agent. Report the verified outcomes. "
            "If everything reconciles, finish with the summary. If there is a difference or missing input, "
            "inspect the affected check or supporting notes about exchange rates, restricted cash, or units. "
            "Include the reconciliation summary and the relevant investigation findings. "
            "Keep any discrepancy unresolved when the supporting evidence does not establish the cause."
        ),
        goal=f"Check the FY{result['year']} balance sheet and cash roll-forward.",
        context={"statuses": {key: value["status"] for key, value in checks.items()}},
        initial_label="Reconciled the balance sheet and cash roll-forward",
        initial=initial,
        tools={
            "inspect_inputs": Tool(
                "Inspected the reconciliation inputs",
                "Read the verified rows for balance_sheet or cash_flow.",
                inspect_inputs,
                ("check_name",),
            ),
            "inspect_notes": Tool(
                "Checked supporting filing notes",
                "Search the selected filing for fx, restricted_cash, or units.",
                inspect_notes,
                ("topic",),
            ),
        },
        fallback=lambda: initial,
    )
