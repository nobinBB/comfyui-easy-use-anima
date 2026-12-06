"""CPU tests: real loader/wildcard orchestration, simulated heavyweight models."""
import ast
import builtins
import importlib
import logging
import os
from pathlib import Path
import re
import sys
import tempfile
import types
import unittest
from unittest import mock

import numpy as np


class Model:
    def __init__(self, patches=()):
        self.patches = patches
        self.model = types.SimpleNamespace(model_config=types.SimpleNamespace(unet_config={"image_model": "anima"}))


class Clip:
    def __init__(self, patches=()):
        self.patches = patches
        self.tokenizer = types.SimpleNamespace(qwen3_06b=object())


class AllFullLoaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.files = Path(cls.temp.name)
        for name in ("model.safetensors", "model2.safetensors", "clip.safetensors", "vae.safetensors", "checkpoint.safetensors", "style/face.safetensors", "other.safetensors"):
            path = cls.files / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"test-only-weight-placeholder")
        folder = types.ModuleType("folder_paths")
        folder.base_path = str(cls.files)
        folder.supported_pt_extensions = {".safetensors", ".pt"}
        cls.loras = ["style/face.safetensors", "other.safetensors"]
        folder.get_filename_list = lambda kind: cls.loras if kind == "loras" else ["vae.safetensors"] if kind == "vae" else ["clip.safetensors"] if kind == "text_encoders" else []
        folder.get_full_path = lambda kind, name: str(cls.files / name) if name else None
        folder.get_folder_paths = lambda kind: []
        cls.counts = {"model": 0, "clip": 0, "vae": 0, "checkpoint": 0, "disk": 0, "apply": 0}

        class UNETLoader:
            def load_unet(self, *args):
                cls.counts["model"] += 1
                return (Model(),)

        class CLIPLoader:
            def load_clip(self, *args, **kwargs):
                cls.counts["clip"] += 1
                return (Clip(),)

        class VAELoader:
            def load_vae(self, *args):
                cls.counts["vae"] += 1
                return (types.SimpleNamespace(latent_channels=16),)

        class CheckpointLoaderSimple:
            def load_checkpoint(self, *args):
                cls.counts["checkpoint"] += 1
                return (Model(), Clip(), types.SimpleNamespace(latent_channels=16))

        class EmptyLatentImage:
            def generate(self, width, height, batch_size):
                return ({"samples": (width, height, batch_size)},)

        class LoraLoader:
            def __init__(self):
                self.loaded_lora = None

            def load_lora(self, model, clip, name, wm, wc):
                if wm == 0 and wc == 0:
                    return model, clip
                if self.loaded_lora != name:
                    cls.counts["disk"] += 1
                    self.loaded_lora = name
                cls.counts["apply"] += 1
                patch = (name, wm, wc)
                return Model((*model.patches, patch)), Clip((*clip.patches, patch))

        class CLIPTextEncode:
            def encode(self, clip, text):
                return ([{"text": text, "clip": clip}],)

        class ConditioningConcat:
            def concat(self, first, second):
                return (first + second,)

        cls.nodes = types.ModuleType("nodes")
        cls.nodes.MAX_RESOLUTION = 16384
        cls.nodes.LoraLoader, cls.nodes.CLIPTextEncode, cls.nodes.ConditioningConcat = LoraLoader, CLIPTextEncode, ConditioningConcat
        cls.nodes.NODE_CLASS_MAPPINGS = {n.__name__: n for n in (UNETLoader, CLIPLoader, VAELoader, CheckpointLoaderSimple, EmptyLatentImage)}
        cls.patch = mock.patch.dict(sys.modules, {"nodes": cls.nodes, "folder_paths": folder})
        cls.patch.start()
        cls.addClassCleanup(cls.patch.stop)
        stage = Path(__file__).parents[1]
        installed = Path(os.environ.get("EASY_ANIMA_INSTALLED_ROOT", r"C:\ComfyUI_windows_portable\ComfyUI\custom_nodes\comfyui-easy-use-anima"))
        package = types.ModuleType("_anima_all_full_test")
        package.__path__ = [str(stage), str(installed)]
        filters = types.ModuleType(package.__name__ + ".anima_model_filter")
        filters.anima_model_names = lambda: ["model.safetensors", "model2.safetensors"]
        filters.anima_checkpoint_names = lambda: ["checkpoint.safetensors"]
        filters.anima_source_names = lambda: ["model.safetensors", "checkpoint.safetensors"]
        sys.modules[package.__name__] = package
        sys.modules[filters.__name__] = filters
        original_import = builtins.__import__

        def forbid_impact(name, *args, **kwargs):
            if name == "impact" or name.startswith("impact."):
                raise AssertionError("External Impact import attempted")
            return original_import(name, *args, **kwargs)

        with mock.patch("builtins.__import__", side_effect=forbid_impact):
            cls.module = importlib.import_module(package.__name__ + ".anima_all_full_loader")
        cls.runtime = importlib.import_module(package.__name__ + ".anima_wildcard_runtime")
        cls.engine = cls.runtime.engine

    def setUp(self):
        for name in self.counts:
            self.counts[name] = 0
        self.loader = self.module.EasyAnimaAllFullLoader()
        self.args = dict(
            model_name="model.safetensors", weight_dtype="default", clip_name="clip.safetensors", clip_device="default",
            vae_name="vae.safetensors", resolution="1024 x 1024", empty_latent_width=1024, empty_latent_height=1024,
            batch_size=1, checkPoint=self.module.NO_CHECKPOINT, positive="<lora:face:0.8> portrait", negative="bad",
            wildcard_seed=0, wildcard_directory="",
        )

    def run_loader(self, **updates):
        return self.loader.load_all_anima(**(self.args | updates))

    def test_schema_and_separate_registration(self):
        schema = self.loader.INPUT_TYPES()["required"]
        self.assertFalse(schema["positive"][1]["dynamicPrompts"])
        self.assertIn("negative", schema)
        self.assertEqual(self.loader.RETURN_NAMES[-4:], ("positive", "negative", "positive_text", "negative_text"))
        self.assertEqual(len(self.loader.RETURN_NAMES), len(self.loader.RETURN_TYPES))
        self.assertEqual(list(self.module.NODE_CLASS_MAPPINGS), ["easy animaAllFullLoader"])

    def test_model_clip_conditioning_and_pipe_are_identical(self):
        result = self.run_loader(positive="<lora:face:0.8> {red|blue} <!bad hands!> BREAK portrait", negative="low quality")
        pipe, model, vae, clip, latent = result[:5]
        positive, negative, pos_text, neg_text = result[-4:]
        for key, value in (("model", model), ("vae", vae), ("clip", clip), ("samples", latent), ("positive", positive), ("negative", negative)):
            self.assertIs(pipe[key], value)
        self.assertNotIn("<!", pos_text)
        self.assertNotIn("{", pos_text)
        self.assertEqual(neg_text, "low quality bad hands")
        self.assertTrue(all(item["clip"] is clip for item in positive + negative))
        self.assertEqual(len(positive), 2)
        self.assertNotIn("<lora:", positive[0]["text"])
        self.assertIn("<lora:face:0.8>", pos_text)
        self.assertEqual(pipe["loader_settings"]["positive"], pos_text)

    def test_same_lora_reuses_disk_and_applied_pair_with_new_prompt_or_seed(self):
        first = self.run_loader()
        second = self.run_loader(positive="<lora:face:0.8> different portrait", wildcard_seed=123)
        self.assertIs(first[1], second[1])
        self.assertIs(first[3], second[3])
        self.assertEqual(self.counts, {"model": 1, "clip": 1, "vae": 1, "checkpoint": 0, "disk": 1, "apply": 1})
        self.assertNotEqual(first[-4][0]["text"], second[-4][0]["text"])

    def test_changed_strength_order_and_base_never_stack_previous_patches(self):
        self.run_loader()
        changed = self.run_loader(positive="<lora:face:0.2:0.3> portrait")
        self.assertEqual(changed[1].patches, (("style/face.safetensors", 0.2, 0.3),))
        self.assertEqual(self.counts["disk"], 1)
        self.assertEqual(self.counts["apply"], 2)
        result = self.run_loader(positive="<lora:other:0.5><lora:face:0.8>")
        self.assertEqual([p[0] for p in result[1].patches], ["other.safetensors", "style/face.safetensors"])
        result = self.run_loader(model_name="model2.safetensors")
        self.assertEqual(len(result[1].patches), 1)
        self.assertEqual(self.counts["model"], 2)

    def test_file_replacement_invalidates_cache_and_is_changed(self):
        before = self.module.EasyAnimaAllFullLoader.IS_CHANGED(**self.args)
        first = self.run_loader()
        path = self.files / "style/face.safetensors"
        path.write_bytes(path.read_bytes() + b"new")
        after = self.module.EasyAnimaAllFullLoader.IS_CHANGED(**self.args)
        second = self.run_loader()
        self.assertNotEqual(before, after)
        self.assertIsNot(first[1], second[1])
        self.assertEqual(self.counts["disk"], 2)

    def test_resize_and_batch_preserve_base_models(self):
        self.run_loader()
        result = self.run_loader(resolution="width x height (custom)", empty_latent_width=768, empty_latent_height=1280, batch_size=2)
        self.assertEqual(result[4]["samples"], (768, 1280, 2))
        self.assertEqual(result[0]["loader_settings"]["empty_latent_width"], 768)
        self.assertEqual(self.counts["model"], 1)
        self.assertEqual(self.counts["apply"], 1)

    def test_checkpoint_and_empty_prompts(self):
        result = self.run_loader(checkPoint="checkpoint.safetensors", positive="", negative="")
        self.assertEqual(self.counts["checkpoint"], 1)
        self.assertEqual(result[6], "Baked VAE")
        self.assertEqual(result[-2:], ("", ""))
        self.assertEqual(result[-4][0]["text"], "")
        self.assertEqual(result[0]["loader_settings"]["source_mode"], "checkpoint")

    def test_negative_blocks_from_wildcards_move_before_lora_loading(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "test.txt").write_text("portrait <!bad hands!> <!<lora:other:1>!>", encoding="utf-8")
            result = self.run_loader(positive="__test__", negative="bad", wildcard_directory=directory)
        self.assertNotIn("<!", result[-2])
        self.assertIn("bad hands", result[-1])
        self.assertIn("<lora:other:1>", result[-1])
        self.assertEqual(self.counts["apply"], 0)

    def test_yaml_txt_and_file_edits_are_seeded_and_invalidated(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "colors.txt").write_text("# skip\nred\nblue", encoding="utf-8")
            yaml = Path(directory, "data.yaml")
            yaml.write_text("poses:\n  close:\n    - portrait\n    - close up\n", encoding="utf-8")
            args = self.args | dict(positive="__colors__ __poses/close__", wildcard_directory=directory)
            first = self.loader.load_all_anima(**args)
            again = self.loader.load_all_anima(**args)
            self.assertEqual(first[-2], again[-2])
            self.assertNotIn("__", first[-2])
            before = self.loader.IS_CHANGED(**args)
            yaml.write_text("poses:\n  close: landscape\n", encoding="utf-8")
            self.assertNotEqual(before, self.loader.IS_CHANGED(**args))
            self.assertIn("landscape", self.loader.load_all_anima(**args)[-2])

    def test_impact_syntax_matches_copied_source(self):
        reference = os.environ.get("EASY_ANIMA_IMPACT_REFERENCE")
        if not reference:
            self.skipTest("Optional local Impact source not supplied")
        source = Path(reference).read_text(encoding="utf-8-sig")
        tree = ast.parse(source)
        copied = ast.parse(Path(self.engine.__file__).read_text(encoding="utf-8"))
        copied_functions = {n.name: n for n in copied.body if isinstance(n, ast.FunctionDef)}
        names = ("process", "process_comment_out", "is_numeric_string", "safe_float", "extract_lora_values", "remove_lora_tags", "wildcard_normalize")
        reference_scope = dict(np=np, re=re, logging=logging, _on_demand_mode=False, available_wildcards={})
        values = {"colors": ["red", "blue"], "poses/close": ["portrait", "close up"]}
        reference_scope["get_wildcard_dict"] = lambda: values
        reference_scope["get_wildcard_value"] = lambda key: values.get(key)
        reference_scope["RE_WildCardQuantifier"] = self.engine.RE_WildCardQuantifier
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name in names:
                self.assertEqual(ast.dump(node), ast.dump(copied_functions[node.name]))
                exec(compile(ast.Module(body=[node], type_ignores=[]), "<impact-reference>", "exec"), reference_scope)
        cases = ("{red|blue}", "__colors__", "__poses/*__", "{2$$, $$a|b|c}", "{2::red|1::blue}", "{x|{y|z}}", "2#__colors__", "<lora:face:0.8> __colors__ <!bad!>")
        for seed in (0, 1, 42):
            for text in cases:
                with self.subTest(seed=seed, text=text):
                    self.assertEqual(self.engine.expand(text, seed, values), reference_scope["process"](text, seed))

    def test_cache_with_actual_comfy_lora_loader_method(self):
        core = Path(os.environ.get("EASY_ANIMA_COMFY_ROOT", r"C:\ComfyUI_windows_portable\ComfyUI")) / "nodes.py"
        if not core.exists():
            self.skipTest("ComfyUI source not available")
        tree = ast.parse(core.read_text(encoding="utf-8"))
        node = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "LoraLoader")
        reads = []
        patches = []

        def read_file(path, **kwargs):
            reads.append(path)
            return Path(path).read_bytes(), {}

        def apply_weights(model, clip, weights, wm, wc, **kwargs):
            patches.append((wm, wc))
            return Model((("native", wm, wc),)), Clip((("native", wm, wc),))

        scope = {
            "folder_paths": types.SimpleNamespace(get_full_path_or_raise=lambda kind, name: str(self.files / name)),
            "comfy": types.SimpleNamespace(utils=types.SimpleNamespace(load_torch_file=read_file), sd=types.SimpleNamespace(load_lora_for_models=apply_weights)),
        }
        exec(compile(ast.Module(body=[node], type_ignores=[]), "<ComfyUI-LoraLoader>", "exec"), scope)
        with mock.patch.object(self.nodes, "LoraLoader", scope["LoraLoader"]):
            first = self.run_loader()
            self.assertIs(self.run_loader(positive="<lora:face:0.8> changed")[1], first[1])
            self.run_loader(positive="<lora:face:0.2>")
            self.assertEqual(len(reads), 1, "actual core cache must not reread weights after a strength change")
            path = self.files / "style/face.safetensors"
            path.write_bytes(path.read_bytes() + b"changed-native")
            self.run_loader(positive="<lora:face:0.2>")
        self.assertEqual(len(reads), 2)
        self.assertEqual(patches, [(0.8, 0.8), (0.2, 0.2), (0.2, 0.2)])


if __name__ == "__main__":
    unittest.main()
