from ..analysis.filings import (
    QUESTION_WORDS,
    change_answer,
    describe_changes,
    matching_changes,
    risk_passages,
    words,
)
from ..analysis.statements import AnalysisUnavailable
from ..database import Session
from ..retrieval import lexical_ranking, scoped_documents, serialize_evidence
from .runner import Finding, Tool, as_finding, run_agent

CHANGE_TYPES = {"any", "added", "removed", "revised", "moved"}


def investigate_filing(result, document_ids, question):
    reviewed = {}

    def search_changes(topic, change_type):
        if change_type not in CHANGE_TYPES:
            return Finding("Choose any, added, removed, revised, or moved.", selectable=False)
        changes = matching_changes(
            result, topic, limit=3, status=None if change_type == "any" else change_type
        )
        if not changes:
            return Finding("No flagged changes matched that topic and filter.", selectable=False)
        previews = []
        for change in changes:
            source = change["after"] or change["before"]
            identifier = source["id"]
            reviewed[identifier] = change
            previews.append(f"{identifier} ({change['status']}) · {source['text'][:240]}")
        return Finding("\n".join(previews), selectable=False)

    def inspect_change(change_id):
        if change_id not in reviewed:
            return Finding("Search for a change before inspecting its original excerpts.", selectable=False)
        return as_finding(describe_changes(result, [reviewed[change_id]]))

    def search_disclosures(topic):
        query = " ".join(
            word for word in words(topic) if word not in QUESTION_WORDS and not word.isdecimal()
        )
        sources, excerpts = [], []
        with Session() as db:
            documents = scoped_documents(db, document_ids)
            try:
                for identifier in document_ids:
                    document = documents[identifier]
                    rows = {row.id: row for row in risk_passages(db, document)}
                    hits = lexical_ranking(
                        query, {key: " ".join(words(row.text)) for key, row in rows.items()}, 1
                    )
                    if hits:
                        source = serialize_evidence(rows[hits[0]], document)
                        sources.append(source)
                        excerpts.append(f"FY{document.year}, p. {source['page']} · {source['text'][:420]}")
            except AnalysisUnavailable:
                return Finding(
                    "The selected risk sections are unavailable for a topic search.", selectable=False
                )
        if not sources:
            return Finding("No selected risk-factor section matched that topic.", selectable=False)
        return Finding(
            "Related disclosures found by topic. These excerpts alone do not establish whether the wording changed.\n"
            + "\n".join(excerpts),
            sources,
        )

    return run_agent(
        instructions=(
            "You are the Filing Change Agent. Limit the investigation to Item 1A in the two selected filings. "
            "Search flagged changes for the question topic, then inspect relevant change IDs for both versions. "
            "If no change matches, you can try more focused synonyms or search the original disclosures for the topic. "
            "Use an added/removed/revised/moved filter only if it matches the question. "
            "A topical match alone cannot establish a change. Finish without findings for unrelated questions."
        ),
        goal=question,
        context={
            "years": [result["earlier_year"], result["later_year"]],
            "flagged_change_counts": result["counts"],
        },
        initial_label="Compared the two Item 1A risk sections",
        tools={
            "search_changes": Tool(
                "Searched flagged changes by topic",
                "Find change IDs by topic and type (any, added, removed, revised, moved).",
                search_changes,
                ("topic", "change_type"),
            ),
            "inspect_change": Tool(
                "Checked the original filing excerpts",
                "Read the before and after excerpts for a change ID from search_changes.",
                inspect_change,
                ("change_id",),
            ),
            "search_disclosures": Tool(
                "Searched both original risk disclosures",
                "Find related source text when a topic has no clear change match.",
                search_disclosures,
                ("topic",),
            ),
        },
        fallback=lambda: as_finding(change_answer(result, question)),
    )
