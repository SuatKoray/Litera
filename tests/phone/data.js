// Engine data (word lists, letters, names) as the phone app loads it from data.json.
"use strict";
const { execFileSync } = require("child_process");
const path = require("path");

function prepare(raw) {
  return {
    ...raw,
    stopwords: Object.fromEntries(Object.entries(raw.stopwords).map(([k, v]) => [k, new Set(v)])),
  };
}

function load() {
  const out = execFileSync(process.env.PYTHON || "python3", [path.join(__dirname, "..", "..", "tools", "build_site.py"), "--data-only"]);
  return prepare(JSON.parse(out.toString()));
}

module.exports = { load, prepare };
