// Read images with the phone engine in Node (models run by tests/phone/bridge.py).
//
//   node tests/phone/read.js <models dir> <image>... [--json] [--model cyrillic] [--max-side 1600]
//
// Prints the text of each image, or one JSON object per line with --json.
"use strict";
const { spawn } = require("child_process");
const path = require("path");
const Engine = require("../../web/static/local/engine.js");
const DATA = require("./data.js");
const Turkish = require("../../web/static/local/turkish.js");
const Words = require("../../web/static/local/words.js");
const zlib = require("zlib");
const fs = require("fs");

function bridge(models) {
  const proc = spawn(process.env.PYTHON || "python3", [path.join(__dirname, "bridge.py"), models], { stdio: ["pipe", "pipe", "inherit"] });
  // Replies are framed: u32 header length, header, u32 payload length, payload.
  // Large replies arrive in many chunks: they are joined once, when complete.
  let buf = Buffer.alloc(0), pending = [], pendingLen = 0, need = 8;
  const waiting = [];
  proc.stdout.on("data", (chunk) => {
    pending.push(chunk); pendingLen += chunk.length;
    if (buf.length + pendingLen < need) return;
    buf = Buffer.concat([buf, ...pending]); pending = []; pendingLen = 0;
    for (;;) {
      if (buf.length < 4) { need = 8; return; }
      const hl = buf.readUInt32LE(0);
      if (buf.length < 8 + hl) { need = 8 + hl; return; }
      const pl = buf.readUInt32LE(4 + hl);
      if (buf.length < 8 + hl + pl) { need = 8 + hl + pl; return; }
      const header = JSON.parse(buf.subarray(4, 4 + hl).toString());
      const payload = Buffer.from(buf.subarray(8 + hl, 8 + hl + pl));
      buf = buf.subarray(8 + hl + pl);
      need = 8;
      waiting.shift()({ header, payload });
    }
  });
  let chain = Promise.resolve();
  const call = (header, payload = Buffer.alloc(0)) => {
    const p = chain.then(() => new Promise((resolve) => {
      waiting.push(resolve);
      const h = Buffer.from(JSON.stringify(header));
      const lens = Buffer.alloc(4); lens.writeUInt32LE(h.length);
      const plen = Buffer.alloc(4); plen.writeUInt32LE(payload.length);
      proc.stdin.write(Buffer.concat([lens, h, plen, payload]));
    }));
    chain = p.catch(() => {});
    return p;
  };
  return { call, close: () => proc.stdin.end() };
}

async function main() {
  const args = process.argv.slice(2);
  const flag = (name, dflt) => { const i = args.indexOf(name); if (i < 0) return dflt; const v = args[i + 1]; args.splice(i, 2); return v; };
  const json = args.includes("--json"); if (json) args.splice(args.indexOf("--json"), 1);
  const model = flag("--model", null);
  const maxSide = Number(flag("--max-side", 1600));
  const probe = flag("--probe", "cyrillic,arabic,korean,th,el,devanagari,ta,te").split(",").filter(Boolean);
  const [models, ...images] = args;
  const b = bridge(models);
  const dicts = {};
  const has = {};
  for (const m of ["cls", "rec:multi", ...probe.map((p) => `rec:${p}`), ...(model ? [`rec:${model}`] : [])]) {
    has[m] = (await b.call({ op: "has", model: m })).header.ok;
    if (has[m] && m.startsWith("rec:")) dicts[m.slice(4)] = (await b.call({ op: "dict", model: m })).header.chars;
  }
  const engine = Engine.createEngine({
    run: async (m, data, dims) => {
      const r = await b.call({ op: "run", model: m, dims }, Buffer.from(data.buffer, data.byteOffset, data.byteLength));
      const ab = r.payload.buffer.slice(r.payload.byteOffset, r.payload.byteOffset + r.payload.byteLength);
      return { data: new Float32Array(ab), dims: r.header.dims };
    },
    dict: (m) => dicts[m],
    hasModel: (m) => m === "det" || !!has[m],
  });
  const data = DATA.load();
  const list = (f) => zlib.gunzipSync(fs.readFileSync(path.join(__dirname, "..", "..", "litera", "data", f))).toString().split(/\s+/).filter(Boolean);
  const frequency = zlib.gunzipSync(fs.readFileSync(path.join(__dirname, "..", "..", "litera", "data", "tr_freq.txt.gz"))).toString();
  const restorer = Turkish.createRestorer(list("tr_words.txt.gz"), { frequency });
  const words = Words.createWordTools({ eng: list("en_words.txt.gz") }, restorer);
  for (const file of images) {
    const im = await b.call({ op: "image", path: file });
    const [h, w] = im.header.dims;
    const img = { width: w, height: h, data: new Uint8ClampedArray(im.payload.buffer, im.payload.byteOffset, im.payload.byteLength) };
    const r = await engine.read(img, { maxSide, model, probe, canUse: async (m) => !!has[`rec:${m}`] });
    const d = Engine.describe(r, { data, restorer, words });
    if (json) console.log(JSON.stringify({ file, text: d.text, conf: r.conf, model: r.model, script: d.script, language: d.language, timings: r.timings, words: d.words.length, rotation: r.rotation, lines: r.lines }));
    else console.log(`== ${file} [${r.model} ${d.script} ${d.language} conf ${r.conf} rot ${r.rotation} ${r.timings.total} ms]\n${d.text}\n`);
  }
  b.close();
}

main().catch((e) => { console.error(e); process.exit(1); });
