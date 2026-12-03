import pytest
from fastapi.testclient import TestClient

from app.benchmarks.lab import evaluate_pair
from app.benchmarks.schemas import Passage, Record, RunRequest
from app.database import Session
from app.extraction import numeric_row
from app.main import app
from app.models import Company, Document, Evidence


@pytest.fixture
def workspace():
    with TestClient(app) as client:
        with Session.begin() as db:
            company = Company(name="Example Holdings", normalized_name="analysis fixture holdings")
            db.add(company)
            db.flush()
            older = Document(
                filename="Earlier.pdf",
                digest="analysis-older",
                company_id=company.id,
                company_name=company.name,
                year=2021,
                status="completed",
                page_count=6,
            )
            latest = Document(
                filename="Latest.pdf",
                digest="analysis-latest",
                company_id=company.id,
                company_name=company.name,
                year=2022,
                status="completed",
                page_count=6,
            )
            db.add_all([older, latest])
            db.flush()
            company_id, older_id, latest_id = company.id, older.id, latest.id

            def add(document, id_, page, value, section="", table=None, years=None, values=None):
                if table:
                    structure = {
                        "label": value,
                        "years": years,
                        "values": values,
                        "currency": "USD",
                        "scale": "million",
                        "basis": "consolidated",
                        "primary_statement": table in {"balance", "cash", "income"},
                    }
                else:
                    structure = {}
                db.add(
                    Evidence(
                        id=f"analysis-{id_}",
                        document_id=document.id,
                        page=page,
                        section=section,
                        kind="table" if table else "text",
                        text=value,
                        normalized=value,
                        table_id=table,
                        structure=structure,
                        boxes=[],
                    )
                )

            for i, (label, value) in enumerate(
                [
                    ("Total assets", "100"),
                    ("Total liabilities", "70"),
                    ("Total stockholders' equity", "30"),
                ]
            ):
                add(
                    latest,
                    f"balance-{i}",
                    1,
                    label,
                    "Consolidated balance sheets",
                    "balance",
                    [2022],
                    [value],
                )
            for i, (label, value) in enumerate(
                [
                    ("Cash and cash equivalents, beginning of period", "25"),
                    ("Net cash from operations", "18"),
                    ("Net cash used in investing", "(5)"),
                    ("Net cash used in financing", "(3)"),
                    ("Effect of foreign exchange rates on cash and cash equivalents", "(1)"),
                    ("Cash and cash equivalents, end of period", "34"),
                ]
            ):
                add(
                    latest,
                    f"cash-{i}",
                    2,
                    label,
                    "Consolidated statements of cash flows",
                    "cash",
                    [2022],
                    [value],
                )
            add(
                latest,
                "total",
                3,
                "Total net sales",
                "Income statements",
                "income",
                [2022, 2021],
                ["125", "100"],
            )
            add(
                latest,
                "disclosure",
                4,
                "Net sales disaggregated by significant products and services (in millions)",
            )
            for i, (name, newer, older_value) in enumerate(
                [
                    ("Hardware", "61", "65"),
                    ("Services", "64", "35"),
                    ("Total net sales", "125", "100"),
                ]
            ):
                add(
                    latest,
                    f"sales-{i}",
                    4,
                    name,
                    "Financial table",
                    "products",
                    [2022, 2021],
                    [newer, older_value],
                )

            for document, tag, paragraphs in [
                (
                    older,
                    "2021",
                    [
                        "Cybersecurity requires continuous monitoring of customer networks.",
                        "Suppliers may interrupt deliveries of core equipment.",
                    ],
                ),
                (
                    latest,
                    "2022",
                    [
                        "Suppliers may interrupt deliveries of core equipment.",
                        "Cybersecurity requires quarterly monitoring of customer networks.",
                        "Foreign currency fluctuations may reduce operating margins.",
                    ],
                ),
            ]:
                lines = ["Item 1A. Risk Factors", *paragraphs, "Item 1B. Unresolved Staff Comments"]
                for i, line in enumerate(lines):
                    add(document, f"risk-{tag}-{i}", 5, line)
        try:
            yield client, older_id, latest_id
        finally:
            with Session.begin() as db:
                for identifier in (older_id, latest_id):
                    db.delete(db.get(Document, identifier))
                db.flush()
                db.delete(db.get(Company, company_id))


