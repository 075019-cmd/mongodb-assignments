// Every pipeline uses a calendar 2010 reporting window. December 2009
// purchases are available solely to identify previously observed customers.
globalThis.retailAnalysis = (() => {
    const start = ISODate("2010-01-01T00:00:00Z");
    const end = ISODate("2011-01-01T00:00:00Z");
    const period = { invoiceDate: { $gte: start, $lt: end } };
    const percentage = (numerator, denominator) => ({
        $round: [{ $multiply: [{ $divide: [numerator, denominator] }, 100] }, 2],
    });
    const month = field => ({ $dateToString: { date: field, format: "%Y-%m", timezone: "UTC" } });

    const cohortBase = [
        { $match: { invoiceDate: { $lt: end }, eligible: true, kind: "sale", customerId: { $type: "string" } } },
        { $sort: { customerId: 1, invoiceDate: 1, _id: 1 } },
        { $group: { _id: "$customerId", first: { $first: "$invoiceDate" },
            country: { $first: "$country" }, dates: { $push: "$invoiceDate" } } },
        { $match: { first: { $gte: start } } },
        { $set: { deadline: { $dateAdd: { startDate: "$first", unit: "day", amount: 90 } } } },
        { $match: { deadline: { $lt: end } } },
        { $set: { repeat: { $anyElementTrue: [{ $map: {
            input: "$dates", in: { $and: [{ $gt: ["$$this", "$first"] }, { $lte: ["$$this", "$deadline"] }] },
        } }] } } },
    ];

    function cohortSummary(dimensions, order) {
        return [...cohortBase,
            { $group: { _id: dimensions, eligibleCustomers: { $sum: 1 },
                repeatedCustomers: { $sum: { $cond: ["$repeat", 1, 0] } } } },
            { $set: { repeatPct: percentage("$repeatedCustomers", "$eligibleCustomers") } },
            { $sort: order },
        ];
    }

    const matchedTradeInvoices = [{ $match: { ...period, eligible: true } }];
    const eligibleSummary = [
        ...matchedTradeInvoices,
        { $group: {
            _id: "$kind", invoices: { $sum: 1 },
            identifiedInvoices: { $sum: { $cond: [{ $ne: ["$customerId", null] }, 1, 0] } },
            lines: { $sum: { $size: "$lines" } },
        } },
        { $sort: { _id: 1 } },
    ];

    function cancellationSummary(dimensions, order) {
        return [...matchedTradeInvoices,
            { $group: { _id: dimensions, eligibleInvoices: { $sum: 1 },
                cancellations: { $sum: { $cond: [{ $eq: ["$kind", "cancellation"] }, 1, 0] } } } },
            { $set: { cancellationSharePct: percentage("$cancellations", "$eligibleInvoices") } },
            { $sort: order },
        ];
    }

    const cancellationProducts = [
        { $match: { ...period, eligible: true, kind: "cancellation" } },
        { $unwind: "$lines" },
        { $match: { "lines.merchandise": true, "lines.quantity": { $lt: 0 },
            "lines.unitPriceTenThousandthsGbp": { $gt: 0 } } },
        { $group: { _id: "$lines.stockCode", flaggedLines: { $sum: 1 },
            units: { $sum: { $abs: "$lines.quantity" } },
            flaggedValueScaledGbp: { $sum: {
                $multiply: [{ $abs: "$lines.quantity" }, "$lines.unitPriceTenThousandthsGbp"],
            } } } },
        { $sort: { flaggedLines: -1, _id: 1 } },
        { $lookup: { from: "products", localField: "_id", foreignField: "_id", as: "product" } },
        { $set: { product: { $first: "$product.description" } } },
    ];

    return { period, pipelines: {
        eligibleSummary,
        repeatOverall: cohortSummary(null, { _id: 1 }),
        repeatByMonth: cohortSummary(month("$first"), { _id: 1 }),
        repeatByMarket: cohortSummary("$country", { eligibleCustomers: -1, _id: 1 }),
        cancellationOverall: cancellationSummary(null, { _id: 1 }),
        cancellationByMonth: cancellationSummary(month("$invoiceDate"), { _id: 1 }),
        cancellationByMarket: cancellationSummary("$country", { cancellationSharePct: -1, eligibleInvoices: -1, _id: 1 }),
        cancellationProducts,
    } };
})();
