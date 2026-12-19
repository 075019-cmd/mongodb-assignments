"""Build the field dictionaries, cleaning logs and four evidence-based reports."""
import argparse
import csv
import json
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image as PILImage
import reportlab
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parents[1]
NAVY = colors.HexColor("#122839")
TEAL = colors.HexColor("#096C61")
GREY = colors.HexColor("#4B5B62")
LINE = colors.HexColor("#DCE7E5")
TINT = colors.HexColor("#EDF5F2")
WHITE = colors.white
W, H = A4
M = 43
BODY = W - 2 * M
STUDENT = "Bhavya Arora  |  075019  |  Section K"
COURSE = "Big Data Management and Analytics"
FONT = "BitstreamVera"
BOLD = "BitstreamVera-Bold"
FONT_DIR = Path(reportlab.__file__).resolve().parent / "fonts"
pdfmetrics.registerFont(TTFont(FONT, FONT_DIR / "Vera.ttf"))
pdfmetrics.registerFont(TTFont(BOLD, FONT_DIR / "VeraBd.ttf"))
pdfmetrics.registerFont(TTFont("BitstreamVera-Italic", FONT_DIR / "VeraIt.ttf"))
pdfmetrics.registerFontFamily(FONT, normal=FONT, bold=BOLD, italic="BitstreamVera-Italic", boldItalic=BOLD)

