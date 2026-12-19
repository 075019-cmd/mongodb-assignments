// Run the same quality checks before and after transformation.
globalThis.rentalAudit = (database, collection) => {
    const source = database.getCollection(collection);
    const countPipeline = stages => source.aggregate([...stages, { $count: "n" }]).toArray()[0]?.n ?? 0;
    const groupCount = key => countPipeline([
        { $group: { _id: key, copies: { $sum: 1 } } },
        { $match: { copies: { $gt: 1 } } },
    ]);
    const date = value => ({ $convert: { input: value, to: "date", onError: null, onNull: null } });
    const badReference = (field, target) => countPipeline([
        { $lookup: { from: target, localField: field, foreignField: "_id", as: "matched" } },
        { $match: { "matched.0": { $exists: false } } },
    ]);
    const channel = { $toLower: { $trim: { input: { $ifNull: ["$channel", ""] } } } };
    const dates = { $set: { start: date("$startDate"), end: date("$endDate") } };
    const lineAssetCheck = condition => countPipeline([
        { $unwind: "$lines" },
        { $lookup: { from: "assets", localField: "lines.assetId", foreignField: "_id", as: "asset" } },
        { $match: { $expr: condition } },
        { $group: { _id: "$bookingId" } },
    ]);
    const checkArray = (field, condition) => source.countDocuments({
        $expr: { $gt: [{ $size: { $filter: { input: field, cond: condition } } }, 0] },
    });
    const duplicates = countPipeline([
        { $unset: "_id" },
        { $group: { _id: "$$ROOT", copies: { $sum: 1 } } },
        { $match: { copies: { $gt: 1 } } },
    ]);

    return {
        documents: source.countDocuments(),
        duplicateBookingIdGroups: groupCount("$bookingId"),
        duplicateContentGroups: duplicates,
        missingRequiredFields: source.countDocuments({
            $or: ["bookingId", "customerId", "branchId", "startDate", "endDate", "status", "lines",
                "history", "quotedInr"].map(field => ({ [field]: { $exists: false } })),
        }),
        channelMissing: source.countDocuments({ channel: { $exists: false } }),
        channelNull: source.countDocuments({ channel: { $type: "null" } }),
        channelEmpty: source.countDocuments({ channel: "" }),
        channelFormatting: source.countDocuments({
            $expr: { $and: [{ $eq: [{ $type: "$channel" }, "string"] }, { $ne: ["$channel", channel] }] },
        }),
        invalidChannel: source.countDocuments({
            $expr: { $not: [{ $in: [channel, ["", "partner", "web", "desk", "phone"]] }] },
        }),
        invalidStatus: source.countDocuments({ status: { $nin: ["returned", "active", "cancelled"] } }),
        nonBsonPickupDate: source.countDocuments({ $expr: { $ne: [{ $type: "$startDate" }, "date"] } }),
        nonIntegerQuote: source.countDocuments({ $expr: { $ne: [{ $type: "$quotedInr" }, "int"] } }),
        invalidDates: countPipeline([dates, { $match: { $or: [{ start: null }, { end: null }] } }]),
        impossibleDateOrder: countPipeline([dates, { $match: {
            start: { $ne: null }, end: { $ne: null }, $expr: { $gte: ["$start", "$end"] },
        } }]),
        invalidLineNumericValues: checkArray("$lines", { $or: [
            { $lt: ["$$this.days", 1] }, { $gt: ["$$this.days", 7] },
            { $lte: ["$$this.dailyRateInr", 0] }, { $lte: ["$$this.lineChargeInr", 0] },
        ] }),
        lineChargeMismatch: checkArray("$lines", {
            $ne: ["$$this.lineChargeInr", { $multiply: ["$$this.days", "$$this.dailyRateInr"] }],
        }),
        quoteMismatch: source.countDocuments({
            $expr: { $ne: ["$quotedInr", { $sum: "$lines.lineChargeInr" }] },
        }),
        negativeBookingQuote: source.countDocuments({ quotedInr: { $lt: 0 } }),
        bookingQuoteAbove5000: source.countDocuments({ quotedInr: { $gt: 5000 } }),
        invalidLineCount: source.countDocuments({
            $expr: { $or: [{ $lt: [{ $size: "$lines" }, 1] }, { $gt: [{ $size: "$lines" }, 3] }] },
        }),
        duplicateAssetWithinBooking: source.countDocuments({
            $expr: { $ne: [{ $size: "$lines" }, { $size: { $setUnion: ["$lines.assetId", []] } }] },
        }),
        invalidHistory: source.countDocuments({
            $expr: {
                $let: {
                    vars: { historyDates: { $map: { input: "$history", in: date("$$this.on") } } },
                    in: { $or: [
                        { $in: [null, "$$historyDates"] },
                        { $ne: ["$$historyDates", { $sortArray: { input: "$$historyDates", sortBy: 1 } }] },
                        { $ne: ["$history.status", {
                            $switch: {
                                branches: [
                                    { case: { $eq: ["$status", "returned"] }, then: ["booked", "active", "returned"] },
                                    { case: { $eq: ["$status", "active"] }, then: ["booked", "active"] },
                                ],
                                default: ["booked", "cancelled"],
                            },
                        }] },
                    ] },
                },
            },
        }),
        invalidCustomerReference: badReference("customerId", "customers"),
        invalidBranchReference: badReference("branchId", "branches"),
        invalidAssetReference: lineAssetCheck({ $eq: [{ $size: "$asset" }, 0] }),
        wrongAssetBranch: lineAssetCheck({ $and: [
            { $eq: [{ $size: "$asset" }, 1] }, { $ne: [{ $first: "$asset.branchId" }, "$branchId"] },
        ] }),
        overlappingAssetBookings: countPipeline([
            { $match: { status: { $ne: "cancelled" } } },
            dates, { $unwind: "$lines" },
            { $setWindowFields: {
                partitionBy: "$lines.assetId", sortBy: { start: 1, bookingId: 1 },
                output: { previousLatestEnd: { $max: "$end", window: { documents: ["unbounded", -1] } } },
            } },
            { $match: { $expr: { $gt: ["$previousLatestEnd", "$start"] } } },
            { $group: { _id: "$bookingId" } },
        ]),
    };
};
