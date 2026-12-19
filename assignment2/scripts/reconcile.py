"""Check MongoDB results independently against the cleaned JSONL source."""
import argparse
import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
START = datetime.fromisoformat("2010-01-01T00:00:00+00:00")
END = datetime.fromisoformat("2011-01-01T00:00:00+00:00")


def rows(path):
    with path.open(encoding="utf-8") as source:
        for line in source:
            yield json.loads(line)


def result(name):
    return json.loads((ROOT / "results" / f"{name}.json").read_text(encoding="utf-8"))


def rate(numerator, denominator):
    return round(Decimal(numerator * 100) / Decimal(denominator), 2)


def matches(table, computed, total_key, count_key, pct_key):
    return len(table) == len(computed) and all(
        (row[total_key], row[count_key]) == tuple(computed[row["_id"]]) and
        Decimal(str(row[pct_key])) == rate(row[count_key], row[total_key])
        for row in table
    )


def reconcile(stage):
    prep = result("preparation")["counts"]
    audit = result("validation")
    db = result("analytics")
    customers = {row["_id"] for row in rows(stage / "customers.jsonl")}
    catalog = {row["_id"]: row["description"] for row in rows(stage / "products.jsonl")}
    known_links = past_sales = report_invoices = report_lines = all_lines = 0
    invoice_ids = set()
    missing_products = set()
    sale_history = defaultdict(list)
    cancellations = {scope: defaultdict(lambda: [0, 0]) for scope in ("overall", "month", "market")}
    counts_by_kind = defaultdict(lambda: [0, 0, 0])
    products = defaultdict(lambda: [0, 0, 0])
    unique_product_lines = Counter()
    trade_mismatches = 0

    for invoice in rows(stage / "invoices.jsonl"):
        invoice_id = invoice["_id"]
        invoice_ids.add(invoice_id)
        when = datetime.fromisoformat(invoice["invoiceDate"]["$date"])
        customer, country, lines = invoice["customerId"], invoice["country"], invoice["lines"]
        kind = invoice["kind"]
        assert (kind == "cancellation") == invoice_id.startswith("C")
        known_links += customer is not None and customer not in customers
        all_lines += len(lines)
        missing_products.update(line["stockCode"] for line in lines
                                if line["merchandise"] and line["stockCode"] not in catalog)
        direction = -1 if kind == "cancellation" else 1
        trade_lines = [
            line for line in lines if line["merchandise"] and line["quantity"] * direction > 0
            and line["unitPriceTenThousandthsGbp"] > 0
        ]
        trade = kind in {"sale", "cancellation"} and bool(trade_lines)
        trade_mismatches += trade != invoice["eligible"]
        if trade and kind == "sale" and customer is not None:
            sale_history[customer].append((when, invoice_id, country))
            past_sales += when < START
        if not START <= when < END:
            continue
        report_invoices += 1
        report_lines += len(lines)
        if not trade:
            continue
        totals = counts_by_kind[kind]
        totals[0] += 1
        totals[1] += customer is not None
        totals[2] += len(lines)
        for scope, key in (("overall", None), ("month", when.strftime("%Y-%m")), ("market", country)):
            cancellations[scope][key][0] += 1
            cancellations[scope][key][1] += kind == "cancellation"
        if kind == "cancellation":
            seen = set()
            for line in trade_lines:
                stock = line["stockCode"]
                units = -line["quantity"]
                scaled = line["unitPriceTenThousandthsGbp"]
                products[stock][0] += 1
                products[stock][1] += units
                products[stock][2] += units * scaled
                signature = (stock, line["description"], units, scaled)
                if signature not in seen:
                    seen.add(signature)
                    unique_product_lines[stock] += 1

    repeat = {scope: defaultdict(lambda: [0, 0]) for scope in ("overall", "month", "market")}
    for invoices in sale_history.values():
        invoices.sort()
        first, _, market = invoices[0]
        deadline = first + timedelta(days=90)
        if first < START or deadline >= END:
            continue
        repeated = any(first < when <= deadline for when, _, _ in invoices)
        for scope, key in (("overall", None), ("month", first.strftime("%Y-%m")), ("market", market)):
            repeat[scope][key][0] += 1
            repeat[scope][key][1] += repeated

    checks = {
        "source_window_reconciles": prep["all_workbook_rows"] == prep["outside_load_window"] + prep["rows_in_scope"]
            + prep.get("invalid_source_dates", 0),
        "cleaning_counts_reconcile": prep["rows_in_scope"] == all_lines + sum(prep.get(key, 0) for key in
            ("invalid_invoice_rows_excluded", "invalid_quantity_or_price_rows_excluded", "conflicting_invoice_rows_excluded")),
        "all_staged_lines": all_lines == audit["lineRollup"] == prep["clean_invoice_lines"],
        "cleaned_report_window": (report_invoices, report_lines) == (audit["reportRollup"]["invoices"], audit["reportRollup"]["lines"]),
        "all_collections_and_unique_keys": [len(invoice_ids), len(customers), len(catalog)] ==
            [audit["collectionCounts"][key] for key in ("invoices", "customers", "products")],
        "no_orphans": known_links == audit["missingCustomerLinks"] == audit["missingProductLinks"] == len(missing_products) == 0,
        "independently_derived_invoice_eligibility": trade_mismatches == 0,
        "eligible_invoice_totals_and_id_coverage": dict(counts_by_kind) == {
            row["_id"]: [row["invoices"], row["identifiedInvoices"], row["lines"]] for row in db["eligibleSummary"]
        },
        "cancellation_product_join_units_and_value": len(db["cancellationProducts"]) == len(products) and all(
            [row["flaggedLines"], row["units"], row["flaggedValueScaledGbp"]] == products[row["_id"]]
            and row["product"] == catalog[row["_id"]] for row in db["cancellationProducts"]
        ),
    }
    for label, suffix in (("overall", "Overall"), ("month", "ByMonth"), ("market", "ByMarket")):
        checks[f"repeat_{label}"] = matches(db["repeat" + suffix], repeat[label],
                                           "eligibleCustomers", "repeatedCustomers", "repeatPct")
        checks[f"cancellation_{label}"] = matches(db["cancellation" + suffix], cancellations[label],
                                                 "eligibleInvoices", "cancellations", "cancellationSharePct")
    for floor, ranking in db["marketVolumeSensitivity"].items():
        expected = [(market, total, flagged) for market, (total, flagged) in cancellations["market"].items()
                    if market and total >= int(floor)]
        expected.sort(key=lambda row: (-rate(row[2], row[1]), -row[1], row[0]))
        checks[f"market_floor_{floor}"] = expected == [
            (row["_id"], row["eligibleInvoices"], row["cancellations"]) for row in ranking
        ]
    evidence = {
        "source": "Cleaned JSONL independently processed with Python control flow",
        "passed": sum(checks.values()), "total": len(checks), "checks": checks,
        "baseline_december_2009_sale_invoices_with_id": past_sales,
        "product_duplicate_sensitivity": {
            "top_five_original": [row["_id"] for row in db["cancellationProducts"][:5]],
            "top_five_with_repeated_lines_suppressed": [
                {"stockCode": code, "flaggedLines": count}
                for code, count in sorted(unique_product_lines.items(), key=lambda row: (-row[1], row[0]))[:5]
            ],
            "lines_suppressed": sum(values[0] for values in products.values()) - sum(unique_product_lines.values()),
        },
    }
    (ROOT / "results" / "reconciliation.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(evidence, indent=2))
    if not all(checks.values()):
        raise SystemExit("Reconciliation failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--staging", type=Path, default=ROOT / "data" / "staged")
    reconcile(parser.parse_args().staging)
