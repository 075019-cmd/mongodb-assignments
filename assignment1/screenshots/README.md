# Compass execution evidence

These images came from MongoDB Compass 1.49.12 connected to the local MongoDB Community 8.0.20 instance. The captures are cropped to remove the connection sidebar and unrelated shell output.

| Image | Evidence |
|---|---|
| 01_overview.png | Collections, document counts, and indexes |
| 02_cleaning.png | Raw and clean booking counts, missing channels, and BSON dates |
| 03_embedded_and_references.png | Booking line array and references to customer, branch, and asset |
| 04_elem_match.png | Embedded-line filter requiring both conditions in one line |
| 05_lookup.png | Booking joined to its branch name |
| 06_validation_indexes.png | Live index names and schema validation failure code |

The complete runnable checks and outputs are in ../scripts and ../results. The controlled insert, update, pull and delete counts are in ../results/audit.json.
