import unittest
from pathlib import Path


class Nodes2FrontendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(__file__).parents[1]
        cls.compat = (cls.root / "web" / "nodes2_compat.js").read_text(
            encoding="utf-8"
        )
        cls.frontend_sources = {
            name: (cls.root / "web" / name).read_text(encoding="utf-8")
            for name in (
                "anima_loader.js",
                "dynamic_text_hub.js",
                "latent_upscale_with_vae_by.js",
            )
        }
        cls.all_nodes_compat = cls.frontend_sources["anima_loader.js"]

    def test_dynamic_frontends_share_nodes2_visibility_helper(self):
        for name, source in self.frontend_sources.items():
            with self.subTest(name=name):
                self.assertIn('from "./nodes2_compat.js', source)
                self.assertIn("setWidgetVisible", source)

    def test_visibility_uses_reactive_hidden_state(self):
        self.assertIn("widget.hidden = !visible", self.compat)
        self.assertIn("widget.options.hidden = !visible", self.compat)
        self.assertIn("widget.computeLayoutSize", self.compat)
        self.assertIn("widget.options.getMinHeight", self.compat)
        self.assertIn("widget.options.getMaxHeight", self.compat)

    def test_resize_realigns_widget_input_sockets(self):
        self.assertIn("node._widgetSlotsDirty = true", self.compat)
        self.assertIn("node.arrange?.()", self.compat)
        self.assertLess(
            self.compat.index("node.arrange?.()"),
            self.compat.index("node.updateConnectionsPos?.()"),
        )

    def test_normal_widgets_keep_comfyui_layout_methods(self):
        self.assertIn("if (fixedHeight == null", self.compat)
        self.assertIn("must keep ComfyUI's own layout methods", self.compat)
        self.assertNotIn("originalComputeLayoutSize", self.compat)

    def test_frontends_do_not_replace_widget_types(self):
        all_sources = "\n".join([self.compat, *self.frontend_sources.values()])
        self.assertNotIn('widget.type = "easy-anima-hidden"', all_sources)
        self.assertNotIn("__easyAnimaOriginalType", all_sources)

    def test_dom_access_is_only_a_legacy_fallback(self):
        self.assertIn("Legacy DOM widgets", self.compat)
        self.assertIn("element?.style", self.compat)

    def test_anima_loader_shows_custom_width_and_height(self):
        source = self.frontend_sources["anima_loader.js"]
        self.assertIn('const CUSTOM_RESOLUTION = "width x height (custom)"', source)
        self.assertIn("function applyResolutionVisibility", source)
        self.assertIn('["empty_latent_width", "empty_latent_height"]', source)
        self.assertIn("resolutionWidget.value === CUSTOM_RESOLUTION", source)
        self.assertIn("function installLoaderValueCallbacks", source)
        self.assertIn("const originalOnWidgetChanged = node.onWidgetChanged", source)
        self.assertIn("node.onWidgetChanged = function (name)", source)
        self.assertIn('name === "resolution"', source)

    def test_dynamic_text_hub_preserves_input_slot_identity(self):
        source = self.frontend_sources["dynamic_text_hub.js"]
        self.assertIn("original index", source)
        self.assertIn("node.disconnectInput?.(inputIndex)", source)
        self.assertIn("function restoreLegacyTextInputSlots", source)
        self.assertEqual(source.count("node.addInput("), 1)
        self.assertNotIn("node.removeInput(", source)

    def test_dynamic_text_hub_aligns_legacy_widget_sockets_with_links(self):
        source = self.frontend_sources["dynamic_text_hub.js"]
        self.assertIn("function alignLegacyTextInputSlots", source)
        self.assertIn("input.pos[0] = 0", source)
        self.assertIn("LEGACY_INPUT_SLOT_MIN_GAP = 24", source)
        self.assertIn("for (let index = activeInputs.length - 2; index >= 0; index--)", source)
        self.assertIn("latestAllowedY", source)
        self.assertIn("Math.min(", source)
        self.assertIn("function keepLegacyTextInputSlotsSpaced", source)
        self.assertIn("const originalArrange = node.arrange", source)
        self.assertIn("positionLegacyTextInputSlots(this, count)", source)
        self.assertIn("node._measureSlot?.(input, inputIndex, true)", source)
        self.assertIn("node.updateConnectionsPos?.()", source)

    def test_dynamic_text_hub_restores_legacy_output_templates(self):
        source = self.frontend_sources["dynamic_text_hub.js"]
        self.assertIn('const existingOutputs = [...(node.outputs || [])]', source)
        self.assertIn('existingOutputs.find((output) => output.name === name)', source)
        self.assertIn('|| { name, type: TEXT_INPUT_TYPE }', source)

    def test_all_extension_nodes_install_value_compatibility(self):
        node_names = (
            "easy animaLoaderV2",
            "easy animaPromptSaver",
            "easy animaFullKSampler",
            "easy animaDynamicTextHub",
            "easy animaLatentUpscaleWithVAEBy",
            "easy animaScheduleLorasTwoText",
            "easy animaNegativeWildcardProcessorPlus",
            "TornEdgeLines",
        )
        for node_name in node_names:
            with self.subTest(node_name=node_name):
                self.assertIn(f'"{node_name}"', self.all_nodes_compat)
        self.assertIn("installWidgetValueCompatibility(node)", self.all_nodes_compat)

    def test_renderer_toggle_resynchronizes_all_extension_nodes(self):
        self.assertIn('"Comfy.VueNodes.Enabled"', self.all_nodes_compat)
        self.assertIn("scheduleAllEasyAnimaNodesSync()", self.all_nodes_compat)
        self.assertIn("originalOnChange?.apply", self.all_nodes_compat)

    def test_value_bridge_updates_both_widget_representations(self):
        self.assertIn("function rememberWidgetReference", self.compat)
        self.assertIn("const hasEventValue = arguments.length >= 2", self.compat)
        self.assertIn("? value", self.compat)
        self.assertNotIn("applyValueToWidget(primary, value, true)", self.compat)
        self.assertIn("syncCompatibleNodeWidgets", self.compat)

    def test_value_bridge_does_not_restore_stale_input_while_editing(self):
        self.assertNotIn("__easyAnimaWidgetValues", self.compat)
        self.assertIn("const value = primary.value", self.compat)
        self.assertIn("setCompatibleWidgetValue(this, name, canonicalValue, changedWidget)", self.compat)

    def test_sampler_handles_callback_only_changes_and_native_store_binding(self):
        self.assertIn("installSharedWidgetValueCompatibility(node)", self.all_nodes_compat)
        self.assertIn("widget.bindRegisteredState?.(node.id)", self.compat)
        self.assertIn("widget.callback = function (value)", self.compat)
        self.assertIn("setCompatibleWidgetValue(node, widget.name, value, source)", self.compat)
        self.assertIn("nativeValue.set.call(this, value)", self.compat)
        self.assertIn("installSharedWidgetValueCompatibility(this, true)", self.compat)

    def test_value_bridge_leaves_native_serialization_untouched(self):
        self.assertNotIn("node.onSerialize =", self.compat)
        self.assertNotIn("info.widgets_values", self.compat)


if __name__ == "__main__":
    unittest.main()
