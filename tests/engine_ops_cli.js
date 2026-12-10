#!/usr/bin/env node
// Test shim for js/engine_ops.js: the op table the page and the worker share.
//   {"op":"cleanContainerFile","file":<b64>,"args":{...}} -> {file:<b64>, findings, actions}
//   {"op":"cleanTextFile","file":<b64>,"args":{...}}      -> {file:<b64>}
//   {"op":"stylometryScore","args":{"text":...}}          -> the report
const path = require("path");
const { ops } = require(path.join(__dirname, "..", "js", "engine_ops.js"));

let raw = "";
process.stdin.setEncoding("utf8");
process.stdin.on("data", (d) => (raw += d));
process.stdin.on("end", async () => {
  const req = JSON.parse(raw);
  const args = { layerAOptions: {}, ...req.args };
  if (req.file !== undefined) args.file = new File([Buffer.from(req.file, "base64")], "input");
  const r = await ops[req.op](args);
  let out = r.report;
  if (req.op === "cleanContainerFile") {
    out = { file: Buffer.from(r.buffer).toString("base64"), findings: r.before.findings, actions: r.actions };
  } else if (req.op === "cleanTextFile") {
    // The page wraps `cleaned` in a Blob, so the bytes are taken the same way.
    out = { file: Buffer.from(await new Blob([r.cleaned]).arrayBuffer()).toString("base64") };
  }
  process.stdout.write(JSON.stringify(out));
});
