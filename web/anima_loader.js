// SPDX-License-Identifier: GPL-3.0-only

import { app } from "../../../scripts/app.js";
import {
    installSharedWidgetValueCompatibility,
    installWidgetValueCompatibility,
    resizeNode,
    scheduleCompatibleNodeWidgetSync,
    setCompatibleWidgetValue,
    setWidgetVisible,
} from "./nodes2_compat.js?sampler-shared-state=8";

const NODE_NAME = "easy animaLoaderV2";
const ALL_FULL_NODE_NAME = "easy animaAllFullLoader";
const ALL_NODE_NAMES = new Set([
    "easy animaLoaderV2",
    "easy animaAllFullLoader",
    "easy animaPromptSaver",
    "easy animaFullKSampler",
    "easy animaDynamicTextHub",
    "easy animaLatentUpscaleWithVAEBy",
    "easy animaScheduleLorasTwoText",
    "easy animaNegativeWildcardProcessorPlus",
    "TornEdgeLines",
]);
const NO_CHECKPOINT = "None (use separate model / CLIP / VAE)";
const CUSTOM_RESOLUTION = "width x height (custom)";
const WIDGET_LAYOUT_VERSION = 1;
const SEPARATE_COMPONENT_WIDGETS = [
    "model_name",
    "weight_dtype",
    "clip_name",
    "clip_device",
    "vae_name",
];

function applyCheckpointVisibility(node) {
    const checkPointWidget = node.widgets?.find((widget) => widget.name === "checkPoint");
    if (!checkPointWidget) return;

    const useCheckpoint = Boolean(
        checkPointWidget.value && checkPointWidget.value !== NO_CHECKPOINT,
    );
    for (const name of SEPARATE_COMPONENT_WIDGETS) {
        const widget = node.widgets?.find((candidate) => candidate.name === name);
        setWidgetVisible(widget, !useCheckpoint);
    }
    resizeNode(node, 360, 240);
}

function applyResolutionVisibility(node) {
    const resolutionWidget = node.widgets?.find((widget) => widget.name === "resolution");
    if (!resolutionWidget) return;

    const useCustomSize = resolutionWidget.value === CUSTOM_RESOLUTION;
    for (const name of ["empty_latent_width", "empty_latent_height"]) {
        const widget = node.widgets?.find((candidate) => candidate.name === name);
        setWidgetVisible(widget, useCustomSize);
    }
    resizeNode(node, 360, 240);
}

function applyLoaderVisibility(node) {
    applyCheckpointVisibility(node);
    applyResolutionVisibility(node);
}

function installLoaderValueCallbacks(node) {
    const valueNames = new Set([
        "checkPoint", "resolution", "empty_latent_width",
        "empty_latent_height", "batch_size",
    ]);
    for (const widget of node.widgets || []) {
        if (!valueNames.has(widget.name) || widget.__easyAnimaLoaderValueCallback) continue;
        widget.__easyAnimaLoaderValueCallback = true;
        const name = widget.name;
        const originalCallback = widget.callback;
        widget.callback = function (value) {
            if (node.__easyAnimaLoaderApplyingValue) return;
            node.__easyAnimaLoaderApplyingValue = true;
            try {
                const result = originalCallback?.apply(this, arguments);
                const source = this?.name === name ? this : widget;
                setCompatibleWidgetValue(node, name, value, source);
                queueMicrotask(() => applyLoaderVisibility(node));
                return result;
            } finally {
                node.__easyAnimaLoaderApplyingValue = false;
            }
        };
    }
}

function migrateWidgetValues(info) {
    if (!info || !Array.isArray(info.widgets_values)) return;
    const version = Number(info.properties?.easyAnimaLoaderWidgetLayoutVersion || 0);
    if (version >= WIDGET_LAYOUT_VERSION) return;

    const oldValues = [...info.widgets_values];
    if (oldValues.length === 9) {
        // Layout before full-checkpoint support.
        info.widgets_values = [NO_CHECKPOINT, ...oldValues];
    } else if (oldValues.length >= 10) {
        // Previous layout placed the checkpoint selector after batch_size.
        info.widgets_values = [oldValues[9], ...oldValues.slice(0, 9), ...oldValues.slice(10)];
    }

    info.properties ||= {};
    info.properties.easyAnimaLoaderWidgetLayoutVersion = WIDGET_LAYOUT_VERSION;
}

