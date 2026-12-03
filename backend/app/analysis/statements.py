import re
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select

from ..extraction import SCALE
from ..financial import METRIC_PATTERNS, SCALES, parse_number
from ..models import Evidence
from ..retrieval import serialize_evidence

BALANCE = re.compile(r"balance sheets?|financial position", re.I)
CASH_FLOW = re.compile(r"cash flows?", re.I)
PRODUCT_DISCLOSURE = re.compile(
    r"(?:net sales|revenue) (?:disaggregated|broken down|by|from)"
    r"[^.]{0,90}(?:products?|services|categor(?:y|ies))|"
    r"(?:products? and services|product categor(?:y|ies)) (?:revenue|net sales)",
    re.I,
)
EQUITY = r"total (?:(?:shareholders?|stockholders?|owners?)['’]?\s+)?equity"
CASH_NAME = r"cash(?:(?:,| and)? cash equivalents)?(?: and restricted cash)?"
CASH_LABELS = {
    "opening": rf"{CASH_NAME},? (?:beginning balances?|(?:at the )?beginning of (?:the )?(?:fiscal )?(?:year|period))",
    "operating": (
        r"(?:net )?cash (?:generated|provided|used)(?: \([^)]*\))? (?:by|in|from) operating activities"
        r"|net cash from operations"
    ),
    "investing": r"(?:net )?cash (?:generated|provided|used)(?: \([^)]*\))? (?:by|in|from|for) investing(?: activities)?",
    "financing": r"(?:net )?cash (?:generated|provided|used)(?: \([^)]*\))? (?:by|in|from|for) financing(?: activities)?",
    "fx": rf"effects? of (?:foreign )?exchange rate(?:s| changes)? on {CASH_NAME}",
    "closing": rf"{CASH_NAME},? (?:ending balances?|(?:at the )?end of (?:the )?(?:fiscal )?(?:year|period))",
}


class AnalysisUnavailable(ValueError):
    pass


@dataclass(frozen=True)
class Figure:
    value: Decimal
    scale: Decimal
    currency: str
    basis: str
    year: int
    row: Evidence

    def payload(self, document):
        return {
            "label": self.row.structure["label"],
            "value": str(self.value),
            "currency": self.currency,
            "year": self.year,
            "citation": serialize_evidence(self.row, document),
        }


def figures(row, year, fallback_scale=None):
    data = row.structure
    scale = SCALES.get(data.get("scale") or fallback_scale)
    if not scale or not data.get("currency") or data.get("percent") or data.get("quarterly"):
        return None
    for period, raw in zip(data.get("years", []), data.get("values", [])):
        if period == year and (value := parse_number(raw)) is not None:
            return Figure(
                value * Decimal(scale),
                Decimal(scale).scaleb(value.as_tuple().exponent),
                data["currency"],
                data["basis"],
                year,
                row,
            )
    return None


def select_figure(rows, pattern, year, field):
    candidates = []
    for row in rows:
        if re.fullmatch(pattern, row.structure.get("label", "").strip(" :"), re.I):
            value = figures(row, year)
            if value:
                candidates.append(value)
    if not candidates:
        raise AnalysisUnavailable(
            f"Could not establish {field} for FY{year} in a dated, currency-scaled table."
        )
    signatures = {(item.value, item.currency, item.basis) for item in candidates}
    if len(signatures) != 1:
        raise AnalysisUnavailable(
            f"The selected filing contains conflicting values for {field} in FY{year}."
        )
    return min(candidates, key=lambda item: item.scale)


def compatible(items, require_basis=True):
    if len({item.currency for item in items}) != 1:
        raise AnalysisUnavailable("The selected rows have different reporting currencies.")
    if require_basis and (len({item.basis for item in items}) != 1 or items[0].basis == "unknown"):
        raise AnalysisUnavailable(
            "The selected rows need a consistent consolidated or standalone reporting basis."
        )


def tolerance(items):
    return sum((item.scale for item in items), Decimal(0)) / 2


def table_rows(db, document):
    return list(
        db.scalars(
            select(Evidence)
            .where(
                Evidence.document_id == document.id,
                Evidence.kind == "table",
            )
            .order_by(Evidence.page, Evidence.id)
        )
    )


def fiscal_year(document, supplied):
    year = supplied or document.year
    if year is None:
        raise AnalysisUnavailable("The report year is unknown. Enter an explicit fiscal year.")
    return year


def check(document, title, formula, year, build):
    try:
        computed, reported, inputs = build()
        compatible(inputs)
        gap = computed - reported
        allowed = tolerance(inputs)
        return {
            "title": title,
            "formula": formula,
            "year": year,
            "status": "balanced" if abs(gap) <= allowed else "difference",
            "computed": str(computed),
            "reported": str(reported),
            "gap": str(gap),
            "tolerance": str(allowed),
            "currency": inputs[0].currency,
            "inputs": [item.payload(document) for item in inputs],
        }
    except AnalysisUnavailable as error:
        return {
            "title": title,
            "formula": formula,
            "year": year,
            "status": "insufficient",
            "reason": str(error),
        }


