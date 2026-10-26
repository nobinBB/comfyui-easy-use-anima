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

    def test_dynamic_frontends_share_nodes2_visibility_helper(self):
        for name, source in self.frontend_sources.items():
            with self.subTest(name=name):
                self.assertIn('from "./nodes2_compat.js"', source)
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


if __name__ == "__main__":
    unittest.main()
