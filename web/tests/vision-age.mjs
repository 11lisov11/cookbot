import assert from "node:assert/strict";
import {ageAtReceipt} from "../src/visionAge.ts";

assert.equal(ageAtReceipt(900, 850, 800), 950);
assert.equal(ageAtReceipt(900, 50, 0), 950);
assert.equal(ageAtReceipt(1450, 50, 0), 1500);
assert.equal(ageAtReceipt(900, 799.9, 800), 900);
