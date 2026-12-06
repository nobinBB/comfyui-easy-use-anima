# SPDX-License-Identifier: GPL-3.0-only
"""Standalone Impact syntax, file discovery and bounded per-loader LoRA cache."""
from __future__ import annotations

from collections import OrderedDict
import configparser
from functools import lru_cache
import logging
import os
from pathlib import Path
import threading

import folder_paths
import nodes
import yaml

from ._vendor_impact import engine
from .negative_wildcard_processor_plus import NegativeWildcardProcessorPlus

log = logging.getLogger(__name__)


def file_signature(path):
    if not path:
        return (None, None, None, None)
    path = os.path.normcase(os.path.realpath(path))
    try:
        stat = os.stat(path)
        return (path, stat.st_mtime_ns, stat.st_size, stat.st_ctime_ns)
    except OSError:
        return (path, None, None, None)


def model_file_signature(kind, name):
    return file_signature(folder_paths.get_full_path(kind, name))


def wildcard_roots(selection=""):
    base = Path(folder_paths.base_path)
    explicit = [line.strip().strip('"') for line in str(selection).splitlines() if line.strip()]
    if explicit:
        paths = [Path(os.path.expanduser(line)) for line in explicit]
        return tuple(str(p if p.is_absolute() else base / p) for p in paths)
    paths = [Path(__file__).parent / "wildcards", base / "wildcards"]
    try:
        paths.extend(Path(p) for p in folder_paths.get_folder_paths("wildcards"))
    except KeyError:
        pass
    # Read existing wildcard files/config only; never import or install Impact.
    for custom_root in folder_paths.get_folder_paths("custom_nodes"):
        pack = Path(custom_root) / "comfyui-impact-pack"
        if not pack.is_dir():
            continue
        paths.extend((pack / "wildcards", pack / "custom_wildcards"))
        config = configparser.ConfigParser()
        try:
            config.read(pack / "impact-pack.ini", encoding="utf-8")
            custom = config.get("default", "custom_wildcards", fallback="").strip().strip('\'"')
            if custom:
                p = Path(custom)
                paths.append(p if p.is_absolute() else base / p)
        except (OSError, configparser.Error, UnicodeError):
            log.warning("Unable to read existing Impact wildcard config: %s", pack)
    return tuple(dict.fromkeys(str(p) for p in paths))


def _read_text(path):
    try:
        return Path(path).read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        return Path(path).read_text(encoding="latin-1")


class WildcardLibrary:
    def __init__(self, roots):
        self.roots = roots
        self._manifest = None
        self._values = {}
        self._lock = threading.RLock()

    def snapshot(self):
        files = []
        visited = set()
        for root in self.roots:
            for directory, subdirs, names in os.walk(root, followlinks=True):
                real = os.path.normcase(os.path.realpath(directory))
                if real in visited:
                    subdirs[:] = []
                    continue
                visited.add(real)
                subdirs[:] = sorted(d for d in subdirs if d not in (".git", ".github", "__pycache__"))
                for name in sorted(names):
                    if Path(name).suffix.lower() in (".txt", ".yaml", ".yml"):
                        path = Path(directory) / name
                        files.append((str(path.relative_to(root).with_suffix("")), *file_signature(path)))
        manifest = tuple(files)
        with self._lock:
            if manifest != self._manifest:
                values = {}

                def register(key, value):
                    if isinstance(value, dict):
                        for subkey, subvalue in value.items():
                            register(f"{key}/{subkey}", subvalue)
                    elif isinstance(value, list):
                        values[engine.wildcard_normalize(str(key))] = value
                    elif isinstance(value, (str, int, float)):
                        values[engine.wildcard_normalize(str(key))] = [str(value)]

                for key, path, *_ in files:
                    try:
                        text = _read_text(path)
                        if Path(path).suffix.lower() == ".txt":
                            values[engine.wildcard_normalize(key)] = [
                                line for line in text.splitlines() if line.strip() and not line.strip().startswith("#")
                            ]
                        else:
                            data = yaml.safe_load(text)
                            if isinstance(data, dict):
                                for yaml_key, value in data.items():
                                    register(yaml_key, value)
                    except (OSError, yaml.YAMLError) as error:
                        log.warning("Skipping wildcard file %s: %s", path, error)
                self._manifest, self._values = manifest, values
            return manifest, self._values


