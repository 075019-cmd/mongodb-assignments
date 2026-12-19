"""Create the original synthetic equipment-rental exports."""
import argparse
import json
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from random import Random

ROOT = Path(__file__).resolve().parents[1]
SEED = 75019
DAY = timedelta(days=1)


def write_jsonl(path, documents):
    with path.open("w", encoding="utf-8", newline="\n") as target:
        for document in documents:
            print(json.dumps(document, ensure_ascii=False, separators=(",", ":")), file=target)


def generate(seed):
    rng = Random(seed)
    branches = [
        {"_id": "BR01", "city": "Delhi"},
        {"_id": "BR02", "city": "Gurugram"},
        {"_id": "BR03", "city": "Noida"},
        {"_id": "BR04", "city": "Faridabad"},
    ]
    customers = [
        {"_id": f"CU{i:04}", "segment": rng.choices(["retail", "trade"], [4, 1])[0]}
        for i in range(1, 601)
    ]
    catalog = {"pressure washer": 650, "rotary hammer": 450, "floor sander": 1100,
               "concrete mixer": 1250, "tile cutter": 550, "wet vacuum": 500}
    assets = [
        {"_id": f"AS{i:03}", "branchId": branch["_id"], "category": kind, "dailyRateInr": rate}
        for i, (branch, kind, rate) in enumerate(
            ((branch, kind, rate) for branch in branches for kind, rate in catalog.items()
             for _ in range(7)), 1
        )
    ]
    available_after = defaultdict(lambda: date(2025, 1, 1))
    bookings = []
    for i in range(1, 2001):
        # Process bookings by pickup date so availability can be tracked per asset.
        start = date(2025, 1, 1) + i * 180 // 2000 * DAY
        cutoff = date(2025, 6, 30)
        booking_day = start - rng.randint(1, 9) * DAY
        branch = rng.choices(branches, [38, 27, 23, 12])[0]["_id"]
        status = rng.choices(["returned", "cancelled"], [89, 11])[0]
        days = rng.choices([1, 2, 3, 4, 5, 7], [36, 24, 18, 10, 8, 4])[0]
        end = start + days * DAY
        if status == "returned" and end > cutoff:
            status = "active"
        choices = [a for a in assets if a["branchId"] == branch and
                   (status == "cancelled" or available_after[a["_id"]] <= start)]
        selected = rng.sample(choices, min(len(choices), rng.choices([1, 2, 3], [72, 23, 5])[0]))
        if not selected:
            raise RuntimeError(f"No rentable assets for booking {i} at {branch}")
        person = rng.choices(customers, [3 if c["segment"] == "trade" else 1 for c in customers])[0]
        lines = []
        for asset in selected:
            rate = asset["dailyRateInr"]
            lines.append({"assetId": asset["_id"], "dailyRateInr": rate,
                          "days": days, "lineChargeInr": days * rate})
            if status != "cancelled":
                available_after[asset["_id"]] = end
        history = [{"status": "booked", "on": booking_day.isoformat()}]
        if status == "cancelled":
            history.append({"status": "cancelled", "on": (start - DAY).isoformat()})
        else:
            history.append({"status": "active", "on": start.isoformat()})
            if status == "returned":
                history.append({"status": "returned", "on": end.isoformat()})
        record = {"bookingId": f"RE{i:05}", "customerId": person["_id"], "branchId": branch,
                  "startDate": start.isoformat(), "endDate": end.isoformat(),
                  "status": status, "lines": lines, "history": history,
                  "quotedInr": sum(line["lineChargeInr"] for line in lines)}
        if rng.random() < (0.08 if person["segment"] == "trade" else 0.03):
            record["channel"] = " Partner "
        elif rng.random() < 0.96:
            record["channel"] = rng.choice(["web", "desk", "Phone", " phone "])
        bookings.append(record)
    return {"branches": branches, "customers": customers, "assets": assets, "bookings": bookings}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "raw_dataset")
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    for name, records in generate(args.seed).items():
        write_jsonl(args.output / f"{name}.jsonl", records)
        print(f"{name}: {len(records):,}")


if __name__ == "__main__":
    main()