DICTIONARY_1 = """branches|_id|string|yes|BR followed by two digits; unique||BR01|Branch PK
branches|city|string|yes|Nonempty city label||Delhi|
customers|_id|string|yes|CU followed by four digits; unique||CU0105|Customer PK
customers|segment|string|yes|retail, trade||retail|
assets|_id|string|yes|AS followed by three digits; unique||AS002|Asset PK
assets|branchId|string|yes|Known home branch||BR01|branches._id
assets|category|string|yes|Concrete mixer, floor sander, pressure washer, rotary hammer, tile cutter, wet vacuum (lowercase)||pressure washer|
assets|dailyRateInr|int32|yes|Positive rate|INR per day|650|
bookings|_id|objectId|yes|MongoDB-generated unique internal ID||ObjectId|
bookings|bookingId|string|yes|RE followed by five digits; unique index||RE00008|Business PK
bookings|customerId|string|yes|Known customer||CU0105|customers._id
bookings|branchId|string|yes|Known branch; matches the line assets' branch||BR01|branches._id
bookings|startDate|date|yes|Pickup date; before endDate|UTC midnight|2025-01-01|
bookings|endDate|date|yes|Scheduled exclusive end|UTC midnight|2025-01-08|
bookings|status|string|yes|active, returned, cancelled||returned|
bookings|channel|string or null|yes|web, desk, phone, partner, null (unknown)||phone|
bookings|quotedInr|int32|yes|Sum of all line charges; positive|INR|4550|
bookings|lines|array<object>|yes|One to three distinct assets per booking||[{assetId: AS002}]|Embedded
bookings|lines[].assetId|string|yes|Allocated serialized asset||AS002|assets._id
bookings|lines[].dailyRateInr|int32|yes|Historical per-day quote; positive|INR per day|650|
bookings|lines[].days|int32|yes|Rental days; generated between 1 and 7|Days|7|
bookings|lines[].lineChargeInr|int32|yes|Rate x days; positive|INR|4550|
bookings|history|array<object>|yes|Ordered events; two to three||[{status: booked}]|Embedded
bookings|history[].status|string|yes|booked, active, returned, cancelled||booked|
bookings|history[].on|date|yes|Event day in chronological order|UTC midnight|2024-12-30|
raw_bookings|All booking fields|as above|varies|Matches bookings fields except the raw overrides below||RE00008|Same foreign keys
raw_bookings|startDate, endDate, history[].on|string|yes|ISO calendar string|Day|2025-01-01|
raw_bookings|channel|string|no|Unnormalized labels or absent (unknown)|| Phone |
workflow_checks|_id, stage, notes|mixed|test only|Ephemeral test collection. No retained rows.||crud-demo|"""
DICTIONARY_2 = """invoices|_id|string|yes|Unique invoice number, optionally C/A-prefixed||536365|Invoice PK
invoices|invoiceDate|date|yes|Source wall clock represented with matching UTC label|Timestamp|2010-12-01T08:26:00Z|
invoices|country|string or null|yes|Source customer country; null if unknown||United Kingdom|
invoices|customerId|string or null|yes|Five-digit known buyer ID, null if unknown||17850|customers._id
invoices|kind|string|yes|sale, cancellation, adjustment. Cancellation uses C prefix.||sale|
invoices|eligible|boolean|yes|Sale/cancellation with at least one signed, positive-priced merchandise line||true|
invoices|lines|array<object>|yes|Source lines sharing a consistent invoice header||[{stockCode: 85123A}]|Embedded
invoices|lines[].stockCode|string or null|yes|Trimmed uppercase source stock code||85123A|products._id for qualifying product codes
invoices|lines[].description|string or null|yes|Trimmed source item description; null if absent||WHITE HANGING HEART T-LIGHT HOLDER|
invoices|lines[].quantity|int32 or int64|yes|Signed integral quantity|Units|6|
invoices|lines[].unitPriceTenThousandthsGbp|int32 or int64|yes|Original price x 10000, exact|GBP x 10000|25500|
invoices|lines[].merchandise|boolean|yes|Stock code has five digits plus up to three uppercase letters||true|
customers|_id|string|yes|Known five-digit source customer ID||17850|Customer PK
products|_id|string|yes|Merchandise code||85123A|Product PK
products|description|string or null|yes|Most common nonblank line description; alphabetical tie-break||WHITE HANGING HEART T-LIGHT HOLDER|
raw_workbook|Invoice|source Excel text/number|yes|Identifier; initial C means cancellation||536365|Grouped into invoices
raw_workbook|StockCode|source Excel text/number|no|Item identifier||85123A|Product code
raw_workbook|Description|source Excel text|no|Item text||WHITE HANGING HEART T-LIGHT HOLDER|
raw_workbook|Quantity|source Excel number|yes|Signed line quantity|Units|6|
raw_workbook|InvoiceDate|source Excel datetime|yes|Invoice timestamp|Wall time|2010-12-01 08:26|
raw_workbook|Price|source Excel number|yes|Unit price|GBP|2.55|
raw_workbook|Customer ID|source Excel text/number|no|Source customer reference||17850|Customer identifier
raw_workbook|Country|source Excel text|no|Reported customer country||United Kingdom|"""


def read(assignment, filename):
    return json.loads((ROOT / assignment / "results" / (filename + ".json")).read_text(encoding="utf-8"))


def csv_file(path, columns, records):
    with path.open("w", newline="", encoding="utf-8") as target:
        writer = csv.writer(target)
        writer.writerow(columns)
        writer.writerows(records)


