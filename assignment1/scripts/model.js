// Validators for the clean collections. Business rules spanning documents
// (e.g., no overlapping rental periods) are tested in the audit.
globalThis.rentalSchemas = (() => {
    const positiveInt = { bsonType: "int", minimum: 1 };
    const identifier = pattern => ({ bsonType: "string", pattern });
    const customerId = identifier("^CU[0-9]{4}$");
    const branchId = identifier("^BR[0-9]{2}$");
    const assetId = identifier("^AS[0-9]{3}$");
    const bookingId = identifier("^RE[0-9]{5}$");
    const timestamp = { bsonType: "date" };
    const object = properties => ({
        bsonType: "object", required: Object.keys(properties), properties,
    });
    const array = (item, minItems, maxItems) => ({
        bsonType: "array", minItems, maxItems, items: object(item),
    });

    return {
        branches: object({ _id: branchId, city: { bsonType: "string", minLength: 1 } }),
        customers: object({ _id: customerId, segment: { enum: ["retail", "trade"] } }),
        assets: object({
            _id: assetId, branchId, dailyRateInr: positiveInt,
            category: { enum: ["pressure washer", "rotary hammer", "floor sander",
                "concrete mixer", "tile cutter", "wet vacuum"] },
        }),
        bookings: object({
            bookingId, customerId, branchId, startDate: timestamp, endDate: timestamp,
            status: { enum: ["returned", "active", "cancelled"] },
            channel: { enum: [null, "partner", "web", "desk", "phone"] },
            quotedInr: positiveInt,
            lines: array({ assetId, dailyRateInr: positiveInt, days: positiveInt,
                lineChargeInr: positiveInt }, 1, 3),
            history: array({ status: { enum: ["booked", "returned", "active", "cancelled"] },
                on: timestamp }, 2, 3),
        }),
    };
})();
