import assert from "node:assert/strict";
import { pathToFileURL } from "node:url";

// Pass the installed helper path to test the deployed file as well.
const moduleUrl = process.argv[2]
    ? pathToFileURL(process.argv[2])
    : new URL("../web/nodes2_compat.js", import.meta.url);
const { installWidgetValueCompatibility, syncCompatibleNodeWidgets,
    scheduleCompatibleNodeWidgetSync, installSharedWidgetValueCompatibility } = await import(moduleUrl);

const widgets = [
    { name: "text_1", value: "" },
    { name: "text_2", value: "" },
    { name: "steps", value: 20 },
    { name: "cfg", value: 8 },
    { name: "sampler_name", value: "euler" },
    { name: "scheduler", value: "normal" },
];
const nativeSerialize = function (info) { info.nativeCalled = true; };
const node = { widgets, onSerialize: nativeSerialize };
installWidgetValueCompatibility(node);
assert.equal(node.onSerialize, nativeSerialize, "native serialization must remain unchanged");

// Classic text/number callbacks do not necessarily emit onWidgetChanged.
// Autosave used to replay the initially cached empty string/20/8 here.
const edited = ["<lora:test:0.8>", "edited prompt", 32, 5.5, "er_sde", "beta57"];
widgets.forEach((widget, index) => { widget.value = edited[index]; });
const info = { widgets_values: widgets.map((widget) => widget.value) };
node.onSerialize(info);
syncCompatibleNodeWidgets(node);
scheduleCompatibleNodeWidgetSync(node);
await new Promise((resolve) => setTimeout(resolve, 75));
assert.deepEqual(widgets.map((widget) => widget.value), edited);
assert.deepEqual(info.widgets_values, edited);

// Vue may emit before its widget setter runs; both objects receive the event.
const vueText = { name: "text_1", value: "stale" };
node.onWidgetChanged("text_1", "Vue edit", "stale", vueText);
assert.equal(widgets[0].value, "Vue edit");
assert.equal(vueText.value, "Vue edit");

// A subsequent classic edit must beat the older Vue value during a switch.
widgets[0].value = "new classic edit";
syncCompatibleNodeWidgets(node);
assert.equal(vueText.value, "new classic edit");
assert.equal(widgets[0].value, "new classic edit");
console.log("PASS: classic edits, autosave, delayed sync, Vue edits, renderer switch");

// Nodes 2.0 calls a concrete widget's callback, not onWidgetChanged. A native
// widget can still be bound to an obsolete state after a renderer transition.
const shared = { value: 20 };
function nativeWidget(state) {
    return {
        name: "steps", _state: state,
        get value() { return this._state.value; },
        set value(value) { this._state.value = value; },
        bindRegisteredState(id) { assert.equal(id, "131"); this._state = shared; },
    };
}
const samplerWidget = nativeWidget({ value: 9 });
const samplerNode = { id: "131", widgets: [samplerWidget], onSerialize: nativeSerialize };
installSharedWidgetValueCompatibility(samplerNode);
assert.equal(samplerWidget.value, 20, "bind to native store, never replay stale 9");
const rendererWidget = nativeWidget(shared);
rendererWidget.callback = samplerWidget.callback;
shared.value = 37;
rendererWidget.callback(37);
assert.equal(samplerWidget.value, 37, "Vue callback reaches live execution widget");
assert.equal(rendererWidget.value, 37);
samplerWidget.value = 41;
syncCompatibleNodeWidgets(samplerNode);
assert.equal(rendererWidget.value, 41, "classic edits use the same store");
samplerWidget._state = { value: 2 };
syncCompatibleNodeWidgets(samplerNode);
assert.equal(shared.value, 41, "switch must not restore the stale private value");
assert.equal(samplerWidget.value, 41);
const callback = samplerWidget.callback;
installSharedWidgetValueCompatibility(samplerNode);
assert.equal(samplerWidget.callback, callback, "never stack callback wrappers");
assert.equal(samplerNode.onSerialize, nativeSerialize);
console.log("PASS: Vue callback-only edits, native shared-state rebind, classic edits, idempotence");

// Reproduce the real failure observed after workflow reload: the combo's
// closure restores heun while BaseWidget's registered state remains euler.
class SharedCombo {
    constructor(name, state) { this.name = name; this._state = state; }
    get value() { return this._state.value; }
    set value(value) { this._state.value = value; }
    bindRegisteredState() { return true; }
}
for (const [name, initial, restored, next] of [
    ["sampler_name", "euler", "heun", "dpmpp_2m"],
    ["scheduler", "simple", "karras", "beta57"],
]) {
    const state = { value: initial };
    const widget = new SharedCombo(name, state);
    const node = { widgets: [widget], onSerialize: nativeSerialize };
    installSharedWidgetValueCompatibility(node);
    let closureValue = initial;
    let sideEffectValue;
    Object.defineProperty(widget, "value", {
        configurable: true,
        get() { return closureValue; },
        set(value) { closureValue = value; sideEffectValue = this.value; },
    });
    widget.value = restored;
    assert.equal(state.value, initial, "reproduced detached legacy closure");
    node.onConfigure({ widgets_values_named: { [name]: restored } });
    assert.equal(state.value, restored, "workflow restoration reaches native state");
    state.value = next;
    assert.equal(widget.value, next, "Vue writes are immediately visible to classic");
    widget.value = restored;
    assert.equal(state.value, restored, "classic writes update the same state");
    assert.equal(sideEffectValue, restored, "visibility handler sees the new value");
    const descriptor = Object.getOwnPropertyDescriptor(widget, "value");
    syncCompatibleNodeWidgets(node);
    node.onConfigure({});
    assert.equal(Object.getOwnPropertyDescriptor(widget, "value").set, descriptor.set);
    assert.equal(node.onSerialize, nativeSerialize);
}
console.log("PASS: detached sampler/scheduler descriptors, workflow restoration, one shared state, side effects");