def tables():
    a1 = read("assignment1", "audit")
    a2 = read("assignment2", "preparation")["counts"]
    for index, dictionary in enumerate((DICTIONARY_1, DICTIONARY_2), 1):
        csv_file(ROOT / f"assignment{index}/data/data_dictionary.csv",
                 ("collection", "field", "type", "required", "meaning_and_rules", "units", "example", "relationship"),
                 (row.split("|") for row in dictionary.splitlines()))
    treatments = {
        "channelMissing": "Set explicit BSON null; preserve booking.",
        "channelNull": "Represent unspecified values explicitly; preserve booking.",
        "channelFormatting": "Trim and lowercase strings.",
        "nonBsonPickupDate": "Convert pickup, planned end and events to BSON dates.",
        "bookingQuoteAbove5000": "Check arithmetic and retain valid high quotes.",
    }
    csv_file(ROOT / "assignment1/results/cleaning_log.csv",
             ("check", "raw_booking_count_or_groups", "clean_booking_count_or_groups", "action", "runnable_check"),
             ((key, before, a1["after"][key], treatments.get(key, "Audit complete; no change needed."),
               "assignment1/scripts/audit.js") for key, before in a1["before"].items()))
    actions = [
        ("all_workbook_rows", "Retain complete original workbook."),
        ("outside_load_window", "Exclude from analysis scope; keep in original workbook."),
        ("invalid_source_dates", "Exclude unparsable timestamp rows from staging."),
        ("rows_in_scope", "Profile December 2009 through December 2010."),
        ("report_year_raw_rows", "Record calendar 2010 source row count before cleaning."),
        ("invalid_invoice_rows_excluded", "Exclude unrecognized invoice numbers."),
        ("invalid_quantity_or_price_rows_excluded", "Exclude non-integral quantity or unrepresentable price."),
        ("conflicting_invoice_rows_excluded", "Exclude the complete affected invoice."),
        ("rows_with_trimmed_text", "Trim text and preserve the line."),
        ("rows_with_missing_customer", "Retain source line. Set unknown ID to null unless the invoice header resolves it."),
        ("rows_with_missing_description", "Retain line; use explicit null description."),
        ("rows_with_missing_country", "Retain line; use explicit null country if no invoice-level value exists."),
        ("exact_repeat_rows_retained", "Keep lines with identical raw values; test SKU sensitivity separately."),
        ("nonpositive_price_rows_retained", "Retain for audit; these amounts do not qualify a trade invoice."),
        ("negative_quantity_rows_retained", "Retain signed values; only eligible cancellation trade lines use negative units."),
        ("non_merchandise_code_rows_retained", "Retain but exclude from the identifying trade-line rule."),
        ("clean_invoice_lines", "Verify staged embedded lines against MongoDB totals."),
        ("clean_invoices", "Write one clean document per invoice."),
    ]
    csv_file(ROOT / "assignment2/results/cleaning_log.csv", ("check", "observed_count", "action", "runnable_check"),
             ((key, a2.get(key, 0), action, "assignment2/scripts/prepare.py") for key, action in actions))


def paragraph(text, kind="body"):
    specs = {
        "body": (9.5, 14, NAVY, FONT), "small": (8, 11, GREY, FONT),
        "heading": (14, 18, TEAL, BOLD), "subheading": (10, 13, TEAL, BOLD),
        "title": (26, 30, NAVY, BOLD), "sub": (11, 16, GREY, FONT),
        "table": (8.5, 11, NAVY, FONT), "th": (8.5, 11, WHITE, BOLD),
        "compact": (8.8, 12.4, NAVY, FONT), "kpi": (18, 22, TEAL, BOLD),
        "label": (8, 11, GREY, BOLD),
    }
    size, height, ink, face = specs[kind]
    return Paragraph(text, ParagraphStyle(kind, fontName=face, fontSize=size,
        leading=height, textColor=ink, alignment=TA_LEFT, spaceAfter=0))


def block(title, content, compact=False):
    return KeepTogether([paragraph(title, "subheading" if compact else "heading"), Spacer(1, 4),
        paragraph(content, "compact" if compact else "body"), Spacer(1, 10)])


def report_table(head, data, widths):
    items = [[paragraph(escape(str(x)), "th") for x in head]]
    items += [[paragraph(escape(str(x)), "table") for x in row] for row in data]
    table = Table(items, colWidths=widths, hAlign="LEFT", repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), TEAL), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), (WHITE, TINT)),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LINEBELOW", (0, -1), (-1, -1), 0.5, LINE),
    ]))
    return table


def tiles(metrics):
    cells = [[paragraph(escape(value), "kpi"), paragraph(escape(label), "label")] for value, label in metrics]
    table = Table([cells], colWidths=[BODY / 4] * 4)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), TINT), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 10), ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
        ("LEFTPADDING", (0, 0), (-1, -1), 10), ("LINEAFTER", (0, 0), (-2, -1), 0.8, WHITE),
    ]))
    return table


