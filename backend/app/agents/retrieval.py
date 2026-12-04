from statistics import median

from .runner import Finding, Tool, run_agent

METRICS = {"recall": "Recall", "precision": "Precision", "mrr": "MRR", "ndcg": "nDCG"}
BASELINE = "Whole-page BM25"
VARIANTS = {"windows": "Shorter-passage BM25", "hybrid": "Hybrid search with reranking"}


def investigate_retrieval(run, pairs):
    k = run["config"]["top_k"]
    variant = VARIANTS[run["config"]["variant"]]
    coverage = (
        f"{run['completed']} of {run['target']} selected questions scored in both methods "
        f"at cutoff {k}. {run['failed']} failed and {run['unscored']} were unscored."
    )

    def review_metric(metric):
        if metric not in METRICS:
            return Finding("Choose recall, precision, mrr, or ndcg.", selectable=False)
        key = f"{metric}@{k}"
        baseline, candidate = f"baseline_{key}", f"variant_{key}"
        deltas = [
            pair[candidate] - pair[baseline] for pair in pairs if baseline in pair and candidate in pair
        ]
        if not deltas:
            return Finding("This metric has no scored pairs.", selectable=False)
        increased = sum(delta > 1e-10 for delta in deltas)
        decreased = sum(delta < -1e-10 for delta in deltas)
        tied = len(deltas) - increased - decreased
        first, second = run["metrics"][baseline], run["metrics"][candidate]
        if metric in {"recall", "precision"}:
            scores = f"{first:.2%} → {second:.2%}"
        else:
            scores = f"{first:.4f} → {second:.4f}"
        return Finding(
            f"{METRICS[metric]}@{k} ({BASELINE} → {variant}) was {scores}. "
            f"Across {len(deltas)} scored pairs, the variant improved {increased}, "
            f"worsened {decreased}, and tied {tied}."
        )

    def profile_time():
        durations = [
            (item["baseline_ms"], item["variant_ms"])
            for item in pairs
            if "baseline_ms" in item and "variant_ms" in item
        ]
        if not durations:
            return Finding("This run has no paired ranking timings.", selectable=False)
        baseline, candidate = zip(*durations)
        first, second = run["metrics"]["baseline_ms"], run["metrics"]["variant_ms"]
        return Finding(
            f"Mean ranking time ({BASELINE} → {variant}) was {first:.1f} → {second:.1f} ms. "
            f"Median time was {median(baseline):.1f} → {median(candidate):.1f} ms across "
            f"{len(durations)} scored pairs. This timing excludes PDF download and extraction."
        )

    def fallback():
        lines = [coverage]
        for metric in ("recall", "mrr"):
            result = review_metric(metric)
            if result.selectable:
                lines.append(result.text)
        timing = profile_time()
        if timing.selectable:
            lines.append(timing.text)
        return Finding("\n".join(lines))

    return run_agent(
        instructions=(
            "You are the Retrieval Evaluation Agent. Explain the strongest measured differences between the "
            "two methods on this sample. Check at least one ranking metric and the ranking time when pairs scored. "
            "If scores tie, say how many questions tied or changed and check the cost. Report coverage if any "
            "questions did not score. Do not generalize beyond the selected sample."
        ),
        goal="Review the paired retrieval results and the ranking and time trade-offs.",
        context={
            "baseline": BASELINE,
            "variant": variant,
            "coverage": coverage,
            "mean_metrics": run["metrics"],
        },
        initial_label="Ran both methods on the same benchmark questions",
        initial=Finding(coverage),
        tools={
            "review_metric": Tool(
                "Compared the metric question by question",
                "Inspect recall, precision, mrr, or ndcg, including wins, ties, and losses.",
                review_metric,
                ("metric",),
            ),
            "profile_time": Tool(
                "Checked the ranking time trade-off",
                "Read paired mean and median ranking times.",
                profile_time,
            ),
        },
        fallback=fallback,
    )
