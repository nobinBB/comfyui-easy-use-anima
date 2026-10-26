// SPDX-License-Identifier: GPL-3.0-only

import { app } from "../../../scripts/app.js";
import { resizeNode, setWidgetVisible } from "./nodes2_compat.js";

const NODE_NAME = "easy animaLoaderV2";
const NO_CHECKPOINT = "None (use separate model / CLIP / VAE)";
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

    const originalConfigure = node.configure;
    node.configure = function (info) {
        migrateWidgetValues(info);
        const result = originalConfigure?.apply(this, arguments);
        this.properties ||= {};
        this.properties.easyAnimaLoaderWidgetLayoutVersion = WIDGET_LAYOUT_VERSION;
        queueMicrotask(() => applyCheckpointVisibility(this));
        setTimeout(() => applyCheckpointVisibility(this), 50);
        return result;
    };

    node.properties ||= {};
    node.properties.easyAnimaLoaderWidgetLayoutVersion = WIDGET_LAYOUT_VERSION;

    const checkPointWidget = node.widgets?.find((widget) => widget.name === "checkPoint");
    if (checkPointWidget && !checkPointWidget.__easyAnimaVisibilityCallback) {
        checkPointWidget.__easyAnimaVisibilityCallback = true;
        const originalCallback = checkPointWidget.callback;
        checkPointWidget.callback = function (value) {
            const result = originalCallback?.apply(this, arguments);
            queueMicrotask(() => applyCheckpointVisibility(node));
            return result ?? value;
        };
    }

    queueMicrotask(() => applyCheckpointVisibility(node));
    setTimeout(() => applyCheckpointVisibility(node), 50);
    setTimeout(() => applyCheckpointVisibility(node), 250);
}

app.registerExtension({
    name: "easy-use-anima.AnimaLoader",
    nodeCreated(node) {
        if (node.comfyClass === NODE_NAME || node.type === NODE_NAME) {
            installLoaderUi(node);
        }
    },
});