def header(title, subtitle, metrics, assignment):
    return [paragraph(f"ASSIGNMENT {assignment}  /  MONGODB", "label"), Spacer(1, 7),
            paragraph(title, "title"), Spacer(1, 6), paragraph(subtitle, "sub"),
            Spacer(1, 6), paragraph(STUDENT, "label"), Spacer(1, 14), tiles(metrics), Spacer(1, 15)]


def figure(path, caption, width=BODY, height=220):
    if not path.exists():
        return []
    with PILImage.open(path) as image:
        ratio = image.width / image.height
    effective = min(width, ratio * height)
    diagram = Image(str(path), width=effective, height=effective / ratio, hAlign="LEFT")
    return [KeepTogether([diagram, Spacer(1, 3), paragraph(caption, "small"), Spacer(1, 10)])]


def page_frame(canvas, doc, repo, title):
    canvas.setTitle(title)
    canvas.setAuthor("Bhavya Arora, FORE School of Management")
    canvas.setFillColor(TEAL)
    canvas.rect(M, H - 39, 19, 3, fill=1, stroke=0)
    canvas.setFont(BOLD, 9)
    canvas.setFillColor(NAVY)
    canvas.drawString(M + 27, H - 40, "FORE SCHOOL OF MANAGEMENT")
    canvas.setFont(FONT, 8)
    canvas.setFillColor(GREY)
    canvas.drawRightString(W - M, H - 40, "PGDM Big Data Analytics")
    canvas.setStrokeColor(LINE)
    canvas.line(M, 41, W - M, 41)
    canvas.setFont(FONT, 8)
    if repo:
        label = repo.removeprefix("https://")
        canvas.setFillColor(TEAL)
        canvas.drawString(M, 27, label)
        canvas.linkURL(repo, (M, 24, M + canvas.stringWidth(label, FONT, 8), 37), relative=0)
    else:
        canvas.setFillColor(GREY)
        canvas.drawString(M, 27, "Source files and results accompany this report.")
    canvas.setFillColor(GREY)
    canvas.drawRightString(W - M, 27, f"{COURSE}  /  {doc.page}")


def pdf(path, elements, title, repo):
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=M-6, rightMargin=M-6,
                            topMargin=57, bottomMargin=49, allowSplitting=1)
    draw = lambda canvas, d: page_frame(canvas, d, repo, title)
    doc.build(elements, onFirstPage=draw, onLaterPages=draw)


