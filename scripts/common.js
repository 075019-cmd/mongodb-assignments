// Helpers shared by both mongosh entry points. Run from the repository root.
globalThis.bdma = (() => {
    const fs = require("fs");
    const path = require("path");
    const readline = require("readline");

    function openDatabase(fallback) {
        const name = process.env.BDMA_DB_NAME || fallback;
        if (!/^bdma_075019_a[12](?:_[a-z0-9]+)?$/.test(name) || !name.startsWith(fallback)) {
            throw new Error("Use the matching assignment's bdma_075019_a1 or a2 database name.");
        }
        const database = db.getSiblingDB(name);
        if (database.getCollectionNames().length) {
            throw new Error("Choose an empty assignment database. This script does not drop data.");
        }
        return database;
    }

    async function importJsonl(collection, filename) {
        const reader = readline.createInterface({
            input: fs.createReadStream(filename), crlfDelay: Infinity,
        });
        let batch = [];
        let count = 0;
        for await (const line of reader) {
            if (!line.trim()) continue;
            batch.push(EJSON.parse(line));
            if (batch.length === 250) {
                const result = await collection.insertMany(batch);
                count += Object.keys(result.insertedIds).length;
                batch = [];
            }
        }
        if (batch.length) {
            const result = await collection.insertMany(batch);
            count += Object.keys(result.insertedIds).length;
        }
        return count;
    }

    function write(filename, result) {
        fs.mkdirSync(path.dirname(filename), { recursive: true });
        const output = EJSON.stringify(result, null, 2, { relaxed: true }) + "\n";
        fs.writeFileSync(filename, output);
    }

    function check(condition, description) {
        if (!condition) throw new Error(description);
    }

    return { openDatabase, importJsonl, write, check };
})();
