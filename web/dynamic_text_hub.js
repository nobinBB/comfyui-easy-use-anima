// SPDX-License-Identifier: GPL-3.0-only

import { app } from "../../../scripts/app.js";
import {
    resizeNode,
    runAfterWidgetMount,
    setWidgetVisible,
} from "./nodes2_compat.js";

const NODE_NAME = "easy animaDynamicTextHub";
const MAX_TEXT_INPUTS = 20;
const TEXTBOX_HEIGHT = 110;
const TEXT_NAME_PATTERN = /^text_(\d+)$/;
const TEXT_INPUT_TYPE = "STRING";
const INACTIVE_TEXT_INPUT_TYPE = "__EASY_ANIMA_INACTIVE_TEXT__";
const LEGACY_INPUT_SLOT_MIN_GAP = 24;
const MODE_LINE_BY_LINE = "line_by_line";
const MODE_JOIN_WITH_DELIMITER = "join_with_delimiter";
const SUPPORTED_MODES = new Set([
    MODE_LINE_BY_LINE,
    MODE_JOIN_WITH_DELIMITER,
]);

function clampCount(value) {
    const parsed = Math.round(Number(value) || 1);
    return Math.max(1, Math.min(MAX_TEXT_INPUTS, parsed));
}

function setTextboxElementStyle(widget, visible) {
    const element = widget.inputEl || widget.input || widget.element || widget.textarea;
    if (!element?.style) return;

    element.style.display = visible ? "" : "none";
    if (!visible) return;

    element.style.height = `${TEXTBOX_HEIGHT - 10}px`;
    element.style.minHeight = `${TEXTBOX_HEIGHT - 10}px`;
    element.style.maxHeight = `${TEXTBOX_HEIGHT - 10}px`;
    element.style.boxSizing = "border-box";
    element.style.resize = "none";
    element.style.overflowY = "auto";
}

function restoreLegacyTextInputSlots(node) {
    // Older releases physically removed inputs above `count`, so workflows
    // saved by those releases contain only the active text slots. Restore the
    // missing slots once when loading; from this point on their objects remain
    // stable for both legacy LiteGraph and Nodes 2.0.
    for (let index = 1; index <= MAX_TEXT_INPUTS; index++) {
        const name = `text_${index}`;
        if (node.inputs?.some((input) => input.name === name)) continue;

        const input = node.addInput(name, TEXT_INPUT_TYPE, { widget: { name } });
        input.widget ||= { name };
        if ("_widget" in input) input._widget = node.__dynamicTextWidgets[index - 1];
    }
}

function syncTextInputSlots(node, count) {
    const templates = node.__dynamicTextInputTemplates;
    for (let index = 1; index <= MAX_TEXT_INPUTS; index++) {
        const name = `text_${index}`;
        const inputIndex = node.inputs.findIndex((input) => input.name === name);
        if (inputIndex < 0) continue;
        const input = node.inputs[inputIndex];
        const template = templates.get(name);
        if (!template) continue;

        // Nodes 2.0 measures and caches slots by their array index. Keep every
        // input object at its original index instead of removeInput/addInput,
        // otherwise the DOM dot and canvas link endpoint can drift apart.
        input.widget ||= { name };
        if ("_widget" in input) {
            input._widget = node.__dynamicTextWidgets[index - 1];
        }

        if (index <= count) {
            input.type = template.type;
        } else {
            node.disconnectInput?.(inputIndex);
            // Hidden widget slots are not rendered by Nodes 2.0. Giving the
            // legacy slot an incompatible type also prevents it appearing as
            // a valid drop target when a STRING link is dragged nearby.
            input.type = INACTIVE_TEXT_INPUT_TYPE;
        }
    }
}

function positionLegacyTextInputSlots(node, count) {
    // Legacy LiteGraph draws a widget-backed input from input.pos, but recent
    // frontend builds terminate the link itself at the node's left edge.  The
    // default widget layout keeps the socket half a slot row inside the node
    // (x = 10), which becomes a very large visible gap at high canvas zoom.
    // Keep the y coordinate calculated by ComfyUI and move only the socket's
    // x coordinate to the same left edge used by the link renderer.
    const activeInputs = Array.from({ length: count }, (_, index) => (
        node.inputs?.find((slot) => slot.name === `text_${index + 1}`)
    )).filter((input) => Array.isArray(input?.pos));

    for (const input of activeInputs) input.pos[0] = 0;

    // Keep later, visible textbox slots at ComfyUI's calculated position.
    // If connected earlier widgets collapse onto them, walk backwards and
    // move only those earlier slots upward. This keeps text_1..text_N in order
    // when count grows or shrinks instead of moving them beside the controls.
    for (let index = activeInputs.length - 2; index >= 0; index--) {
        const latestAllowedY = (
            activeInputs[index + 1].pos[1] - LEGACY_INPUT_SLOT_MIN_GAP
        );
        activeInputs[index].pos[1] = Math.min(
            activeInputs[index].pos[1],
            latestAllowedY,
        );
    }

    // Current LiteGraph draws NodeSlot from boundingRect, not directly from
    // input.pos. Re-measure every moved slot or the visible green circles stay
    // stacked at their old position even though link hit-testing has moved.
    for (const input of activeInputs) {
        const inputIndex = node.inputs.indexOf(input);
        if (inputIndex >= 0) node._measureSlot?.(input, inputIndex, true);
    }

}