def assignment_one(repo):
    directory = ROOT / "assignment1"
    audit = read("assignment1", "audit")
    query = read("assignment1", "queries")
    check = read("assignment1", "reconciliation")
    before, after = audit["before"], audit["after"]
    raw, clean = audit["rawCounts"], audit["cleanCounts"]
    test = audit["controlledTests"]
    overview = [(name.title(), f"{raw[name]:,}", f"{clean[name]:,}") for name in ("branches", "customers", "assets", "bookings")]
    branch = [(row["city"], f"{row['bookings']:,}", f"{row['cancelled']:,}",
        f"{row['cancellationPct']:.2f}%") for row in query["branchStatus"]]
    days = query["assetDays"][0]
    status = {row["_id"]: row for row in query["statusCounts"]}
    metrics = [(f"{raw['bookings']:,}", "Raw bookings"), (f"{clean['bookings']:,}", "Clean bookings"),
        (f"{before['channelFormatting']:,}", "Channels standardized"), (f"{check['passed']}/{check['total']}", "Independent checks passed")]
    title = "Equipment rental database"
    subtitle = "Document design, data preparation and query validation"
    count_table = lambda: report_table(("Collection", "Raw", "Clean"), overview, [BODY * .52, BODY * .24, BODY * .24])
    branch_table = lambda: report_table(("Branch", "Bookings", "Cancelled", "Cancellation share"), branch,
                                       [BODY * .32, BODY * .20, BODY * .20, BODY * .28])
    report = header(title, subtitle, metrics, 1) + [
        block("Business objective", "A fictional rental operator needs to answer what was reserved, by whom, from which branch, and at what quoted rate. The booking model captures the transaction and its status trail. Shared collections describe branches, customers and individually tracked assets."),
        block("Design and record grain", "One booking represents a customer reservation. Embed the bounded lines and history arrays so a booking carries the agreed prices and event sequence. Reference the customer, home branch and serialized asset because they are shared across many records."),
        count_table(), Spacer(1, 13),
        block("Relationships", "<b>Booking to customer and branch.</b> customerId and branchId reference their collection identifiers. <b>Booking line to asset.</b> Each assetId references one serialized item and is checked against the booking branch. <b>Asset to branch.</b> Each asset carries its home branch ID."),
        block("Synthetic source and scope", "The seeded generator simulates pickup dates in the first half of 2025, weighted demand, rental durations, cancellation outcomes and constrained asset availability. The raw JSONL is preserved. The original booking source and cleaned collections are stored separately."),
        PageBreak(), paragraph("Audit, cleaning and enforcement", "title"), Spacer(1, 10),
        report_table(("Check", "Before", "After", "Action"), [
            ("Channel case or spacing", before["channelFormatting"], after["channelFormatting"], "Trimmed and lowercased."),
            ("Missing channel field", before["channelMissing"], after["channelMissing"], f"Represented as null on {after['channelNull']} bookings."),
            ("Pickup not stored as BSON Date", before["nonBsonPickupDate"], after["nonBsonPickupDate"], "Converted pickup, end, and history values."),
            ("Duplicate ID groups", before["duplicateBookingIdGroups"], after["duplicateBookingIdGroups"], "Audited by business key."),
            ("Overlapping bookings", before["overlappingAssetBookings"], after["overlappingAssetBookings"], "Verified by serialized asset and dates."),
            ("Quotes above INR 5,000", before["bookingQuoteAbove5000"], after["bookingQuoteAbove5000"], "Verified and retained."),
        ], [BODY*.35, BODY*.12, BODY*.12, BODY*.41]), Spacer(1, 13),
        block("Validation and indexes", f"Schema validation rejected an invalid status with code {test['invalidStatusRejection']}. The unique bookingId index rejected a duplicate with code {test['duplicateKeyRejection']}. A compound index supports a status-filtered quote ranking. It examined {audit['indexedQuery']['keysExamined']} keys and {audit['indexedQuery']['docsExamined']} documents for the {audit['indexedQuery']['returned']} returned result rows. An assetId multikey index supports embedded asset lookups. The controlled insert, edit, array push/pull and delete left {test['scratchRemaining']} test records."),
        block("Checks with zero issues", "No booking IDs were duplicated. No required booking field, customer, branch or asset reference was unresolved. Date order, line-charge arithmetic, quote totals and status history passed the audit. Python also recomputed the resulting status counts, charge totals, branch rates and asset-days."),
        *figure(directory / "screenshots/02_cleaning.png", "Figure 1. MongoDB Compass shows the live raw and cleaned counts.", height=190),
        PageBreak(), paragraph("Queries and operational findings", "title"), Spacer(1, 10),
        branch_table(), Spacer(1, 11),
        block("Selected query outputs", f"The findOne sample shows references and an embedded asset line. A status filter, quote comparison, projection and sort returned the five highest returned-booking quotes, starting at INR {query['highQuoteReturned'][0]['quotedInr']:,}. Dot notation found {query['dotNotationDaysAtLeastFive']:,} bookings with a line of at least five days. With an additional rate of INR 650 on the <i>same line</i>, an elemMatch query found {query['extendedLineCount']:,}. A lookup joined branch names for the table above."),
        block("Operational reading", f"Delhi handled {branch[0][1]} bookings, and {escape(days['_id'])} led returned rentals with {days['bookedAssetDays']:,} asset-days. The returned status accounted for {status['returned']['bookings']:,} bookings. The branch differences suggest where an actual operator could investigate capacity and cancellations. Quotes in this synthetic data do not represent realized revenue."),
        block("Reproduce and validate", f"Run the Python generator, then assignment1/scripts/run.js with mongosh, then the independent reconciliation script. All {check['total']} comparisons passed. Actual MongoDB Community {audit['mongoVersion']} outputs, scripts, workbook-free raw exports, dictionary and Compass evidence are in the accompanying files."),
        *figure(directory / "screenshots/05_lookup.png", "Figure 2. An executed cross-collection query in the Compass shell.", height=165),
    ]
    one = header(title, subtitle, metrics, 1) + [
        block("Objective and model", "One booking links a customer and branch to serialized equipment and embeds its charge lines and status history. The seed produces plausible rental data for four fictional Delhi NCR branches. Shared records stay in separate collections.", True),
        count_table(), Spacer(1, 11),
        block("Data preparation", f"Standardized <b>{before['channelFormatting']:,}</b> channel strings, converted dates for all <b>{clean['bookings']:,}</b> bookings and preserved <b>{after['channelNull']}</b> unknown channels as null. No bookings were removed. All {after['bookingQuoteAbove5000']} quotes above INR 5,000 were retained after checks.", True),
        block("Schema, indexes and queries", f"Removed the controlled CRUD record after testing. Schema rejected invalid status ({test['invalidStatusRejection']}) and the unique index rejected duplicate ID ({test['duplicateKeyRejection']}). The quote-ranking index examined {audit['indexedQuery']['keysExamined']} keys for {audit['indexedQuery']['returned']} rows. An embedded-line filter matched {query['extendedLineCount']} bookings. A lookup linked branch totals to branch names.", True),
        branch_table(), Spacer(1, 11),
        block("Validation and limits", f"Python matched {check['passed']} of {check['total']} audit and query results. The simulation illustrates operational queries; quoted values do not represent paid revenue. Reproduce using generate.py, run.js and reconcile.py. MongoDB Community {audit['mongoVersion']} and Compass were used.", True),
    ]
    pdf(directory / "reports/Assignment_1_Report.pdf", report, title, repo)
    pdf(directory / "reports/Assignment_1_One_Page_Report.pdf", one, title, repo)


