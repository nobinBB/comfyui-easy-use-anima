import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";

const filename = process.argv[2] || new URL("../anima_loader.js", import.meta.url);
const source = fs.readFileSync(filename, "utf8").replace(/^import\b[\s\S]*?;\r?$/gm, "");
const extensions = [];
const pending = [];
const context = {
    app: { registerExtension(extension) { extensions.push(extension); } },
    queueMicrotask(callback) { pending.push(callback); },
    setTimeout(callback) { pending.push(callback); },
    requestAnimationFrame(callback) { pending.push(callback); },
    resizeNode() {},
    setWidgetVisible(widget, visible) { widget.hidden = !visible; },
    setCompatibleWidgetValue(node, name, value) { node.widgets.find(w => w.name === name).value = value; },
    installWidgetValueCompatibility(node) { node.valueBridge = true; },
    installSharedWidgetValueCompatibility(node) { node.sharedBridge = true; },
    scheduleCompatibleNodeWidgetSync() {},
};
vm.runInNewContext(source, context);
const loaderExtension = extensions.find(e => e.name === "easy-use-anima.AnimaLoader");
const compatibility = extensions.find(e => e.name === "easy-use-anima.AllNodesCompatibility");
function flush() { while (pending.length) pending.shift()(); }
function makeNode(type) {
    return {
        type,
        widgets: [
            ["checkPoint", "None (use separate model / CLIP / VAE)"],
            ["model_name", "model"], ["weight_dtype", "default"], ["clip_name", "clip"],
            ["clip_device", "default"], ["vae_name", "vae"], ["resolution", "1024 x 1024"],
            ["empty_latent_width", 1024], ["empty_latent_height", 1024], ["batch_size", 1],
            ["positive", "{a|b}"], ["negative", "bad"], ["wildcard_seed", 0], ["wildcard_directory", ""],
        ].map(([name, value]) => ({ name, value })),
        configure(info) { this.lastConfigured = info.widgets_values; },
    };
}
const node = makeNode("easy animaAllFullLoader");
loaderExtension.nodeCreated(node);
compatibility.nodeCreated(node);
flush();
assert.equal(node.sharedBridge, true);
assert.equal(node.widgets.find(w => w.name === "empty_latent_width").hidden, true);
node.widgets.find(w => w.name === "resolution").callback("width x height (custom)");
flush();
assert.equal(node.widgets.find(w => w.name === "empty_latent_width").hidden, false);
node.widgets.find(w => w.name === "checkPoint").callback("full.safetensors");
flush();
assert.equal(node.widgets.find(w => w.name === "model_name").hidden, true);
const values = node.widgets.map(w => w.value);
node.configure({ widgets_values: [...values], properties: {} });
flush();
assert.deepEqual(node.lastConfigured, values, "new schema must never use the old positional migration");
const old = makeNode("easy animaLoaderV2");
loaderExtension.nodeCreated(old);
old.configure({ widgets_values: [1, 2, 3, 4, 5, 6, 7, 8, 9], properties: {} });
flush();
assert.equal(old.lastConfigured[0], "None (use separate model / CLIP / VAE)");
assert.equal(old.lastConfigured.length, 10);
console.log("PASS: ALL-Full callbacks, shared-state bridge, checkpoint/custom-size visibility, schema migration isolation");
