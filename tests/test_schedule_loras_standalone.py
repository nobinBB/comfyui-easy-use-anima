"""CPU parser/expansion tests using ComfyUI's real GraphBuilder, no external nodes.

Set EASY_ANIMA_COMFY_ROOT to the ComfyUI source directory. Optional comparison
against an installed Prompt Control source uses EASY_ANIMA_PC_REFERENCE.
No model loading, GPU work, or modification of the external extension occurs.
"""
import builtins
import importlib
import os
from pathlib import Path
import sys
import types
import unittest
from unittest import mock


class StandaloneScheduleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).parents[1]
        comfy_root = Path(os.environ.get("EASY_ANIMA_COMFY_ROOT", root.parents[1]))
        if not (comfy_root / "comfy_execution" / "graph_utils.py").exists():
            raise unittest.SkipTest("ComfyUI source required; set EASY_ANIMA_COMFY_ROOT")
        cls.path_patch = mock.patch.object(sys, "path", [str(comfy_root), *sys.path])
        cls.path_patch.start()
        cls.addClassCleanup(cls.path_patch.stop)
        package = types.ModuleType("_easy_anima_standalone_test")
        package.__path__ = [str(root)]
        sys.modules[package.__name__] = package
        # A broken external installation must not be imported or consulted.
        cls.node_patch = mock.patch.dict(sys.modules, {
            "nodes": types.SimpleNamespace(NODE_CLASS_MAPPINGS={}),
            "folder_paths": types.SimpleNamespace(get_filename_list=lambda _: []),
        })
        cls.node_patch.start()
        cls.addClassCleanup(cls.node_patch.stop)
        cls.wrapper = importlib.import_module(package.__name__ + ".schedule_loras_two_text")
        cls.scheduler = cls.wrapper._get_prompt_control_node_class()
        cls.internal = importlib.import_module(package.__name__ + "._vendor_prompt_control.lora_schedule")
        cls.utils = importlib.import_module(package.__name__ + "._vendor_prompt_control.utils")
        from comfy_execution.graph_utils import GraphBuilder, ExecutionBlocker
        cls.GraphBuilder = GraphBuilder
        cls.ExecutionBlocker = ExecutionBlocker
        cls.filenames = ["styles/test.safetensors", "other.safetensors"]

    def build(self, text, lower="", **kwargs):
        self.GraphBuilder.set_default_prefix("test", 0, 0)
        with mock.patch.object(self.utils, "get_filename_list", return_value=self.filenames):
            return self.wrapper.ScheduleLorasTwoText().apply(
                unique_id="test", model=["source", 0], clip=["source", 1],
                text_1=text, text_2=lower, **kwargs
            )

    def test_no_external_import_or_registration_is_used(self):
        original_import = builtins.__import__

        def reject_external(name, *args, **kwargs):
            if name == "nodes" or name == "prompt_control" or name.startswith("prompt_control."):
                raise AssertionError("External dependency attempted: " + name)
            return original_import(name, *args, **kwargs)

        with mock.patch("builtins.__import__", side_effect=reject_external):
            result = self.build("<lora:test:0.8>", "portrait")
        self.assertEqual(result["result"][2:], ("<lora:test:0.8>", "portrait"))
        self.assertEqual(len(result["expand"]), 1)
        self.assertEqual(next(iter(result["expand"].values()))["class_type"], "LoraLoader")

    def test_static_weights_order_and_filenames(self):
        result = self.build("<lora:test:0.8:0.4><lora:other:-0.5>")
        graph = list(result["expand"].values())
        self.assertEqual([n["inputs"]["lora_name"] for n in graph], self.filenames)
        self.assertEqual(graph[0]["inputs"]["strength_model"], 0.8)
        self.assertEqual(graph[0]["inputs"]["strength_clip"], 0.4)
        self.assertEqual(graph[1]["inputs"]["strength_model"], -0.5)
        self.assertEqual(graph[1]["inputs"]["model"], ["test.0.0.1", 0])

    def test_external_node_is_ignored_even_if_registered(self):
        class ForbiddenExternalNode:
            def __init__(self):
                raise AssertionError("External Prompt Control node was used")

        with mock.patch.dict(sys.modules, {
            "nodes": types.SimpleNamespace(NODE_CLASS_MAPPINGS={"PCLazyLoraLoader": ForbiddenExternalNode})
        }):
            result = self.build("<lora:test:0.8>")
        self.assertEqual(len(result["expand"]), 1)

    def test_scheduled_hooks_use_only_core_nodes(self):
        result = self.build("[<lora:test:0.5>:<lora:other:0.8>:0.5]")
        kinds = {n["class_type"] for n in result["expand"].values()}
        self.assertEqual(kinds, {"CreateHookLora", "CreateHookKeyframe", "SetHookKeyframes", "CombineHooks2", "SetClipHooks"})
        keyframes = [n["inputs"] for n in result["expand"].values() if n["class_type"] == "CreateHookKeyframe"]
        self.assertIn({"strength_mult": 0.0, "start_percent": 0.0}, keyframes)
        self.assertTrue(any(k.get("start_percent") == 0.5 for k in keyframes))

    def test_empty_missing_zero_and_repeated_execution(self):
        for text in ("", "portrait", "<lora:missing:1>", "<lora:test:0>"):
            with self.subTest(text=text):
                result = self.build(text)
                self.assertEqual(result["expand"], {})
                self.assertEqual(result["result"][:2], (["source", 0], ["source", 1]))
        self.assertEqual(self.build("<lora:test:0.8>"), self.build("<lora:test:0.8>"))

    def test_output_hash_filter_and_macros_remain_separate(self):
        result = self.build("# note\nDEF(W=0.7)<lora:test:W>", "portrait\nremove # note\nblue eyes")
        self.assertEqual(result["result"][2], "DEF(W=0.7)<lora:test:W>")
        self.assertEqual(result["result"][3], "portrait\nblue eyes")
        self.assertEqual(next(iter(result["expand"].values()))["inputs"]["strength_model"], 0.7)

    def test_missing_inputs_preserve_execution_blockers(self):
        result = self.wrapper.ScheduleLorasTwoText().apply(unique_id="text-only", text_2="hello")
        self.assertIsInstance(result["result"][0], self.ExecutionBlocker)
        self.assertIsInstance(result["result"][1], self.ExecutionBlocker)
        self.assertEqual(result["result"][2:], ("", "hello"))

    def test_matches_installed_prompt_control_reference(self):
        reference = os.environ.get("EASY_ANIMA_PC_REFERENCE")
        if not reference:
            self.skipTest("Optional local Prompt Control reference not supplied")
        package = types.ModuleType("_pc_reference_standalone_test")
        package.__path__ = [str(Path(reference) / "prompt_control")]
        with mock.patch.dict(sys.modules, {
            package.__name__: package,
            "comfy_execution.graph": types.SimpleNamespace(ExecutionBlocker=self.ExecutionBlocker),
        }):
            upstream = importlib.import_module(package.__name__ + ".nodes_lazy")
            upstream_utils = importlib.import_module(package.__name__ + ".utils")
        cases = (
            "", "portrait", "<lora:test:0.8>", "<lora:test:0.8:0.3><lora:other:-0.5>",
            "<lora:test:0>", "<lora:test:0.3><lora:test:0.5>", "<lora:missing:1>",
            "[<lora:test:0.8>:0.5]", "[<lora:test:0.8>::0.5]",
            "[<lora:test:0.8>:<lora:other:0.4>:0.5]",
            "[<lora:test:0.2>|<lora:other:0.5>:0.25]",
            "DEF(W=0.7)<lora:test:W> # comment", "<lora:styles/test.safetensors:0.8>",
        )
        for text in cases:
            with self.subTest(text=text), mock.patch.object(upstream_utils, "get_filename_list", return_value=self.filenames):
                self.GraphBuilder.set_default_prefix("test", 0, 0)
                expected = upstream.PCLazyLoraLoader().apply(
                    unique_id="test", model=["source", 0], clip=["source", 1], text=text
                )
                actual = self.build(text)
                self.assertEqual(actual["expand"], expected["expand"])
                self.assertEqual(actual["result"][:2], expected["result"])


if __name__ == "__main__":
    unittest.main()
