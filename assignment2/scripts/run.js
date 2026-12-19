load("scripts/common.js");
load("assignment2/scripts/analytics.js");

(async function runRetailAssignment() {
    const database = bdma.openDatabase("bdma_075019_a2");
    const preparation = JSON.parse(require("fs").readFileSync("assignment2/results/preparation.json", "utf8"));
    const path = require("path");
    const stageDirectory = process.env.BDMA_RETAIL_STAGE || path.join("assignment2", "data", "staged");
    const numbers = ["int", "long"];
    const requiredLine = ["stockCode", "description", "quantity", "unitPriceTenThousandthsGbp", "merchandise"];
    database.createCollection("invoices", { validator: { $jsonSchema: {
        bsonType: "object", required: ["_id", "invoiceDate", "country", "customerId", "kind", "eligible", "lines"],
        properties: {
            _id: { bsonType: "string", pattern: "^(?:[CA])?[0-9]{6}$" },
            invoiceDate: { bsonType: "date" }, country: { bsonType: ["string", "null"] },
            customerId: { bsonType: ["string", "null"], pattern: "^[0-9]{5}$" },
            kind: { enum: ["sale", "cancellation", "adjustment"] }, eligible: { bsonType: "bool" },
            lines: { bsonType: "array", minItems: 1, items: {
                bsonType: "object", required: requiredLine, properties: {
                    stockCode: { bsonType: ["string", "null"] }, description: { bsonType: ["string", "null"] },
                    quantity: { bsonType: numbers }, unitPriceTenThousandthsGbp: { bsonType: numbers },
                    merchandise: { bsonType: "bool" },
                },
            } },
        },
    } } });
    database.createCollection("customers", { validator: { $jsonSchema: {
        bsonType: "object", required: ["_id"], properties: { _id: { bsonType: "string", pattern: "^[0-9]{5}$" } },
    } } });
    database.createCollection("products", { validator: { $jsonSchema: {
        bsonType: "object", required: ["_id", "description"],
        properties: { _id: { bsonType: "string" }, description: { bsonType: ["string", "null"] } },
    } } });
    const collectionCounts = {};
    for (const name of ["customers", "products", "invoices"]) {
        const collection = database.getCollection(name);
        await bdma.importJsonl(collection, path.join(stageDirectory, name + ".jsonl"));
        collectionCounts[name] = collection.countDocuments();
    }
    for (const [field, name] of Object.entries({
        invoices: "clean_invoices", products: "product_documents", customers: "customer_documents",
    })) bdma.check(collectionCounts[field] === preparation.counts[name], "Import counts differ for " + field);

    database.invoices.createIndex({ eligible: 1, kind: 1, invoiceDate: 1 });
    database.invoices.createIndex({ customerId: 1, invoiceDate: 1, _id: 1 });
    const queries = {};
    for (const [name, pipeline] of Object.entries(retailAnalysis.pipelines)) {
        queries[name] = database.invoices.aggregate(pipeline).toArray();
    }
    const countRows = pipeline => database.invoices.aggregate([...pipeline, { $count: "n" }]).toArray()[0]?.n ?? 0;
    const missingCustomerLinks = countRows([
        { $match: { customerId: { $type: "string" } } },
        { $group: { _id: "$customerId" } },
        { $lookup: { from: "customers", localField: "_id", foreignField: "_id", as: "reference" } },
        { $match: { "reference.0": { $exists: false } } },
    ]);
    const missingProductLinks = countRows([
        { $unwind: "$lines" }, { $match: { "lines.merchandise": true } },
        { $group: { _id: "$lines.stockCode" } },
        { $lookup: { from: "products", localField: "_id", foreignField: "_id", as: "reference" } },
        { $match: { "reference.0": { $exists: false } } },
    ]);
    const lineRollup = database.invoices.aggregate([
        { $group: { _id: null, lineTotal: { $sum: { $size: "$lines" } } } },
    ]).toArray()[0].lineTotal;
    const reportRollup = database.invoices.aggregate([
        { $match: retailAnalysis.period },
        { $group: { _id: null, invoices: { $sum: 1 }, lines: { $sum: { $size: "$lines" } } } },
    ]).toArray()[0];
    const invalid = { _id: "INVALID-VALIDATION-CHECK" };
    let validationCode;
    try {
        database.invoices.insertOne(invalid);
        database.invoices.deleteOne(invalid);
    } catch (error) {
        validationCode = error.code;
    }

    bdma.check(lineRollup === preparation.counts.clean_invoice_lines, "Line count mismatch");
    bdma.check(missingCustomerLinks === 0 && missingProductLinks === 0, "Unmatched reference");
    bdma.check(validationCode === 121 && database.invoices.countDocuments() === collectionCounts.invoices,
        "Validation rejection or baseline count did not reconcile");
    const marketThresholds = [50, 100, 200];
    const rankings = Object.fromEntries(marketThresholds.map(floor => [
        floor, queries.cancellationByMarket.filter(row => row._id && row.eligibleInvoices >= floor),
    ]));
    const evidence = { mongoVersion: database.version(), collectionCounts, lineRollup, reportRollup,
        missingCustomerLinks, missingProductLinks, validationCode,
        indexes: database.invoices.getIndexes().map(index => ({ name: index.name, key: index.key })),
    };
    bdma.write("assignment2/results/validation.json", evidence);
    bdma.write("assignment2/results/analytics.json", { ...queries, marketVolumeSensitivity: rankings });
    printjson({ database: database.getName(), ...evidence, repeat: queries.repeatOverall,
        cancellations: queries.cancellationOverall, topMarketFloor100: rankings[100][0] });
})();
