# SPDX-License-Identifier: GPL-3.0-only
# Adapted from asagi4/comfyui-prompt-control 2.1.2 nodes_lazy.py on 2026-12-04.
# LoRA-only subset; see NOTICE for upstream, source hashes and modifications.
import json
import logging

from comfy_execution.graph_utils import GraphBuilder

try:
    from comfy_execution.graph_utils import ExecutionBlocker
except ImportError:
    from comfy_execution.graph import ExecutionBlocker

from .parser import parse_prompt_schedules
from .utils import consolidate_schedule, find_nonscheduled_loras

log = logging.getLogger("comfyui-prompt-control")


def create_lora_loader_nodes(graph, model, clip, loras):
    for path, info in loras.items():
        log.info("Creating LoraLoader for %s", path)
        loader = graph.node("LoraLoader")
        loader.set_input("model", model)
        loader.set_input("clip", clip)
        loader.set_input("strength_model", info["weight"])
        loader.set_input("strength_clip", info["weight_clip"])
        loader.set_input("lora_name", path)
        model = loader.out(0)
        clip = loader.out(1)
    return model, clip


def create_hook_nodes_for_lora(graph, path, info, existing_node, start_pct, end_pct):
    prev_keyframe = None
    next_keyframe = None
    if not existing_node:
        log.debug("Creating hook for %s, weight=%s, weight_clip=%s", path, info["weight"], info["weight_clip"])
        hook_node = graph.node("CreateHookLora")
        hook_node.set_input("lora_name", path)
        hook_node.set_input("strength_model", info["weight"])
        hook_node.set_input("strength_clip", info["weight_clip"])
        prev_hook_kf = None
        if start_pct > 0:
            log.debug("Creating KF (0, %s) for %s", start_pct, path)
            prev_keyframe = graph.node("CreateHookKeyframe")
            prev_keyframe.set_input("strength_mult", 0.0)
            prev_keyframe.set_input("start_percent", 0.0)
            prev_hook_kf = prev_keyframe.out(0)
    else:
        log.debug("Hook already created for %s", path)
        hook_node, prev_keyframe = existing_node
        prev_hook_kf = prev_keyframe.out(0)

    if (
        prev_keyframe
        and prev_keyframe.get_input("start_pct") == start_pct
        and prev_keyframe.get_input("strength_mult") == 0.0
    ):
        next_keyframe = prev_keyframe
        log.debug("Previous keyframe for %s starts at %s and has 0 strength, overriding", path, start_pct)
    else:
        log.debug("Creating keyframe for %s, start=%s ", path, start_pct)
        next_keyframe = graph.node("CreateHookKeyframe")
        next_keyframe.set_input("start_percent", start_pct)
        next_keyframe.set_input("prev_hook_kf", prev_hook_kf)

    next_keyframe.set_input("strength_mult", 1.0)
    prev_hook_kf = next_keyframe.out(0)
    if end_pct < 1.0:
        log.debug("Creating end keyframe for %s, start=%s", path, end_pct)
        next_keyframe = graph.node("CreateHookKeyframe")
        next_keyframe.set_input("strength_mult", 0.0)
        next_keyframe.set_input("start_percent", end_pct)
        next_keyframe.set_input("prev_hook_kf", prev_hook_kf)
    return hook_node, next_keyframe


def build_lora_schedule(graph, schedule, model, clip, apply_hooks=True):
    # This gets rid of non-existent LoRAs
    consolidated = consolidate_schedule(schedule)
    if model is not None:
        non_scheduled = find_nonscheduled_loras(consolidated)
        model, clip = create_lora_loader_nodes(graph, model, clip, non_scheduled)
    else:
        non_scheduled = {}
        model = ExecutionBlocker("No model provided to PCLazyLoRALoader or PCLazyLoRALoaderAdvanced")

    hook_nodes = {}
    start_pct = 0.0

    def key(lora, info):
        return f"{lora}-{info['weight']}-{info['weight_clip']}"

    for end_pct, loras in consolidated:
        for lora, info in loras.items():
            if non_scheduled.get(lora) == info:
                continue
            k = key(lora, info)
            existing_node = hook_nodes.get(k)
            hook_nodes[k] = create_hook_nodes_for_lora(graph, lora, info, existing_node, start_pct, end_pct)
        start_pct = end_pct

    hooks = []
    for hook, kfs in hook_nodes.values():
        n = graph.node("SetHookKeyframes")
        n.set_input("hooks", hook.out(0))
        n.set_input("hook_kf", kfs.out(0))
        hooks.append(n)

    res = None
    if len(hooks) > 0:
        res = hooks[0]
        for h in hooks[1:]:
            n = graph.node("CombineHooks2")
            n.set_input("hooks_A", res.out(0))
            n.set_input("hooks_B", h.out(0))
            res = n
        res = res.out(0)
        if clip is not None and apply_hooks:
            n = graph.node("SetClipHooks")
            n.set_input("clip", clip)
            n.set_input("hooks", res)
            n.set_input("apply_to_conds", True)
            n.set_input("schedule_clip", True)
            clip = n.out(0)

    if clip is None:
        clip = ExecutionBlocker("No clip model provided to PCLazyLoRALoader or PCLazyLoRALoaderAdvanced")
    r = graph.finalize()
    log.debug("LazyLoraLoader built graph: %s", json.dumps(r))
    return {"result": (model, clip, res), "expand": r}


class PCLazyLoraLoader:
    """Internal copy of the basic PC: Schedule LoRAs entry point."""

    def apply(self, unique_id, model=None, clip=None, text=""):
        schedule = parse_prompt_schedules(text, filters="", start=0.0, end=1.0, num_steps=0)
        result = build_lora_schedule(GraphBuilder(), schedule, model, clip, apply_hooks=True)
        result["result"] = result["result"][:2]
        return result