def statement_checks(db, document, supplied_year):
    year = fiscal_year(document, supplied_year)
    rows = table_rows(db, document)
    statements = [row for row in rows if row.structure.get("primary_statement")]
    balances = [row for row in statements if BALANCE.search(row.section)]
    cash = [row for row in statements if CASH_FLOW.search(row.section)]

    def check_balance():
        assets = select_figure(balances, METRIC_PATTERNS["assets"], year, "total assets")
        liabilities = select_figure(balances, METRIC_PATTERNS["liabilities"], year, "total liabilities")
        equity = select_figure(balances, EQUITY, year, "total equity")
        return liabilities.value + equity.value, assets.value, [assets, liabilities, equity]

    def check_cash():
        movements = [
            select_figure(cash, CASH_LABELS[key], year, f"{key} cash figure")
            for key in ("opening", "operating", "investing", "financing")
        ]
        optional = [row for row in cash if re.fullmatch(CASH_LABELS["fx"], row.structure["label"], re.I)]
        if optional:
            movements.append(select_figure(optional, CASH_LABELS["fx"], year, "exchange-rate effect"))
        closing = select_figure(cash, CASH_LABELS["closing"], year, "reported closing cash")
        cash_scope = {
            "restricted cash" in item.row.structure["label"].casefold() for item in (movements[0], closing)
        }
        if len(cash_scope) > 1:
            raise AnalysisUnavailable("Opening and closing cash use different restricted-cash definitions.")
        return sum((item.value for item in movements), Decimal(0)), closing.value, [*movements, closing]

    return {
        "year": year,
        "document_id": document.id,
        "checks": [
            check(document, "Balance sheet", "Liabilities + equity = assets", year, check_balance),
            check(
                document,
                "Cash roll-forward",
                "Opening cash + operating + investing + financing + disclosed FX = closing cash",
                year,
                check_cash,
            ),
        ],
    }


def cleaned_label(row):
    return re.sub(r"(?:\s*\(\d+\))+\s*$", "", row.structure.get("label", "").strip())


def product_groups(db, document, rows):
    texts = db.scalars(
        select(Evidence)
        .where(
            Evidence.document_id == document.id,
            Evidence.kind == "text",
        )
        .order_by(Evidence.page, Evidence.id)
    )
    candidates = {}
    for row in texts:
        if PRODUCT_DISCLOSURE.search(row.text):
            scale = SCALE.search(row.text)
            if row.page not in candidates or scale:
                candidates[row.page] = (row, scale[1].lower().rstrip("s") if scale else None)
    grouped = {}
    for row in rows:
        if row.page in candidates and row.table_id:
            grouped.setdefault(row.table_id, []).append(row)
    return [(group, *candidates[group[0].page]) for group in grouped.values()]


def bridge_for_group(group, earlier, later, expected, scale):
    totals = [row for row in group if re.fullmatch(METRIC_PATTERNS["revenue"], cleaned_label(row), re.I)]
    if len(totals) != 1:
        return None
    components = [row for row in group if row not in totals]
    names = [cleaned_label(row) for row in components]
    if (
        len(names) < 2
        or len({name.casefold() for name in names}) != len(names)
        or any(not name for name in names)
    ):
        return None
    pairs = [(figures(row, earlier, scale), figures(row, later, scale)) for row in [*components, totals[0]]]
    if any(item is None for pair in pairs for item in pair):
        return None
    component_pairs, disclosure_totals = pairs[:-1], pairs[-1]
    for i, reported in enumerate(expected):
        members = [pair[i] for pair in component_pairs]
        total = disclosure_totals[i]
        compatible([reported, total, *members], require_basis=False)
        if any(item.basis not in {"unknown", reported.basis} for item in [total, *members]):
            return None
        if abs(total.value - reported.value) > tolerance([total, reported]):
            return None
        if abs(sum((item.value for item in members), Decimal(0)) - total.value) > tolerance(
            [total, *members]
        ):
            return None
    return list(zip(names, component_pairs))


def revenue_bridge(db, document, earlier, later):
    if earlier >= later:
        raise AnalysisUnavailable("The earlier fiscal year must precede the later fiscal year.")
    rows = table_rows(db, document)
    primary = [row for row in rows if row.structure.get("primary_statement")]
    totals = [
        select_figure(primary, METRIC_PATTERNS["revenue"], year, "consolidated revenue")
        for year in (earlier, later)
    ]
    compatible(totals)
    bridges = []
    for group, note, scale in product_groups(db, document, rows):
        try:
            bridge = bridge_for_group(group, earlier, later, totals, scale)
        except AnalysisUnavailable:
            continue
        if bridge:
            bridges.append((bridge, note))
    if not bridges:
        raise AnalysisUnavailable(
            "No complete product or services revenue table could be reconciled with both primary-statement totals."
        )
    signatures = {
        tuple(sorted((name.casefold(), old.value, new.value) for name, (old, new) in bridge))
        for bridge, _ in bridges
    }
    if len(signatures) > 1:
        raise AnalysisUnavailable("The filing contains multiple differently grouped revenue breakdowns.")
    change = totals[1].value - totals[0].value
    rows = []
    bridge, note = bridges[0]
    for name, (old, new) in sorted(bridge, key=lambda item: item[1][0].row.boxes[:1] or [[0]]):
        delta = new.value - old.value
        rows.append(
            {
                "category": name,
                "earlier": old.payload(document),
                "later": new.payload(document),
                "change": str(delta),
                "share": str(round(delta / change * 100, 2)) if change else None,
            }
        )
    bridge_total = sum((Decimal(row["change"]) for row in rows), Decimal(0))
    result = {
        "earlier_year": earlier,
        "later_year": later,
        "document_id": document.id,
        "currency": totals[0].currency,
        "totals": [item.payload(document) for item in totals],
        "change": str(change),
        "rows": rows,
        "reconciliation_gap": str(change - bridge_total),
        "disclosure": serialize_evidence(note, document),
    }
    return result
