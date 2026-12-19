// Call rentalQueries(db.getSiblingDB("bdma_075019_a1")) in mongosh.
globalThis.rentalQueries = database => {
    const rentals = database.bookings;
    const preview = { _id: 0, bookingId: 1, startDate: 1, status: 1, quotedInr: 1 };
    const statusCounts = rentals.aggregate([
        { $group: { _id: "$status", bookings: { $sum: 1 }, quotedInr: { $sum: "$quotedInr" } } },
        { $sort: { bookings: -1, _id: 1 } },
    ]).toArray();
    const branchStatus = rentals.aggregate([
        { $group: { _id: "$branchId", bookings: { $sum: 1 },
            returned: { $sum: { $cond: [{ $eq: ["$status", "returned"] }, 1, 0] } },
            cancelled: { $sum: { $cond: [{ $eq: ["$status", "cancelled"] }, 1, 0] } } } },
        { $lookup: { from: "branches", localField: "_id", foreignField: "_id", as: "branch" } },
        { $unwind: "$branch" },
        { $project: { _id: 0, branchId: "$_id", city: "$branch.city", bookings: 1,
            returned: 1, cancelled: 1, cancellationPct: {
                $round: [{ $multiply: [{ $divide: ["$cancelled", "$bookings"] }, 100] }, 2],
            } } },
        { $sort: { bookings: -1, branchId: 1 } },
    ]).toArray();
    const assetDays = rentals.aggregate([
        { $match: { status: "returned" } },
        { $unwind: "$lines" },
        { $lookup: { from: "assets", localField: "lines.assetId", foreignField: "_id", as: "asset" } },
        { $unwind: "$asset" },
        { $group: { _id: "$asset.category", bookedAssetDays: { $sum: "$lines.days" } } },
        { $sort: { bookedAssetDays: -1, _id: 1 } },
    ]).toArray();
    const extendedLine = { lines: { $elemMatch: { days: { $gte: 5 }, dailyRateInr: { $gte: 650 } } } };
    return {
        sampleBooking: rentals.findOne({ bookingId: "RE00001" }, { _id: 0 }),
        highQuoteReturned: rentals.find({ status: "returned", quotedInr: { $gte: 5000 } }, preview)
            .sort({ quotedInr: -1, bookingId: 1 }).limit(5).toArray(),
        webOrPhone: rentals.countDocuments({ $and: [
            { $or: [{ channel: "web" }, { channel: "phone" }] }, { status: { $ne: "cancelled" } },
        ] }),
        dotNotationDaysAtLeastFive: rentals.countDocuments({ "lines.days": { $gte: 5 } }),
        extendedLineCount: rentals.countDocuments(extendedLine),
        extendedLineExamples: rentals.find(extendedLine, { _id: 0, bookingId: 1,
            lines: { $elemMatch: extendedLine.lines.$elemMatch } }).sort({ bookingId: 1 }).limit(3).toArray(),
        statusCounts, branchStatus, assetDays,
    };
};
