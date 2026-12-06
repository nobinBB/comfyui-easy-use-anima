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

function rememberWidgetReference(node, name, widget) {
    if (!widget) return;
    node.__easyAnimaWidgetReferences ||= new Map();
    const references = node.__easyAnimaWidgetReferences.get(name) || new Set();
    references.add(widget);
    node.__easyAnimaWidgetReferences.set(name, references);
}

function rememberCurrentWidgetValues(node) {
    for (const widget of node.widgets || []) {
        rememberWidgetReference(node, widget.name, widget);
    }
}

function applyValueToWidget(widget, value, runCallback = false) {
    if (!widget || Object.is(widget.value, value)) return;
    widget.value = value;
    if (runCallback) widget.callback?.(value);
}

function bindSharedWidgetState(node, widget, restoreWidgetValue = false) {
    if (!node.__easyAnimaSharedWidgetState || !widget) return;
    // Legacy visibility handlers can replace BaseWidget.value with a closure.
    // That detaches classic reads/writes from the Nodes 2.0 store, even though
    // bindRegisteredState itself succeeds. Keep the handler's side effects,
    // but delegate the actual value to BaseWidget's native descriptor.
    let prototype = Object.getPrototypeOf(widget);
    let nativeValue;
    while (prototype && !nativeValue) {
        const descriptor = Object.getOwnPropertyDescriptor(prototype, "value");
        if (descriptor?.get && descriptor?.set) nativeValue = descriptor;
        prototype = Object.getPrototypeOf(prototype);
    }
    const ownValue = Object.getOwnPropertyDescriptor(widget, "value");
    const detached = typeof widget.bindRegisteredState === "function"
        && nativeValue && ownValue?.configurable
        && ownValue.get && ownValue.set
        && ownValue.get !== nativeValue.get
        && ownValue.get !== widget.__easyAnimaSharedValueGetter;
    const restoredValue = detached && restoreWidgetValue ? widget.value : undefined;
    // BaseWidget owns the store binding in both renderers. Rebind without
    // registering a replacement or replaying a value from an older widget.
    widget.bindRegisteredState?.(node.id);
    if (detached) {
        const get = function () { return nativeValue.get.call(this); };
        widget.__easyAnimaSharedValueGetter = get;
        Object.defineProperty(widget, "value", {
            configurable: true,
            enumerable: ownValue.enumerable,
            get,
            set(value) {
                nativeValue.set.call(this, value);
                ownValue.set.call(this, value);
            },
        });
        // Only workflow restoration makes the legacy value authoritative.
        // Renderer toggles must never replay an older closure value.
        if (restoreWidgetValue) nativeValue.set.call(widget, restoredValue);
    }
}

/** Sampler callbacks are also used directly by the Nodes 2.0 renderer. */
export function installSharedWidgetValueCompatibility(node, restoreWidgetValues = false) {
    if (!node) return;
    node.__easyAnimaSharedWidgetState = true;
    installWidgetValueCompatibility(node);
    for (const widget of node.widgets || []) {
        bindSharedWidgetState(node, widget, restoreWidgetValues);
        if (widget.__easyAnimaSharedValueCallback) continue;
        widget.__easyAnimaSharedValueCallback = true;
        const originalCallback = widget.callback;
        widget.callback = function (value) {
            if (node.__easyAnimaApplyingSharedValue) return;
            node.__easyAnimaApplyingSharedValue = true;
            try {
                const result = originalCallback?.apply(this, arguments);
                const source = this?.name === widget.name ? this : widget;
                setCompatibleWidgetValue(node, widget.name, value, source);
                return result;
            } finally {
                node.__easyAnimaApplyingSharedValue = false;
            }
        };
    }
}

// Nodes 2.0 invokes widget.callback without onWidgetChanged. Callers that
// depend on callbacks must mirror that event value to the live node widget.
export function setCompatibleWidgetValue(node, name, value, sourceWidget) {
    const primary = node.widgets?.find((widget) => widget.name === name);
    rememberWidgetReference(node, name, primary);
    rememberWidgetReference(node, name, sourceWidget);
    for (const widget of node.__easyAnimaWidgetReferences?.get(name) || []) {
        bindSharedWidgetState(node, widget);
        applyValueToWidget(widget, value, false);
    }
}

/**
 * Mirror the current widget value to any separate renderer widget objects.
 * Never replay a cached value: classic text and number widgets can update
 * directly without emitting onWidgetChanged before workflow autosave runs.
 */
export function syncCompatibleNodeWidgets(node) {
    if (!node) return;

    for (const widget of node.widgets || []) {
        rememberWidgetReference(node, widget.name, widget);
    }

    for (const primary of node.widgets || []) {
        bindSharedWidgetState(node, primary);
        const value = primary.value;
        const references = node.__easyAnimaWidgetReferences?.get(primary.name) || [];
        for (const widget of references) {
            bindSharedWidgetState(node, widget);
            if (widget !== primary) applyValueToWidget(widget, value);
        }
    }

    node.setDirtyCanvas?.(true, true);
    node.graph?.setDirtyCanvas?.(true, true);
}

export function scheduleCompatibleNodeWidgetSync(node) {
    const apply = () => syncCompatibleNodeWidgets(node);
    queueMicrotask(apply);
    if (typeof requestAnimationFrame === "function") {
        requestAnimationFrame(apply);
    }
    setTimeout(apply, 50);
}

/**
 * Install one renderer-neutral value bridge on a node.  It does not replace
 * widget descriptors and therefore remains compatible with both classic
 * LiteGraph widgets and Nodes 2.0 BaseWidget instances.
 */
export function installWidgetValueCompatibility(node) {
    if (!node || node.__easyAnimaWidgetValueCompatibility) return;
    node.__easyAnimaWidgetValueCompatibility = true;
    rememberCurrentWidgetValues(node);

    const originalOnWidgetChanged = node.onWidgetChanged;
    node.onWidgetChanged = function (name, value, previousValue, changedWidget) {
        const primary = this.widgets?.find((widget) => widget.name === name);
        rememberWidgetReference(this, name, primary);
        rememberWidgetReference(this, name, changedWidget);

        // Nodes 2.0 can emit onWidgetChanged before its concrete widget object
        // has been updated.  The event value is therefore authoritative.  If
        // the stale widget value wins here, text is erased and numeric inputs
        // jump back to their previous value while the user is editing them.
        const hasEventValue = arguments.length >= 2;
        const canonicalValue = hasEventValue
            ? value
            : (changedWidget?.value ?? primary?.value);
        setCompatibleWidgetValue(this, name, canonicalValue, changedWidget);

        return originalOnWidgetChanged?.apply(this, [
            name,
            canonicalValue,
            previousValue,
            changedWidget || primary,
        ]);
    };

    const originalOnConfigure = node.onConfigure;
    node.onConfigure = function () {
        const result = originalOnConfigure?.apply(this, arguments);
        if (this.__easyAnimaSharedWidgetState) {
            installSharedWidgetValueCompatibility(this, true);
        }
        rememberCurrentWidgetValues(this);
        scheduleCompatibleNodeWidgetSync(this);
        return result;
    };

    // ComfyUI owns serialization (including serializeValue/getValue). Do not
    // write widget.value or positional/named workflow values during autosave.
}