def assignment_two(repo):
    directory = ROOT / "assignment2"
    q = read("assignment2", "analytics")
    p = read("assignment2", "preparation")["counts"]
    v = read("assignment2", "validation")
    check = read("assignment2", "reconciliation")
    repeat, cancel = q["repeatOverall"][0], q["cancellationOverall"][0]
    sale = next(row for row in q["eligibleSummary"] if row["_id"] == "sale")
    market = {row["_id"]: row for row in q["cancellationByMarket"]}
    germany, uk = market["Germany"], market["United Kingdom"]
    month = {row["_id"]: row for row in q["repeatByMonth"]}
    jan, may = month["2010-01"], month["2010-05"]
    top = q["cancellationProducts"][0]
    title = "Online retail business analysis"
    subtitle = "90-day repeat purchase and cancellation workload  |  Calendar 2010"
    metrics = [(f"{cancel['eligibleInvoices']:,}", "Eligible trade invoices"), (f"{repeat['repeatPct']:.2f}%", "90-day repeat purchase"),
               (f"{cancel['cancellationSharePct']:.2f}%", "Cancellation invoice share"), (f"{check['passed']}/{check['total']}", "Independent checks passed")]
    sample = [
        ("First buyers · January", f"{jan['repeatedCustomers']} / {jan['eligibleCustomers']}", f"{jan['repeatPct']:.2f}%"),
        ("First buyers · May", f"{may['repeatedCustomers']} / {may['eligibleCustomers']}", f"{may['repeatPct']:.2f}%"),
        ("Cancellation · Germany", f"{germany['cancellations']} / {germany['eligibleInvoices']}", f"{germany['cancellationSharePct']:.2f}%"),
        ("Cancellation · United Kingdom", f"{uk['cancellations']:,} / {uk['eligibleInvoices']:,}", f"{uk['cancellationSharePct']:.2f}%"),
    ]
    comparison = lambda: report_table(("Segment", "Numerator / denominator", "Rate"), sample,
                                      [BODY*.48, BODY*.32, BODY*.20])
    dataset = f"UCI Online Retail II contains {p['all_workbook_rows']:,} source lines. The report uses {v['reportRollup']['lines']:,} cleaned 2010 lines in {v['reportRollup']['invoices']:,} invoices before eligibility filters. December 2009 supplies the baseline for repeat buyers."
    repeat_definition = f"<b>{repeat['repeatedCustomers']:,} / {repeat['eligibleCustomers']:,} = {repeat['repeatPct']:.2f}%.</b> The denominator is identified first-observed buyers with all 90 days visible in the report. A later eligible purchase by day 90 enters the numerator."
    cancel_definition = f"<b>{cancel['cancellations']:,} / {cancel['eligibleInvoices']:,} = {cancel['cancellationSharePct']:.2f}%.</b> Count C-prefixed invoices divided by eligible sale plus C-prefixed invoices. An eligible invoice has a qualifying merchandise line with the expected quantity sign and positive unit price."
    recommendations = f"Test a reminder with a UK customer cohort and measure 90-day repeats against a holdout. Sample German flag records for process issues while planning for the UK's larger workload. Review SKU {top['_id']}, which had {top['flaggedLines']} flagged lines."
    limits = "The one-month lookback misses older purchases, some buyer IDs are absent and the source cannot link each cancellation to an original order or explain its cause."
    report = header(title, subtitle, metrics, 2) + [
        block("Business context", "A UK non-store giftware retailer serves domestic and overseas buyers, including wholesale customers. Marketing needs to decide where a repeat-order campaign is worth testing. Operations needs to distinguish high cancellation shares from high absolute case volume."),
        block("Source and scope", dataset + " The unchanged source is credited to Daqing Chen (2012), UCI Machine Learning Repository, CC BY 4.0. The source's timestamps are stored with a matching wall-clock reading."),
        block("Architecture", f"A purchase or cancellation is one invoice document with embedded lines. A known customerId references a customer. Each qualifying merchandise code references a product. The staged load has {v['collectionCounts']['invoices']:,} invoices, {v['collectionCounts']['customers']:,} buyer identifiers, and {v['collectionCounts']['products']:,} products."),
        report_table(("Preparation measure", "Observed", "Treatment"), [
            ("Lines in staging scope", f"{p['rows_in_scope']:,}", "December 2009 through December 2010"),
            ("Conflicting invoice metadata", f"{p['conflicting_invoices_excluded']:,} invoices", f"Excluded {p['conflicting_invoice_rows_excluded']:,} lines"),
            ("Exact repeated rows", f"{p['exact_repeat_rows_retained']:,}", "Retained. No source line identifier."),
            ("Missing customer at line level", f"{p['rows_with_missing_customer']:,}", "Kept for valid non-cohort analyses."),
        ], [BODY*.36, BODY*.24, BODY*.40]), Spacer(1, 12),
        block("Validated baseline", f"{v['lineRollup']:,} staged lines reconciled to MongoDB. The customer-ID and merchandise-code joins found no unresolved keys. A deliberately invalid invoice was rejected by schema validation with code {v['validationCode']}."),
        PageBreak(), paragraph("Problem 1  |  Repeat purchasing", "title"), Spacer(1, 12),
        block("Marketing decision", "Identify observed buyer cohorts where a second-purchase reminder can be tested on a meaningful population."),
        block("KPI and pipeline", repeat_definition + " Filter eligible sales with a customer ID, sort by customer and timestamp, then group to first observed purchase and the subsequent invoice dates. Apply the calendar and follow-up criteria before aggregating by month or first-purchase market."),
        comparison(), Spacer(1, 10),
        block("What the cohort results show", f"The May cohort's {may['repeatPct']:.2f}% trails January's {jan['repeatPct']:.2f}% by {jan['repeatPct']-may['repeatPct']:.2f} percentage points. Among eligible sales, {sale['identifiedInvoices']:,} of {sale['invoices']:,} invoices had a customer ID. The analysis is dominated by UK customers. Use the time and market differences as starting points for a controlled test, since customer mix and timing may also differ."),
        block("Recommended test", "Randomize an eligible UK customer cohort into a reminder group and a holdout group. Measure second eligible purchase within 90 days, monitor enrollment coverage, and compare outcomes across groups."),
        *figure(directory / "screenshots/02_repeat_purchase.png", "Figure 1. Compass executes the repeat-purchase pipeline on the imported invoices.", height=182),
        PageBreak(), paragraph("Problem 2  |  Cancellation workload", "title"), Spacer(1, 12),
        block("Operations decision", "Decide where to investigate unusually high shares of flagged invoices, and where to allocate time to the largest volume of cases."),
        block("KPI and pipeline", cancel_definition + " First filter the calendar window and invoice eligibility. Then count the overall and cancellation populations together. Group by market and month, calculate the percentage and apply a volume floor. Unwind cancellation lines only for the product drill-down."),
        block("What the results show", f"Germany has the highest share at the tested floors of 50, 100 and 200 eligible invoices. The UK produces {uk['cancellations']:,} of the {cancel['cancellations']:,} flagged invoices. SKU {top['_id']} ({escape(top['product'])}) has {top['flaggedLines']} qualifying flagged lines. Suppressing {check['product_duplicate_sensitivity']['lines_suppressed']} matching flagged lines within invoices left the top five SKUs in the same order."),
        block("Recommended follow-up", "Sample German cases to identify documented processes to investigate, and allocate case-review time for the UK's higher volume. Track flagged counts and invoice share together. Link to original orders and add reason codes before estimating customer returns or causes."),
        block("Reconciliation and limits", f"Python reproduced {check['passed']} of {check['total']} counts, percentages, joins and sensitivity checks. {limits} The retail report describes one historical source and does not establish the effect of a campaign or operational change."),
        *figure(directory / "screenshots/03_cancellation_share.png", "Figure 2. Compass shows the cancellation numerator and denominator.", height=183),
        paragraph('Source and licence <link href="https://doi.org/10.24432/C5CG6D" color="#096C61">UCI Online Retail II</link>. Reproduce with prepare.py, analytics.js, run.js and reconcile.py.', "small"),
    ]
    one = header(title, subtitle, metrics, 2) + [
        block("Data and scope", dataset, True),
        block("1  Where should marketing test for more repeat orders?", repeat_definition, True),
        block("2  Where should operations investigate cancellations?", cancel_definition, True),
        comparison(), Spacer(1, 12),
        block("Managerial actions", recommendations, True),
        block("Validation and limitations", f"MongoDB Community {v['mongoVersion']} and Compass, with {check['passed']}/{check['total']} Python checks passed. Market rankings used a 100-invoice floor and were tested at 50 and 200. {limits}", True),
        paragraph('Reproduce with prepare.py, run.js and reconcile.py. <link href="https://doi.org/10.24432/C5CG6D" color="#096C61">UCI Online Retail II</link> (CC BY 4.0).', "small"),
    ]
    pdf(directory / "reports/Assignment_2_Report.pdf", report, title, repo)
    pdf(directory / "reports/Assignment_2_One_Page_Report.pdf", one, title, repo)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", help="Verified repository URL to include in the PDF footers")
    args = parser.parse_args()
    tables()
    assignment_one(args.repository)
    assignment_two(args.repository)
