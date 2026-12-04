from decimal import Decimal

from .runner import Finding, Tool, as_finding, run_agent


def money(value, currency):
    return f"{Decimal(value):,.2f} {currency}"


def investigate_revenue(bridge, question, local_answer):
    by_name = {row["category"].casefold(): row for row in bridge["rows"]}
    currency = bridge["currency"]

    def lookup(category):
        return by_name.get(category.casefold())

    def amount(value):
        return money(value, currency)

    def totals():
        earlier, later = bridge["totals"]
        gap = amount(bridge["reconciliation_gap"])
        return Finding(
            f"Reported revenue went from {amount(earlier['value'])} in FY{earlier['year']} "
            f"to {amount(later['value'])} in FY{later['year']}, a change of {amount(bridge['change'])}. "
            f"The difference between reported and attributed change was {gap}.",
            [earlier["citation"], later["citation"], bridge["disclosure"]],
        )

    def describe(row):
        line = (
            f"{row['category']} changed by {amount(row['change'])} "
            f"({amount(row['earlier']['value'])} to {amount(row['later']['value'])})."
        )
        if row["share"] is not None:
            line += f" Its share of the net change was {row['share']}%."
        return line

    def rows_finding(rows):
        return Finding(
            "\n".join(describe(row) for row in rows),
            [row[period]["citation"] for row in rows for period in ("earlier", "later")],
        )

    def category_change(category):
        row = lookup(category)
        if row is None:
            return Finding("Use an exact category name from the verified breakdown.", selectable=False)
        return rows_finding([row])

    def ranked_changes(direction):
        if direction not in {"gains", "declines"}:
            return Finding("Choose gains or declines.", selectable=False)
        direction_sign = 1 if direction == "gains" else -1
        rows = sorted(bridge["rows"], key=lambda row: Decimal(row["change"]) * direction_sign, reverse=True)
        matching = [row for row in rows if Decimal(row["change"]) * direction_sign > 0]
        if not matching:
            return Finding(f"No category had {direction} over the selected years.", [bridge["disclosure"]])
        return rows_finding(matching[:3])

    def offset(declining_category, growing_category):
        decline, growth = lookup(declining_category), lookup(growing_category)
        if not decline or not growth:
            return Finding("Both category names must come from the verified breakdown.", selectable=False)
        drop, gain = -Decimal(decline["change"]), Decimal(growth["change"])
        if drop <= 0 or gain <= 0:
            return Finding("Choose one declining category and one growing category.", selectable=False)
        percent = drop / gain * 100
        return Finding(
            f"{decline['category']} fell by {amount(drop)} and {growth['category']} grew by {amount(gain)}. "
            f"The decline was {percent:,.2f}% of the increase (decline divided by increase × 100).",
            [row[period]["citation"] for row in (decline, growth) for period in ("earlier", "later")],
        )

    return run_agent(
        instructions=(
            "You are the Revenue Drivers Agent. Answer only about the reconciled revenue of these fiscal years. "
            "Use category_change for a named product, ranked_changes for strongest gains or declines, "
            "offset for an offset question, and reported_totals for overall change. "
            "If the question refers to an unrelated topic or needs causes outside the breakdown, finish without findings."
        ),
        goal=question,
        context={
            "years": [bridge["earlier_year"], bridge["later_year"]],
            "categories": [row["category"] for row in bridge["rows"]],
            "currency": currency,
        },
        initial_label="Reconciled category revenue to reported totals",
        tools={
            "reported_totals": Tool(
                "Read reported revenue totals", "Get the two totals and reconciled change.", totals
            ),
            "category_change": Tool(
                "Calculated a category contribution",
                "Get revenue, change, and contribution for an exact category.",
                category_change,
                ("category",),
            ),
            "ranked_changes": Tool(
                "Ranked revenue contributions",
                "Rank up to three category gains or declines. Use gains or declines.",
                ranked_changes,
                ("direction",),
            ),
            "offset": Tool(
                "Calculated the offset between two categories",
                "Calculate decline as a percentage of the increase.",
                offset,
                ("declining_category", "growing_category"),
            ),
        },
        fallback=lambda: as_finding(local_answer()),
    )
