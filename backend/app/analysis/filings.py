import re
from bisect import bisect_left
from collections import defaultdict
from difflib import SequenceMatcher

from sqlalchemy import select, text

from ..models import Evidence
from ..retrieval import lexical_ranking, serialize_evidence
from .statements import AnalysisUnavailable

RISK_START = re.compile(r"^item\s+1a\.?\s+risk factors$", re.I)
RISK_END = re.compile(
    r"^item\s+(?:1b|1c|2)\.?\s+(?:unresolved staff comments|cybersecurity|properties)\b", re.I
)
FOOTER = re.compile(r"\|\s+(?:20\d{2}\s+form 10-k|annual report)\s+\|\s+\d+\s*$", re.I)
WORDS = re.compile(r"[\w]+(?:[.,]\d+)*", re.UNICODE)
QUESTION_WORDS = {
    "a",
    "an",
    "and",
    "any",
    "between",
    "change",
    "changed",
    "changes",
    "compare",
    "did",
    "disclose",
    "disclosure",
    "filing",
    "for",
    "from",
    "has",
    "how",
    "in",
    "is",
    "it",
    "new",
    "of",
    "on",
    "report",
    "risk",
    "risks",
    "tell",
    "the",
    "this",
    "to",
    "was",
    "were",
    "what",
}
MAX_PASSAGES = 250


def words(value):
    return WORDS.findall(value.casefold())


def risk_passages(db, document):
    rows = db.scalars(
        select(Evidence)
        .where(Evidence.document_id == document.id, Evidence.kind == "text")
        .order_by(Evidence.page, text("evidence.rowid"))
    )
    section = []
    started = False
    for row in rows:
        if not started:
            started = bool(RISK_START.fullmatch(row.normalized.strip()))
            continue
        if RISK_END.match(row.normalized.strip()):
            if section:
                return section
            break
        if len(section) >= MAX_PASSAGES:
            break
        content = row.normalized.strip()
        if content and not FOOTER.search(content) and not content.isdecimal():
            section.append(row)
    raise AnalysisUnavailable(
        "A bounded Item 1A Risk Factors section could not be identified in this filing."
    )


def pair_passages(before, after):
    old_tokens = [words(row.text) for row in before]
    new_tokens = [words(row.text) for row in after]
    previous = defaultdict(list)
    for i, tokens in enumerate(old_tokens):
        previous[tuple(tokens)].append(i)
    pairs = {}
    remaining = set(range(len(before)))
    for j, tokens in enumerate(new_tokens):
        matches = previous[tuple(tokens)]
        if matches:
            i = matches.pop(0)
            pairs[j] = (i, "unchanged")
            remaining.remove(i)
    old_sets = [set(tokens) for tokens in old_tokens]
    candidates = []
    for j, tokens in enumerate(new_tokens):
        if j in pairs or not tokens:
            continue
        terms = set(tokens)
        shortlist = [
            (len(terms & old_sets[i]) / len(terms | old_sets[i]), i) for i in remaining if old_sets[i]
        ]
        for overlap, i in sorted(shortlist, reverse=True)[:6]:
            if overlap < 0.38:
                break
            ratio = SequenceMatcher(None, old_tokens[i], tokens, autojunk=False).ratio()
            if ratio >= 0.58:
                candidates.append((ratio, i, j))
    for _, i, j in sorted(candidates, reverse=True):
        if i in remaining and j not in pairs:
            pairs[j] = (i, "revised")
            remaining.remove(i)
    return pairs, remaining


def stable_order(pairs):
    """Find a longest sequence of matched paragraphs that retained relative order."""
    tails, previous = [], {}
    for j, (i, _) in sorted(pairs.items()):
        slot = bisect_left(tails, (i, j))
        previous[j] = tails[slot - 1][1] if slot else None
        if slot < len(tails):
            tails[slot] = (i, j)
        else:
            tails.append((i, j))
    ordered = set()
    j = tails[-1][1] if tails else None
    while j is not None:
        ordered.add(j)
        j = previous[j]
    return ordered


def compare_risks(db, earlier, later):
    if not earlier.company_id or earlier.company_id != later.company_id:
        raise AnalysisUnavailable("Select two reports from the same indexed company.")
    if not earlier.year or not later.year or earlier.year >= later.year:
        raise AnalysisUnavailable("Select an earlier and a later fiscal year in that order.")
    if earlier.period != later.period or earlier.report_type != later.report_type:
        raise AnalysisUnavailable("The selected filings need the same report type and fiscal period.")
    before, after = risk_passages(db, earlier), risk_passages(db, later)
    pairs, remaining = pair_passages(before, after)
    ordered = stable_order(pairs)

    def view(status, old=None, new=None, moved=False):
        return {
            "status": status,
            "before": serialize_evidence(old, earlier) if old else None,
            "after": serialize_evidence(new, later) if new else None,
            "moved": moved,
        }

    changes = []
    unchanged = 0
    for j, row in enumerate(after):
        if j not in pairs:
            changes.append(view("added", new=row))
            continue
        i, status = pairs[j]
        moved = j not in ordered
        # Normalized tokens may ignore punctuation, but actual wording is always shown with its source.
        if status == "unchanged" and not moved:
            unchanged += 1
            continue
        changes.append(view("moved" if status == "unchanged" else status, before[i], row, moved))
    changes.extend(view("removed", old=before[i]) for i in sorted(remaining))
    counts = {
        key: sum(item["status"] == key for item in changes)
        for key in ("added", "removed", "revised", "moved")
    }
    return {
        "earlier_year": earlier.year,
        "later_year": later.year,
        "counts": {**counts, "unchanged": unchanged},
        "changes": changes,
    }


def matching_changes(result, question, limit=3, status=None):
    differences = result["changes"]
    if status:
        differences = [
            item
            for item in differences
            if item["status"] == status or (status == "moved" and item["moved"])
        ]
    keywords = [word for word in words(question) if word not in QUESTION_WORDS and not word.isdecimal()]
    if not keywords:
        return differences[:limit]
    grouped = {
        str(i): " ".join(
            " ".join(words(source["text"])) for source in (item["before"], item["after"]) if source
        )
        for i, item in enumerate(differences)
    }
    ranked = lexical_ranking(" ".join(keywords), grouped, limit)
    return [differences[int(key)] for key in ranked]


def change_answer(result, question):
    return describe_changes(result, matching_changes(result, question))


def describe_changes(result, selected):
    if not selected:
        return {
            "answer": "No flagged risk-factor passage matched that question in the selected filings.",
            "citations": [],
        }
    answer = []
    citations = []
    for item in selected:
        title = item["status"].capitalize()
        if item["status"] == "revised" and item["moved"]:
            title += " and moved"
        snippets = []
        for key, year in (("before", result["earlier_year"]), ("after", result["later_year"])):
            source = item[key]
            if source:
                citations.append(source)
                excerpt = source["text"]
                snippets.append(
                    f"FY{year} p. {source['page']}: {excerpt[:280]}" + ("…" if len(excerpt) > 280 else "")
                )
        answer.append(f"{title}\n" + "\n".join(snippets))
    return {"answer": "\n\n".join(answer), "citations": citations}
