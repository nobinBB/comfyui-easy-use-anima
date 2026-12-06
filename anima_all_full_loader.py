# SPDX-License-Identifier: GPL-3.0-only
"""Anima loader with standalone Impact-style wildcard/LoRA prompt encoding."""
from __future__ import annotations

import threading

import nodes

from .anima_loader import EasyAnimaFullLoader, NO_CHECKPOINT, _resolve_size, _core_node
from .anima_wildcard_runtime import LoraCache, model_file_signature, prompt_plan, encode_breaks, engine


_BASE_NAMES = (
    "checkPoint", "model_name", "weight_dtype", "clip_name", "clip_device", "vae_name",
    "resolution", "empty_latent_width", "empty_latent_height", "batch_size",
)


def _component_key(values):
    checkpoint = values.get("checkPoint", NO_CHECKPOINT)
    use_checkpoint = bool(checkpoint and checkpoint != NO_CHECKPOINT)
    signatures = (
        model_file_signature("checkpoints", checkpoint) if use_checkpoint
        else model_file_signature("diffusion_models", values["model_name"]),
        model_file_signature("text_encoders", values["clip_name"]),
        model_file_signature("vae", values["vae_name"]),
    )
    return tuple(values.get(name) for name in _BASE_NAMES[:6]), signatures


class EasyAnimaAllFullLoader(EasyAnimaFullLoader):
    def __init__(self):
        self._base_key = None
        self._components = None
        self._settings = None
        self._loras = LoraCache()
        self._lock = threading.RLock()

    @classmethod
    def INPUT_TYPES(cls):
        inputs = super().INPUT_TYPES()
        inputs["required"].update({
            "positive": ("STRING", {"multiline": True, "default": "", "dynamicPrompts": False}),
            "negative": ("STRING", {"multiline": True, "default": "", "dynamicPrompts": False}),
            "wildcard_seed": ("INT", {"default": 0, "min": 0, "max": 0xffffffffffffffff, "control_after_generate": True}),
            "wildcard_directory": ("STRING", {"default": "", "multiline": True, "advanced": True, "tooltip": "Optional wildcard directories, one per line. Blank discovers this extension/ComfyUI wildcard folders and existing Impact wildcard folders without importing Impact."}),
        })
        return inputs

    RETURN_TYPES = (*EasyAnimaFullLoader.RETURN_TYPES, "CONDITIONING", "CONDITIONING", "STRING", "STRING")
    RETURN_NAMES = (*EasyAnimaFullLoader.RETURN_NAMES, "positive", "negative", "positive_text", "negative_text")
    FUNCTION = "load_all_anima"
    DESCRIPTION = (
        "Anima model/CLIP/VAE loader with standalone Impact wildcard syntax and LoRA caching. "
        "Moves <!text!> from expanded positive to negative, encodes both with the LoRA-applied CLIP, "
        "and returns CONDITIONING/expanded STRING outputs plus a complete pipe. Impact Pack is not required."
    )

    @classmethod
    def IS_CHANGED(cls, positive="", negative="", wildcard_seed=0, wildcard_directory="", **kwargs):
        _, _, specs, manifest = prompt_plan(positive, negative, wildcard_seed, wildcard_directory)
        return _component_key(kwargs), specs, manifest

    def load_all_anima(self, positive="", negative="", wildcard_seed=0, wildcard_directory="", **kwargs):
        with self._lock:
            return self._load(positive, negative, wildcard_seed, wildcard_directory, kwargs)

    def _load(self, positive, negative, wildcard_seed, wildcard_directory, kwargs):
        values = {name: kwargs[name] for name in _BASE_NAMES if name in kwargs}
        values.setdefault("checkPoint", NO_CHECKPOINT)
        key = _component_key(values)
        if key != self._base_key:
            loaded = super().load_anima(**values)
            self._components = (*loaded[1:4], *loaded[5:])
            self._settings = dict(loaded[0]["loader_settings"])
            self._base_key = key
            latent = loaded[4]
        else:
            width, height = _resolve_size(values["resolution"], values["empty_latent_width"], values["empty_latent_height"])
            latent = _core_node("EmptyLatentImage").generate(width, height, values["batch_size"])[0]
        base_model, vae, base_clip, *names = self._components
        positive_text, negative_text, specs, _ = prompt_plan(positive, negative, wildcard_seed, wildcard_directory)
        model, clip = self._loras.apply(base_model, base_clip, specs)
        positive_cond = encode_breaks(clip, engine.remove_lora_tags(positive_text))
        negative_cond = nodes.CLIPTextEncode().encode(clip, negative_text)[0]
        width, height = _resolve_size(values["resolution"], values["empty_latent_width"], values["empty_latent_height"])
        settings = dict(self._settings)
        settings.update({
            "resolution": values["resolution"], "empty_latent_width": width, "empty_latent_height": height,
            "batch_size": values["batch_size"], "positive": positive_text, "negative": negative_text,
            "positive_prompt": str(positive), "negative_prompt": str(negative), "wildcard_seed": wildcard_seed,
        })
        pipe = {
            "model": model, "vae": vae, "clip": clip, "samples": latent, "images": None,
            "positive": positive_cond, "negative": negative_cond, "loader_settings": settings,
        }
        return (pipe, model, vae, clip, latent, *names, positive_cond, negative_cond, positive_text, negative_text)


NODE_CLASS_MAPPINGS = {"easy animaAllFullLoader": EasyAnimaAllFullLoader}
NODE_DISPLAY_NAME_MAPPINGS = {"easy animaAllFullLoader": "EasyLoader (ALL-Full) - Anima"}
