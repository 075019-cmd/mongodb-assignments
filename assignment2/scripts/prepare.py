"""Profile the unmodified UCI workbook and stage BSON-ready MongoDB records."""
import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
START = datetime(2009, 12, 1)
REPORT_START = datetime(2010, 1, 1)
END = datetime(2011, 1, 1)
FIELDS = ("invoice", "stockcode", "description", "quantity", "invoicedate",
          "price", "customerid", "country")
INVOICE = re.compile(r"(?:[CA])?\d{6}")
PRODUCT = re.compile(r"\d{5}[A-Z]{0,3}")


def text(value):
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return "" if value is None else str(value).strip()


def integral(value):
    result = Decimal(str(value))
    if not result.is_finite() or result != result.to_integral_value():
        raise ValueError("Expected a whole number")
    return int(result)


def ejson_date(value):
    # Source timestamps lack offsets. Store the clock values with a UTC label
    # to keep the same business day/month in MongoDB and Python.
    return {"$date": value.isoformat(timespec="milliseconds") + "Z"}


def write_jsonl(path, rows):
    with path.open("w", encoding="utf-8", newline="\n") as target:
        for row in rows:
            print(json.dumps(row, ensure_ascii=False, separators=(",", ":")), file=target)


def workbook_rows(path, audit):
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        for sheet in workbook.worksheets:
            rows = sheet.iter_rows(values_only=True)
            header = [str(value).lower().replace(" ", "") for value in next(rows)]
            header = [{"invoiceno": "invoice", "unitprice": "price"}.get(h, h) for h in header]
            indices = [header.index(field) for field in FIELDS]
            for row in rows:
                cells = tuple(row[index] for index in indices)
                if all(value is None for value in cells):
                    audit["empty_workbook_rows"] += 1
                    continue
                audit[f"workbook_rows_{sheet.title}"] += 1
                yield cells
    finally:
        workbook.close()


def prepare(source, destination, results):
    destination.mkdir(parents=True, exist_ok=True)
    results.mkdir(parents=True, exist_ok=True)
    audit = Counter()
    groups = defaultdict(list)
    previous = set()
    for invoice, stock, label, count, when, price, customer, country in workbook_rows(source, audit):
        if not isinstance(when, datetime):
            audit["invalid_source_dates"] += 1
            continue
        if not START <= when < END:
            audit["outside_load_window"] += 1
            continue

        audit["rows_in_scope"] += 1
        if when >= REPORT_START:
            audit["report_year_raw_rows"] += 1
        key = (invoice, stock, label, count, when, price, customer, country)
        if key in previous:
            audit["exact_repeat_rows_retained"] += 1
        previous.add(key)
        code = text(invoice).upper()
        if not INVOICE.fullmatch(code):
            audit["invalid_invoice_rows_excluded"] += 1
            continue
        try:
            units = integral(count)
            price_scaled = integral(Decimal(str(price)) * 10_000)
        except (InvalidOperation, ValueError, OverflowError):
            audit["invalid_quantity_or_price_rows_excluded"] += 1
            continue
        stock_code = text(stock).upper()
        customer_id = text(customer) or None
        if customer_id and not re.fullmatch(r"\d{5}", customer_id):
            audit["invalid_customer_ids_set_null"] += 1
            customer_id = None
        if customer_id is None:
            audit["rows_with_missing_customer"] += 1
        if not text(label):
            audit["rows_with_missing_description"] += 1
        if not text(country):
            audit["rows_with_missing_country"] += 1
        audit["rows_with_trimmed_text"] += int(
            any(isinstance(value, str) and value != value.strip() for value in (stock, label, country))
        )
        audit["nonpositive_price_rows_retained"] += int(price_scaled <= 0)
        audit["negative_quantity_rows_retained"] += int(units < 0)
        audit["zero_quantity_rows_retained"] += int(units == 0)
        product = bool(PRODUCT.fullmatch(stock_code))
        audit["non_merchandise_code_rows_retained"] += int(not product)
        groups[code].append((when, text(country) or None, customer_id, {
            "stockCode": stock_code or None, "description": text(label) or None,
            "quantity": units, "unitPriceTenThousandthsGbp": price_scaled, "merchandise": product,
        }))

    buyers = set()
    product_names = defaultdict(Counter)
    invoices = []
    for code, entries in sorted(groups.items()):
        dates = {line[0] for line in entries}
        countries = {line[1] for line in entries if line[1]}
        customer_ids = {line[2] for line in entries if line[2]}
        if max(len(dates), len(countries), len(customer_ids)) > 1:
            audit["conflicting_invoices_excluded"] += 1
            audit["conflicting_invoice_rows_excluded"] += len(entries)
            continue
        when = dates.pop()
        country = next(iter(countries), None)
        customer_id = next(iter(customer_ids), None)
        lines = [entry[3] for entry in entries]
        kind = "cancellation" if code.startswith("C") else "adjustment" if code.startswith("A") else "sale"
        direction = 1 if kind == "sale" else -1
        eligible = kind != "adjustment" and any(
            line["merchandise"] and line["quantity"] * direction > 0 and
            line["unitPriceTenThousandthsGbp"] > 0 for line in lines
        )
        invoices.append({
            "_id": code, "invoiceDate": ejson_date(when), "country": country,
            "customerId": customer_id, "kind": kind, "eligible": eligible, "lines": lines,
        })
        if customer_id:
            buyers.add(customer_id)
        for line in lines:
            if line["merchandise"]:
                names = product_names[line["stockCode"]]
                if line["description"]:
                    names[line["description"]] += 1

    audit["clean_invoices"] = len(invoices)
    audit["clean_invoice_lines"] = sum(len(invoice["lines"]) for invoice in invoices)
    audit["all_workbook_rows"] = sum(n for key, n in audit.items() if key.startswith("workbook_rows_"))
    assert audit["all_workbook_rows"] == (
        audit["rows_in_scope"] + audit["outside_load_window"] + audit["invalid_source_dates"]
    )
    assert audit["rows_in_scope"] == sum(audit[key] for key in (
        "clean_invoice_lines", "invalid_invoice_rows_excluded", "invalid_quantity_or_price_rows_excluded",
        "conflicting_invoice_rows_excluded",
    ))
    write_jsonl(destination / "invoices.jsonl", invoices)
    write_jsonl(destination / "customers.jsonl", ({"_id": buyer} for buyer in sorted(buyers)))
    write_jsonl(destination / "products.jsonl", (
        {"_id": code, "description": min(counter, key=lambda name: (-counter[name], name)) if counter else None}
        for code, counter in sorted(product_names.items())
    ))
    audit["customer_documents"] = len(buyers)
    audit["product_documents"] = len(product_names)
    with source.open("rb") as original:
        checksum = hashlib.file_digest(original, "sha256").hexdigest()
    manifest = {
        "source": "https://doi.org/10.24432/C5CG6D",
        "source_file": source.name,
        "source_sha256": checksum,
        "load_window_inclusive_exclusive": [START.isoformat(), END.isoformat()],
        "report_window_inclusive_exclusive": [REPORT_START.isoformat(), END.isoformat()],
        "counts": dict(sorted(audit.items())),
    }
    (results / "preparation.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest["counts"], indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "data" / "raw_dataset" / "online_retail_II.xlsx")
    parser.add_argument("--staging", type=Path, default=ROOT / "data" / "staged")
    parser.add_argument("--results", type=Path, default=ROOT / "results")
    arguments = parser.parse_args()
    prepare(arguments.source, arguments.staging, arguments.results)
