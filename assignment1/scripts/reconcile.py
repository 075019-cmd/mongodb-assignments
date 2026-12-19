"""Recalculate rental aggregates from the original JSONL in Python."""
import json
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def records(name):
    with (ROOT / "data" / "raw_dataset" / f"{name}.jsonl").open(encoding="utf-8") as source:
        return [json.loads(line) for line in source]


def reconcile():
    raw = {name: records(name) for name in ("bookings", "branches", "customers", "assets")}
    audit = json.loads((ROOT / "results" / "audit.json").read_text(encoding="utf-8"))
    queries = json.loads((ROOT / "results" / "queries.json").read_text(encoding="utf-8"))
    bookings = raw["bookings"]
    assets = {document["_id"]: document for document in raw["assets"]}
    customers = {document["_id"] for document in raw["customers"]}
    branches = {document["_id"]: document["city"] for document in raw["branches"]}
    by_branch, by_status, charges, rental_days = Counter(), Counter(), Counter(), Counter()
    returned_by_branch, cancelled_by_branch = Counter(), Counter()
    scheduled = defaultdict(list)
    invalid_refs = mismatched_amounts = incorrect_dates = 0
    normalized = missing = extended = long_bookings = digital = high_value = 0
    for booking in bookings:
        start, end = map(date.fromisoformat, (booking["startDate"], booking["endDate"]))
        status, branch = booking["status"], booking["branchId"]
        by_status[status] += 1
        by_branch[branch] += 1
        charges[status] += booking["quotedInr"]
        returned_by_branch[branch] += status == "returned"
        cancelled_by_branch[branch] += status == "cancelled"
        original = booking.get("channel")
        channel = original.strip().lower() if original is not None else None
        missing += original is None
        normalized += channel != original
        digital += channel in {"web", "phone"} and status != "cancelled"
        invalid_refs += booking["customerId"] not in customers or branch not in branches
        incorrect_dates += start >= end
        mismatched_amounts += booking["quotedInr"] != sum(line["lineChargeInr"] for line in booking["lines"])
        extended += any(line["days"] >= 5 and line["dailyRateInr"] >= 650 for line in booking["lines"])
        long_bookings += any(line["days"] >= 5 for line in booking["lines"])
        high_value += booking["quotedInr"] > 5000
        for line in booking["lines"]:
            asset = assets.get(line["assetId"])
            invalid_refs += asset is None or asset["branchId"] != branch
            incorrect_dates += line["days"] != (end - start).days
            mismatched_amounts += line["lineChargeInr"] != line["dailyRateInr"] * line["days"]
            if status != "cancelled":
                scheduled[line["assetId"]].append((start, end))
            if status == "returned":
                rental_days[asset["category"]] += line["days"]
    overlaps = sum(
        next_start < previous_end
        for intervals in scheduled.values()
        for (_, previous_end), (next_start, _) in zip(sorted(intervals), sorted(intervals)[1:])
    )
    counts = {name: len(rows) for name, rows in raw.items()}
    high_quotes = sorted(
        (booking for booking in bookings if booking["status"] == "returned" and booking["quotedInr"] >= 5000),
        key=lambda row: (-row["quotedInr"], row["bookingId"]),
    )[:5]
    checks = {
        "collection_counts": counts == audit["rawCounts"] == audit["cleanCounts"],
        "booking_ids_unique": len({booking["bookingId"] for booking in bookings}) == len(bookings),
        "reference_integrity": invalid_refs == 0,
        "valid_dates_and_rental_lengths": incorrect_dates == 0,
        "valid_charges": mismatched_amounts == 0,
        "no_overlaps": overlaps == audit["after"]["overlappingAssetBookings"] == 0,
        "channel_changes": normalized == audit["before"]["channelFormatting"] and audit["after"]["channelFormatting"] == 0,
        "missing_channel_retention": missing == audit["before"]["channelMissing"] == audit["after"]["channelNull"],
        "date_conversion": audit["before"]["nonBsonPickupDate"] == len(bookings) and audit["after"]["nonBsonPickupDate"] == 0,
        "high_value_audit": high_value == audit["before"]["bookingQuoteAbove5000"] == audit["after"]["bookingQuoteAbove5000"],
        "status_counts": by_status == {row["_id"]: row["bookings"] for row in queries["statusCounts"]},
        "quoted_totals_by_status": charges == {row["_id"]: row["quotedInr"] for row in queries["statusCounts"]},
        "branch_counts_and_rates": len(queries["branchStatus"]) == len(branches) and all(
            row["bookings"] == by_branch[row["branchId"]] and row["city"] == branches[row["branchId"]]
            and row["returned"] == returned_by_branch[row["branchId"]]
            and row["cancelled"] == cancelled_by_branch[row["branchId"]]
            and row["cancellationPct"] == round(100 * row["cancelled"] / row["bookings"], 2)
            for row in queries["branchStatus"]
        ),
        "asset_days_by_category": rental_days == {row["_id"]: row["bookedAssetDays"] for row in queries["assetDays"]},
        "embedded_filters": (extended, long_bookings) == (queries["extendedLineCount"], queries["dotNotationDaysAtLeastFive"]),
        "sort_and_limit": [row["bookingId"] for row in high_quotes] == [row["bookingId"] for row in queries["highQuoteReturned"]],
        "logical_channel_filter": digital == queries["webOrPhone"],
    }
    evidence = {"source": "Raw JSONL exports", "passed": sum(checks.values()), "total": len(checks), "checks": checks}
    (ROOT / "results" / "reconciliation.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(evidence, indent=2))
    if not all(checks.values()):
        raise SystemExit("Reconciliation failed")


if __name__ == "__main__":
    reconcile()
