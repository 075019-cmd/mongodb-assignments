load("scripts/common.js");
load("assignment1/scripts/model.js");
load("assignment1/scripts/audit.js");
load("assignment1/scripts/queries.js");

(async function runRentalAssignment() {
const rentalDB = bdma.openDatabase("bdma_075019_a1");
const path = require("path");
const dataNames = ["branches", "customers", "assets", "bookings"];
const rawCounts = {};
for (const name of dataNames) {
    rentalDB.createCollection(name, { validator: { $jsonSchema: rentalSchemas[name] } });
    const target = name === "bookings" ? "raw_bookings" : name;
    rawCounts[name] = await bdma.importJsonl(rentalDB.getCollection(target),
        path.join("assignment1", "data", "raw_dataset", name + ".jsonl"));
}

const before = rentalAudit(rentalDB, "raw_bookings");
bdma.check(before.invalidDates === 0 && before.invalidChannel === 0 &&
    before.duplicateBookingIdGroups === 0, "Unexpected input issues. Inspect the raw collections.");
rentalDB.bookings.createIndex({ bookingId: 1 }, { unique: true });
rentalDB.bookings.createIndex({ status: 1, quotedInr: -1, bookingId: 1 });
rentalDB.bookings.createIndex({ "lines.assetId": 1 });

const transform = [
    { $set: {
        startDate: { $toDate: "$startDate" }, endDate: { $toDate: "$endDate" },
        history: { $map: { input: "$history", in: { status: "$$this.status", on: { $toDate: "$$this.on" } } } },
        channel: {
            $cond: [{ $in: [{ $type: "$channel" }, ["null", "missing"]] }, null,
                { $toLower: { $trim: { input: "$channel" } } }],
        },
    } },
    { $merge: { into: "bookings", on: "bookingId", whenMatched: "fail", whenNotMatched: "insert" } },
];
rentalDB.raw_bookings.aggregate(transform).toArray();
const after = rentalAudit(rentalDB, "bookings");
const hardFailures = ["duplicateBookingIdGroups", "duplicateContentGroups", "missingRequiredFields",
    "invalidChannel", "invalidStatus", "nonBsonPickupDate", "nonIntegerQuote", "invalidDates",
    "impossibleDateOrder", "invalidLineNumericValues", "lineChargeMismatch", "quoteMismatch",
    "negativeBookingQuote", "invalidLineCount", "duplicateAssetWithinBooking", "invalidHistory",
    "invalidCustomerReference", "invalidBranchReference", "invalidAssetReference", "wrongAssetBranch",
    "overlappingAssetBookings"];
for (const name of hardFailures) bdma.check(after[name] === 0, "Failed clean audit: " + name);

const document = rentalDB.bookings.findOne({}, { _id: 0 });
function rejectionCode(sample) {
    try {
        const success = rentalDB.bookings.insertOne(sample);
        rentalDB.bookings.deleteOne({ _id: success.insertedId });
        return null;
    } catch (error) {
        return error.code;
    }
}
const invalidStatusRejection = rejectionCode({ ...document, bookingId: "RE99999", status: "invalid" });
const duplicateKeyRejection = rejectionCode(document);
bdma.check(invalidStatusRejection === 121 && duplicateKeyRejection === 11000,
    "Expected validation and duplicate-key rejection codes.");

const scratch = rentalDB.workflow_checks;
scratch.insertOne({ _id: "crud-demo", notes: [], stage: "created" });
const edited = scratch.updateOne({ _id: "crud-demo" }, { $set: { stage: "review" },
    $push: { notes: "checked" } });
const removedNote = scratch.updateOne({ _id: "crud-demo" }, { $pull: { notes: "checked" } });
const deleted = scratch.deleteOne({ _id: "crud-demo" });
bdma.check(edited.modifiedCount === 1 && removedNote.modifiedCount === 1 && deleted.deletedCount === 1
    && scratch.countDocuments() === 0, "CRUD test did not reconcile.");
const cleanCounts = Object.fromEntries(dataNames.map(name => [name, rentalDB.getCollection(name).countDocuments()]));
for (const [name, count] of Object.entries(cleanCounts)) bdma.check(rawCounts[name] === count, name);
const queries = rentalQueries(rentalDB);
const plan = rentalDB.bookings.find({ status: "returned", quotedInr: { $gte: 5000 } })
    .sort({ quotedInr: -1, bookingId: 1 }).limit(5).explain("executionStats");

const evidence = {
    mongoVersion: rentalDB.version(),
    rawCounts, cleanCounts, before, after,
    indexes: rentalDB.bookings.getIndexes().map(index => ({
        name: index.name, key: index.key, unique: index.name === "_id_" || !!index.unique,
    })),
    indexedQuery: {
        returned: plan.executionStats.nReturned, keysExamined: plan.executionStats.totalKeysExamined,
        docsExamined: plan.executionStats.totalDocsExamined, plan: plan.queryPlanner.winningPlan,
    },
    controlledTests: { invalidStatusRejection, duplicateKeyRejection, inserted: 1,
        setAndPushModified: edited.modifiedCount, pullModified: removedNote.modifiedCount, deleted: deleted.deletedCount,
        scratchRemaining: scratch.countDocuments() },
};
bdma.write("assignment1/results/audit.json", evidence);
bdma.write("assignment1/results/queries.json", queries);
printjson({ database: rentalDB.getName(), ...evidence, indexedQuery: {
    returned: evidence.indexedQuery.returned, keysExamined: evidence.indexedQuery.keysExamined,
    docsExamined: evidence.indexedQuery.docsExamined,
} });
})();
