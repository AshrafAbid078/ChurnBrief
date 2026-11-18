import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";

const webRoot = path.resolve(import.meta.dirname, "..");

test("ChurnBrief web scaffold directories exist", () => {
  const expectedDirs = [
    "src/app/login",
    "src/app/dashboard",
    "src/app/batches",
    "src/app/customers",
    "src/app/campaigns",
    "src/app/model",
    "src/components/charts",
    "src/components/tables",
    "src/components/forms",
    "src/lib",
  ];

  for (const rel of expectedDirs) {
    const fullPath = path.join(webRoot, rel);
    assert.equal(fs.existsSync(fullPath), true, `Missing directory: ${rel}`);
  }
});