function installLoaderUi(node) {
    if (node.__easyAnimaLoaderUiInstalled) return;
    node.__easyAnimaLoaderUiInstalled = true;

    // Classic mode emits onWidgetChanged. Nodes 2.0's normal update path
    // instead calls widget.callback, so installLoaderValueCallbacks handles
    // that path as well, including a separate concrete renderer widget.
    const originalOnWidgetChanged = node.onWidgetChanged;
    node.onWidgetChanged = function (name) {
        const result = originalOnWidgetChanged?.apply(this, arguments);
        if (name === "resolution" || name === "checkPoint") {
            queueMicrotask(() => applyLoaderVisibility(this));
        }
        return result;
    };

    const originalConfigure = node.configure;
    node.configure = function (info) {
        if (this.comfyClass === NODE_NAME || this.type === NODE_NAME) migrateWidgetValues(info);
        const result = originalConfigure?.apply(this, arguments);
        installLoaderValueCallbacks(this);
        this.properties ||= {};
        this.properties.easyAnimaLoaderWidgetLayoutVersion = WIDGET_LAYOUT_VERSION;
        queueMicrotask(() => applyLoaderVisibility(this));
        setTimeout(() => applyLoaderVisibility(this), 50);
        return result;
    };

    node.properties ||= {};
    node.properties.easyAnimaLoaderWidgetLayoutVersion = WIDGET_LAYOUT_VERSION;

    installLoaderValueCallbacks(node);

    queueMicrotask(() => applyLoaderVisibility(node));
    setTimeout(() => applyLoaderVisibility(node), 50);
    setTimeout(() => applyLoaderVisibility(node), 250);
}

app.registerExtension({
    name: "easy-use-anima.AnimaLoader",
    nodeCreated(node) {
        if (node.comfyClass === NODE_NAME || node.type === NODE_NAME
            || node.comfyClass === ALL_FULL_NODE_NAME || node.type === ALL_FULL_NODE_NAME) {
            installLoaderUi(node);
        }
    },
});

function isEasyAnimaNode(node) {
    return ALL_NODE_NAMES.has(node?.comfyClass) || ALL_NODE_NAMES.has(node?.type);
}

function visitGraphNodes(graph, callback, visited = new Set()) {
    if (!graph || visited.has(graph)) return;
    visited.add(graph);

    const nodes = graph._nodes || graph.nodes || [];
    for (const node of nodes) {
        callback(node);
        visitGraphNodes(node.subgraph, callback, visited);
    }
}

function syncAllEasyAnimaNodes() {
    const graph = app.rootGraphOrUndefined || app.canvas?.graph || app.graph;
    visitGraphNodes(graph, (node) => {
        if (!isEasyAnimaNode(node)) return;
        if (node.comfyClass === "easy animaFullKSampler" || node.type === "easy animaFullKSampler"
            || node.comfyClass === ALL_FULL_NODE_NAME || node.type === ALL_FULL_NODE_NAME) {
            installSharedWidgetValueCompatibility(node);
        }
        installWidgetValueCompatibility(node);
        scheduleCompatibleNodeWidgetSync(node);
    });
}

function scheduleAllEasyAnimaNodesSync() {
    queueMicrotask(syncAllEasyAnimaNodes);
    if (typeof requestAnimationFrame === "function") {
        requestAnimationFrame(syncAllEasyAnimaNodes);
    }
    setTimeout(syncAllEasyAnimaNodes, 50);
    setTimeout(syncAllEasyAnimaNodes, 250);
}

function installRendererToggleHook() {
    const setting = app.ui?.settings?.settingsLookup?.["Comfy.VueNodes.Enabled"];
    if (!setting || setting.__easyAnimaRendererHook) return Boolean(setting);

    setting.__easyAnimaRendererHook = true;
    const originalOnChange = setting.onChange;
    setting.onChange = function () {
        const result = originalOnChange?.apply(this, arguments);
        scheduleAllEasyAnimaNodesSync();
        return result;
    };
    return true;
}

// Keep renderer widget references in sync without caching input values or
// replacing ComfyUI's native serialization.
app.registerExtension({
    name: "easy-use-anima.AllNodesCompatibility",
    loadedGraphNode(node) {
        if (node.comfyClass !== "easy animaScheduleLorasTwoText"
            && node.type !== "easy animaScheduleLorasTwoText") return;
        // Existing workflows serialize the old slot name. Rename in place
        // without moving the slot or disconnecting its existing links.
        const output = node.outputs?.[3];
        if (output?.name === "text") {
            output.name = "under_text";
            if (output.label === "text") output.label = "under_text";
        }
    },
    setup() {
        if (!installRendererToggleHook()) {
            setTimeout(installRendererToggleHook, 0);
            setTimeout(installRendererToggleHook, 250);
        }
        scheduleAllEasyAnimaNodesSync();
    },
    nodeCreated(node) {
        if (!isEasyAnimaNode(node)) return;
        if (node.comfyClass === "easy animaFullKSampler" || node.type === "easy animaFullKSampler"
            || node.comfyClass === ALL_FULL_NODE_NAME || node.type === ALL_FULL_NODE_NAME) {
            installSharedWidgetValueCompatibility(node);
        }
        installWidgetValueCompatibility(node);
        scheduleCompatibleNodeWidgetSync(node);
    },
});