function alignLegacyTextInputSlots(node, count) {
    positionLegacyTextInputSlots(node, count);
    node.updateConnectionsPos?.();
    node.setDirtyCanvas?.(true, true);
    node.graph?.setDirtyCanvas?.(true, true);
}

function keepLegacyTextInputSlotsSpaced(node) {
    if (node.__dynamicTextHubArrangeWrapped || typeof node.arrange !== "function") return;
    node.__dynamicTextHubArrangeWrapped = true;

    const originalArrange = node.arrange;
    node.arrange = function () {
        const result = originalArrange.apply(this, arguments);
        const count = clampCount(this.__dynamicTextCountWidget?.value);
        // LiteGraph can call arrange again after our resize callback. Apply the
        // spacing after every native arrange so connected inputs cannot
        // collapse back into the overlapping figure-eight shown in legacy UI.
        positionLegacyTextInputSlots(this, count);
        return result;
    };
}

function resizeDynamicTextHub(node, count) {
    resizeNode(node, 360, 240);
    alignLegacyTextInputSlots(node, count);
}

function scheduleDynamicTextHubSetup(node) {
    const apply = () => {
        setupDynamicTextHub(node);
        if (!node.__dynamicTextHubReady) return;
        node.__applyDynamicTextCount(node.__dynamicTextCountWidget.value, false);
        node.__applyDynamicTextMode(node.__dynamicTextModeWidget.value);
    };

    queueMicrotask(apply);
    setTimeout(apply, 50);
    setTimeout(apply, 250);
}

