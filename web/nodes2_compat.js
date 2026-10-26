// SPDX-License-Identifier: GPL-3.0-only

function getWidgetElement(widget) {
    return widget?.element || widget?.inputEl || widget?.input || widget?.textarea;
}

function ensureFixedHeightLayout(widget, fixedHeight) {
    // Normal COMBO/FLOAT/etc. widgets must keep ComfyUI's own layout methods.
    // A legacy widget may be adopted by the Vue store after nodeCreated; if we
    // install a wrapper before that adoption, the wrapper can capture an
    // undefined computeLayoutSize and collapse the visible widget in Nodes 2.0.
    if (fixedHeight == null || widget.__easyAnimaFixedHeightLayout) return;
    widget.__easyAnimaFixedHeightLayout = true;

    const originalComputeSize = widget.computeSize;

    widget.computeSize = function (width) {
        if (this.hidden) return [Number(width) || 0, 0];
        const originalSize = originalComputeSize?.call(this, width);
        return [Number(width) || originalSize?.[0] || 320, fixedHeight];
    };

    widget.computeLayoutSize = function () {
        const height = this.hidden ? 0 : fixedHeight;
        return {
            minHeight: height,
            maxHeight: height,
            minWidth: 0,
        };
    };

    widget.options ||= {};
    widget.options.getMinHeight = () => widget.hidden ? 0 : fixedHeight;
    widget.options.getMaxHeight = () => widget.hidden ? 0 : fixedHeight;
    widget.options.getHeight = () => widget.hidden ? 0 : fixedHeight;
}

export function setWidgetVisible(widget, visible, fixedHeight = null) {
    if (!widget) return;
    ensureFixedHeightLayout(widget, fixedHeight);

    // `hidden` is the shared visibility state used by both legacy LiteGraph
    // nodes and the Vue renderer in Nodes 2.0. Mirror it to options so the
    // state is also retained when a legacy widget is adopted by the Vue store.
    widget.hidden = !visible;
    widget.options ||= {};
    widget.options.hidden = !visible;
    widget.options.noDraw = !visible;

    // Legacy DOM widgets still expose an element. Nodes 2.0 component widgets
    // do not, so this is only a backwards-compatible visual fallback.
    const element = getWidgetElement(widget);
    if (element?.style) element.style.display = visible ? "" : "none";
}

export function resizeNode(node, minimumWidth, fallbackHeight) {
    const computed = node.computeSize?.() || [minimumWidth, fallbackHeight];
    const currentWidth = Number(node.size?.[0]) || minimumWidth;
    const nextHeight = Number(computed?.[1]) || fallbackHeight;
    node.setSize?.([Math.max(minimumWidth, currentWidth, computed[0] || 0), nextHeight]);

    // In Nodes 2.0 widget sockets are DOM elements, while links are still
    // drawn on the canvas. Re-arrange after changing widget visibility so
    // input.pos is updated to the DOM socket location before links redraw.
    // Without this, the visible green socket and the white link endpoint are
    // separated by half a slot row (most obvious at high canvas zoom).
    node._widgetSlotsDirty = true;
    node.arrange?.();
    node.updateConnectionsPos?.();
    node.setDirtyCanvas?.(true, true);
    node.graph?.setDirtyCanvas?.(true, true);
}

export function runAfterWidgetMount(callback) {
    queueMicrotask(callback);
    if (typeof requestAnimationFrame === "function") {
        requestAnimationFrame(callback);
    } else {
        setTimeout(callback, 0);
    }
}