def api(client, path, **params):
    response = client.post("/api/v1/analysis/" + path, json=params)
    assert response.is_success, response.text
    return response.json()


def test_statement_checks_and_revenue_drivers(workspace):
    client, _, current = workspace
    checks = api(client, "statement-checks", document_id=current)["checks"]
    assert [row["status"] for row in checks] == ["balanced", "balanced"]
    assert all(row["gap"] == "0" for row in checks)
    assert checks[1]["reported"] == "34000000"
    assert (
        api(client, "statement-checks", document_id=current, year=2019)["checks"][0]["status"]
        == "insufficient"
    )
    with Session.begin() as db:
        asset = db.get(Evidence, "analysis-balance-0")
        asset.structure = {**asset.structure, "values": ["105"]}
    check = api(client, "statement-checks", document_id=current)["checks"][0]
    assert (check["status"], check["gap"], check["tolerance"]) == ("difference", "-5000000", "1500000")

    scope = dict(document_id=current, earlier_year=2021, later_year=2022)
    revenue = api(client, "revenue-drivers", **scope)
    assert revenue["change"] == "25000000" and revenue["reconciliation_gap"] == "0"
    amounts = {row["category"]: row["change"] for row in revenue["rows"]}
    assert amounts == {"Hardware": "-4000000", "Services": "29000000"}
    answer = api(client, "revenue-drivers/ask", **scope, question="Which category contributed most?")
    assert "29,000,000.00 USD" in answer["answer"]
    assert {item["document_id"] for item in answer["citations"]} == {current}
    unrelated = api(client, "revenue-drivers/ask", **scope, question="What is tomorrow's stock price?")
    assert not unrelated["citations"]


def test_filing_changes_and_scoped_follow_up(workspace):
    client, older, current = workspace
    scope = dict(earlier_id=older, later_id=current)
    output = api(client, "filing-changes", **scope)
    assert output["counts"]["added"] == 1
    assert any(row["moved"] or row["status"] == "moved" for row in output["changes"])
    answer = api(client, "filing-changes/ask", **scope, question="What changed in cybersecurity?")
    assert "quarterly monitoring" in answer["answer"]
    assert {item["document_id"] for item in answer["citations"]} == {older, current}
    response = client.post(
        "/api/v1/analysis/filing-changes", json={"earlier_id": current, "later_id": older}
    )
    assert response.status_code == 422


def test_paired_retrieval_scores_the_same_unique_pages():
    config = RunRequest(dataset_id="financebench", split="open_source", task="retrieval", top_k=2)
    record = Record(
        dataset_id="financebench",
        split="open_source",
        question_id="fixture",
        question="Where is the revenue?",
        relevant_ids=["filing:1"],
    )

    class Corpus:
        def for_record(self, _record):
            return [
                Passage(id="filing:1", text="revenue " * 500, document="filing", page_index=1),
                Passage(id="filing:2", text="expenses", document="filing", page_index=2),
            ]

    result = evaluate_pair(record, config, Corpus(), "windows")
    assert result.state == "scored"
    assert result.metrics["baseline_recall@2"] == result.metrics["variant_recall@2"] == 1
    assert result.metrics["variant_precision@2"] == 0.5
    assert [item["id"] for item in result.prediction["variant"]] == ["filing:1"]


def test_spaced_percentages_and_malformed_financial_rows():
    line = "Products" + " " * 80 + "35.3 %              31.5 %              32.2 %"
    assert numeric_row(line, 3) == ("Products", ["35.3%", "31.5%", "32.2%"])
    assert numeric_row(line + " unsupported", 3) is None
    assert numeric_row("Revenue    $ 1,250    (342)    —", 3) == ("Revenue", ["1,250", "(342)", "—"])
    assert numeric_row("Revenue    1,300    1,250    500    342", 3) is None