function setupDynamicTextHub(node) {
    if (node.__dynamicTextHubReady) return;

    const textWidgets = (node.widgets || [])
        .filter((widget) => TEXT_NAME_PATTERN.test(widget.name))
        .sort((a, b) => Number(a.name.slice(5)) - Number(b.name.slice(5)));
    const countWidget = (node.widgets || []).find((widget) => widget.name === "count");
    const modeWidget = (node.widgets || []).find((widget) => widget.name === "mode");
    const delimiterWidget = (node.widgets || []).find((widget) => widget.name === "delimiter");
    const existingOutputs = [...(node.outputs || [])];
    const outputTemplates = ["text_all", ...Array.from(
        { length: MAX_TEXT_INPUTS },
        (_, index) => `text_${index + 1}`,
    )].map((name) => (
        existingOutputs.find((output) => output.name === name)
        || { name, type: TEXT_INPUT_TYPE }
    ));
    const textInputTemplates = (node.inputs || [])
        .filter((input) => TEXT_NAME_PATTERN.test(input.name));

    if (
        textWidgets.length !== MAX_TEXT_INPUTS
        || !countWidget
        || !modeWidget
        || !delimiterWidget
        || textInputTemplates.length < 1
    ) return;

    node.__dynamicTextHubReady = true;
    node.__dynamicTextWidgets = textWidgets;
    node.__dynamicTextCountWidget = countWidget;
    node.__dynamicTextModeWidget = modeWidget;
    node.__dynamicTextDelimiterWidget = delimiterWidget;
    node.__dynamicTextOutputs = outputTemplates;
    node.__dynamicTextInputTemplates = new Map(
        Array.from(
            { length: MAX_TEXT_INPUTS },
            (_, index) => [`text_${index + 1}`, { type: TEXT_INPUT_TYPE }],
        ),
    );
    restoreLegacyTextInputSlots(node);
    keepLegacyTextInputSlotsSpaced(node);

    node.__applyDynamicTextMode = (mode) => {
        const normalizedMode = SUPPORTED_MODES.has(mode) ? mode : MODE_LINE_BY_LINE;
        const showDelimiter = normalizedMode === MODE_JOIN_WITH_DELIMITER;
        modeWidget.value = normalizedMode;
        setWidgetVisible(delimiterWidget, showDelimiter);
        const count = clampCount(countWidget.value);
        resizeDynamicTextHub(node, count);
        runAfterWidgetMount(() => {
            setWidgetVisible(delimiterWidget, showDelimiter);
            resizeDynamicTextHub(node, count);
        });
    };

    node.__applyDynamicTextCount = (requestedCount, disconnectRemoved = true) => {
        const count = clampCount(requestedCount);
        const oldCount = Math.max(0, (node.outputs?.length || 1) - 1);

        if (disconnectRemoved && count < oldCount) {
            for (let outputIndex = oldCount; outputIndex > count; outputIndex--) {
                node.disconnectOutput?.(outputIndex);
            }
        }

        countWidget.value = count;
        textWidgets.forEach((widget, index) => {
            const visible = index < count;
            setWidgetVisible(widget, visible, TEXTBOX_HEIGHT);
            setTextboxElementStyle(widget, visible);
        });
        syncTextInputSlots(node, count);

        // Use LiteGraph's slot methods instead of assigning node.outputs.
        // The current Vue frontend keeps a reactive slot cache that otherwise
        // can display a stale name (for example text_20 on a two-slot node).
        while (node.outputs.length > count + 1) {
            node.removeOutput(node.outputs.length - 1);
        }
        while (node.outputs.length < count + 1) {
            const template = outputTemplates[node.outputs.length];
            const { name, type, links, ...options } = template;
            node.addOutput(name, type, options);
        }
        resizeDynamicTextHub(node, count);
        // DOM textareas are attached after node creation. Re-apply their
        // dimensions once the frontend has mounted them, then resize again.
        runAfterWidgetMount(() => {
            textWidgets.forEach((widget, index) => {
                setTextboxElementStyle(widget, index < count);
            });
            resizeDynamicTextHub(node, count);
        });
    };

    const originalCountCallback = countWidget.callback;
    countWidget.callback = function (value) {
        const result = originalCountCallback?.apply(this, arguments);
        const nextValue = result ?? value;
        node.__applyDynamicTextCount(nextValue);
        return clampCount(nextValue);
    };

    const originalModeCallback = modeWidget.callback;
    modeWidget.callback = function (value) {
        const result = originalModeCallback?.apply(this, arguments);
        const nextValue = result ?? value;
        node.__applyDynamicTextMode(nextValue);
        return nextValue;
    };

    node.__applyDynamicTextCount(countWidget.value, false);
    node.__applyDynamicTextMode(modeWidget.value);
}

app.registerExtension({
    name: "easy-use-anima.DynamicTextHub",
    async beforeRegisterNodeDef(nodeType, nodeData) {
        if (nodeData.name !== NODE_NAME) return;

        const originalOnNodeCreated = nodeType.prototype.onNodeCreated;
        nodeType.prototype.onNodeCreated = function () {
            const result = originalOnNodeCreated?.apply(this, arguments);
            // The Vue frontend builds its visual slot cache immediately after
            // onNodeCreated. Trim on the next microtask so removeOutput events
            // update both LiteGraph and the rendered slot labels.
            scheduleDynamicTextHubSetup(this);
            return result;
        };

        const originalOnAdded = nodeType.prototype.onAdded;
        nodeType.prototype.onAdded = function () {
            const result = originalOnAdded?.apply(this, arguments);
            scheduleDynamicTextHubSetup(this);
            return result;
        };

        const originalOnConfigure = nodeType.prototype.onConfigure;
        nodeType.prototype.onConfigure = function (info) {
            const result = originalOnConfigure?.apply(this, arguments);
            const node = this;
            queueMicrotask(() => {
                if (!node.__dynamicTextHubReady) setupDynamicTextHub(node);
                if (!node.__dynamicTextHubReady) return;

                restoreLegacyTextInputSlots(node);

                // Preserve serialized output objects so existing links survive
                // workflow reload before the dynamic list is trimmed again.
                for (const output of node.outputs || []) {
                    const templateIndex = node.__dynamicTextOutputs.findIndex(
                        (template) => template.name === output.name,
                    );
                    if (templateIndex >= 0) node.__dynamicTextOutputs[templateIndex] = output;
                }
                node.__applyDynamicTextCount(node.__dynamicTextCountWidget.value, false);
                node.__applyDynamicTextMode(node.__dynamicTextModeWidget.value);
            });
            return result;
        };
    },
    nodeCreated(node) {
        if (node.comfyClass === NODE_NAME || node.type === NODE_NAME) {
            scheduleDynamicTextHubSetup(node);
        }
    },
});
