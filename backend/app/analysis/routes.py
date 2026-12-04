import re
from contextlib import contextmanager
from decimal import Decimal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from ..agents.filing import investigate_filing
from ..agents.revenue import investigate_revenue
from ..agents.statement import investigate_statements
from ..database import Session
from ..retrieval import scoped_documents
from .filings import compare_risks
from .statements import AnalysisUnavailable, revenue_bridge, statement_checks

router = APIRouter(prefix="/analysis", tags=["analysis"])


class Reference(BaseModel):
    document_id: str = Field(min_length=1, max_length=64)
    year: int | None = Field(default=None, ge=1900, le=2200)


class RevenueScope(BaseModel):
    document_id: str = Field(min_length=1, max_length=64)
    earlier_year: int = Field(ge=1900, le=2200)
    later_year: int = Field(ge=1900, le=2200)


class FilingPair(BaseModel):
    earlier_id: str = Field(min_length=1, max_length=64)
    later_id: str = Field(min_length=1, max_length=64)


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=500)

    @field_validator("question")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("Enter a question.")
        return value.strip()


class RevenueQuestion(RevenueScope, Question):
    pass


class FilingQuestion(FilingPair, Question):
    pass


@contextmanager
def analysis_session():
    with Session() as db:
        try:
            yield db
        except AnalysisUnavailable as error:
            raise HTTPException(422, str(error)) from error


@router.post("/statement-checks")
def run_checks(request: Reference):
    with analysis_session() as db:
        document = scoped_documents(db, [request.document_id])[request.document_id]
        result = statement_checks(db, document, request.year)
    return {**result, "review": investigate_statements(result, request.document_id)}


@router.post("/revenue-drivers")
def run_bridge(request: RevenueScope):
    with analysis_session() as db:
        document = scoped_documents(db, [request.document_id])[request.document_id]
        return revenue_bridge(db, document, request.earlier_year, request.later_year)


def money(value, currency):
    number = Decimal(value)
    return f"{number:,.2f} {currency}"


def revenue_answer(result, question):
    rows = result["rows"]
    normalized = question.casefold()
    categories = [
        row for row in rows if re.search(rf"\b{re.escape(row['category'].casefold())}\b", normalized)
    ]
    negatives = sorted(
        (row for row in rows if Decimal(row["change"]) < 0), key=lambda row: Decimal(row["change"])
    )
    positives = sorted(
        (row for row in rows if Decimal(row["change"]) > 0), key=lambda row: -Decimal(row["change"])
    )
    currency = result["currency"]
    if "offset" in normalized and len(categories) == 2:
        ordered = sorted(categories, key=lambda row: Decimal(row["change"]))
        decrease, increase = (Decimal(row["change"]) for row in ordered)
        if decrease < 0 < increase:
            amount = min(-decrease, increase)
            pct = round(amount / increase * 100, 2)
            answer = (
                f"{ordered[0]['category']} fell by {money(-decrease, currency)}. That offset {pct}% "
                f"of {ordered[1]['category']}'s {money(increase, currency)} increase."
            )
            return {
                "answer": answer,
                "citations": [row[key]["citation"] for row in ordered for key in ("earlier", "later")],
            }
    if not categories:
        if re.search(r"\b(?:declin\w*|fell|decreas\w*|drag|negative|offset|drop\w*)\b", normalized):
            categories = negatives[:3]
        elif re.search(r"\b(?:largest|top|most|biggest)\b", normalized):
            categories = positives[:1]
        elif re.search(r"\b(?:total|overall|reconcil\w*)\b", normalized):
            answer = f"Reported revenue changed by {money(result['change'], currency)}."
            return {"answer": answer, "citations": [row["citation"] for row in result["totals"]]}
    if not categories:
        return {
            "answer": "Ask about a category shown in this breakdown, the largest contributor, a decline, or the overall change.",
            "citations": [],
        }
    lines = []
    for row in categories:
        answer = f"{row['category']} changed by {money(row['change'], currency)}."
        if row["share"] is not None:
            answer += f" Its share of the net change was {row['share']}%."
        lines.append(answer)
    return {
        "answer": "\n".join(lines),
        "citations": [row[key]["citation"] for row in categories for key in ("earlier", "later")],
    }


@router.post("/revenue-drivers/ask")
def ask_bridge(request: RevenueQuestion):
    bridge = run_bridge(request)
    return investigate_revenue(bridge, request.question, lambda: revenue_answer(bridge, request.question))


@router.post("/filing-changes")
def run_changes(request: FilingPair):
    with analysis_session() as db:
        documents = scoped_documents(db, [request.earlier_id, request.later_id])
        return compare_risks(db, documents[request.earlier_id], documents[request.later_id])


@router.post("/filing-changes/ask")
def ask_changes(request: FilingQuestion):
    return investigate_filing(
        run_changes(request), [request.earlier_id, request.later_id], request.question
    )
