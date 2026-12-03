from time import perf_counter

from ..retrieval import lexical_ranking
from .evaluation import EvaluationError, rank
from .schemas import Finding
from .scoring import retrieval_metrics
from .sources import SourceError

WINDOW_WORDS = 160
WINDOW_STRIDE = 120


def short_passages(question, pages, top_k):
    chunks = {}
    anchors = {}
    by_id = {page.id: page for page in pages}
    for page in pages:
        words = page.text.split()
        for i in range(0, len(words), WINDOW_STRIDE):
            key = f"{page.id}#{i}"
            chunks[key] = " ".join(words[i : i + WINDOW_WORDS])
            anchors[key] = page.id
    ranked = lexical_ranking(question, chunks, len(chunks))
    selected = {}
    for key in ranked:
        identifier = anchors[key]
        if identifier not in selected:
            selected[identifier] = by_id[identifier].model_copy(update={"text": chunks[key]})
            if len(selected) == top_k:
                break
    return list(selected.values())


def timed_search(callback):
    start = perf_counter()
    results = callback()
    return results, (perf_counter() - start) * 1000


def score_run(passages, relevant, k):
    identifiers = [passage.id for passage in passages]
    return {
        **retrieval_metrics(identifiers, relevant, k),
        f"precision@{k}": len(set(identifiers[:k]) & relevant) / k,
    }


def descriptions(passages):
    return [
        {
            "id": row.id,
            "page": row.page_index + 1 if row.page_index is not None else None,
            "document": row.document,
            "excerpt": row.text[:760],
        }
        for row in passages
    ]


def evaluate_pair(record, config, corpus, variant):
    relevant = set(record.relevant_ids)
    base = dict(
        question_id=record.question_id,
        question=record.question,
        gold_answer=record.gold_answer,
        relevant_ids=sorted(relevant),
    )
    try:
        pages = corpus.for_record(record)
        if not relevant or not relevant <= {page.id for page in pages}:
            return Finding(
                **base,
                state="unscored",
                error_category="unmapped_annotations",
                error="Publisher relevance labels could not be mapped to the extracted filing pages.",
            )
        baseline, baseline_time = timed_search(lambda: rank(record.question, pages, config))
        if variant == "windows":
            contender, contender_time = timed_search(
                lambda: short_passages(record.question, pages, config.top_k)
            )
        else:
            hybrid = config.model_copy(update={"retrieval": "hybrid"})
            contender, contender_time = timed_search(lambda: rank(record.question, pages, hybrid))
    except SourceError as error:
        return Finding(**base, state="failed", error_category="source_download", error=str(error))
    except (EvaluationError, ValueError, ImportError) as error:
        if isinstance(error, EvaluationError):
            message = str(error)
        elif variant == "hybrid":
            message = "Hybrid model loading or ranking failed. Check the configured local models."
        else:
            message = "Could not score both retrieval methods."
        return Finding(**base, state="failed", error_category="source_or_retrieval", error=message)
    metrics = {
        **{f"baseline_{key}": value for key, value in score_run(baseline, relevant, config.top_k).items()},
        **{f"variant_{key}": value for key, value in score_run(contender, relevant, config.top_k).items()},
        "baseline_ms": baseline_time,
        "variant_ms": contender_time,
    }
    return Finding(
        **base,
        state="scored",
        metrics=metrics,
        prediction={"baseline": descriptions(baseline), "variant": descriptions(contender)},
    )