@lru_cache(maxsize=4)
def _library(roots):
    return WildcardLibrary(roots)


def prompt_plan(positive, negative, seed, wildcard_directory=""):
    manifest, values = _library(wildcard_roots(wildcard_directory)).snapshot()
    populated = engine.expand(str(positive), seed, values)
    positive_text, negative_text = NegativeWildcardProcessorPlus().process_negative_wildcards(populated, negative)
    specs = []
    names = None
    for name, weight, clip_weight, lbw, lbw_a, lbw_b, loader in engine.extract_lora_values(positive_text):
        if Path(name).suffix not in folder_paths.supported_pt_extensions:
            name += ".safetensors"
        if os.path.isfile(name):
            resolved = name
        else:
            if names is None:
                names = folder_paths.get_filename_list("loras")
            resolved = next((candidate for candidate in names if candidate.endswith(name)), None)
        path = folder_paths.get_full_path("loras", resolved) if resolved else None
        specs.append((resolved, weight, clip_weight, lbw, lbw_a, lbw_b, loader, file_signature(path)))
        if not path:
            log.warning("LoRA not found: %s", name)
    return positive_text, negative_text, tuple(specs), manifest


def encode_breaks(clip, text):
    parts = [part.strip() for part in str(text).split("BREAK") if part.strip()] or [""]
    conditioning = None
    for part in parts:
        current = nodes.CLIPTextEncode().encode(clip, part)[0]
        conditioning = current if conditioning is None else nodes.ConditioningConcat().concat(conditioning, current)[0]
    return conditioning


class LoraCache:
    """Last applied chain plus up to 16 persistent per-file loader instances."""
    def __init__(self):
        self._loaders = OrderedDict()
        self._last_key = None
        self._last_pair = None
        self._last_base = None
        self._lora_lock = threading.RLock()

    def apply(self, model, clip, specs):
        with self._lora_lock:
            return self._apply(model, clip, specs)

    def _apply(self, model, clip, specs):
        # Strong references prevent object-id reuse, and always start from base.
        classes = tuple(id(nodes.NODE_CLASS_MAPPINGS.get(
            "LoraLoaderBlockWeight //Inspire" if spec[3] else "NunchakuFluxLoraLoader"
        )) for spec in specs)
        key = (tuple(spec[1:] for spec in specs), classes, id(nodes.LoraLoader))
        if self._last_base is not None and self._last_base[0] is model and self._last_base[1] is clip and key == self._last_key:
            return self._last_pair
        base = (model, clip)
        for name, weight, clip_weight, lbw, lbw_a, lbw_b, loader, signature in specs:
            if not name or signature[1] is None:
                continue
            if loader is not None:
                if loader != "nunchaku":
                    log.warning("Unknown LoRA LOADER=%s; skipped as in Impact", loader)
                    continue
                cls = nodes.NODE_CLASS_MAPPINGS.get("NunchakuFluxLoraLoader")
                if cls is None:
                    raise RuntimeError("LOADER=nunchaku requires its existing loader extension; nothing is auto-installed.")
                kind = "nunchaku"
            elif lbw and "LoraLoaderBlockWeight //Inspire" in nodes.NODE_CLASS_MAPPINGS:
                cls = nodes.NODE_CLASS_MAPPINGS["LoraLoaderBlockWeight //Inspire"]
                kind = "lbw"
            else:
                if lbw:
                    log.warning("LBW requested without Inspire; using ordinary LoRA weights, without auto-installation.")
                cls, kind = nodes.LoraLoader, "standard"
            cache_key = (signature, kind, id(cls))
            instance = self._loaders.pop(cache_key, None)
            if instance is None:
                # Do not retain old weights after replacement of the same file.
                for old in list(self._loaders):
                    if old[0][0] == signature[0] and old[0] != signature:
                        self._loaders.pop(old)
                instance = cls()
            self._loaders[cache_key] = instance
            while len(self._loaders) > 16:
                self._loaders.popitem(last=False)
            if kind == "standard":
                model, clip = instance.load_lora(model, clip, name, weight, clip_weight)
            elif kind == "lbw":
                model, clip, _ = instance.doit(model, clip, name, weight, clip_weight, False, 0, lbw_a, lbw_b, "", lbw)
            else:
                model = instance.load_lora(model, name, weight)[0]
        self._last_base, self._last_key, self._last_pair = base, key, (model, clip)
        return self._last_pair
