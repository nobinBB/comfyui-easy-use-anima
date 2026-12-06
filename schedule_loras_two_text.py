# SPDX-License-Identifier: GPL-3.0-only
"""Standalone two-text wrapper around the bundled Prompt Control scheduler."""

from __future__ import annotations

def _filter_output_lines(text: object) -> str:
    """Omit whole lines containing #; preserve all other text verbatim."""

    return "".join(line for line in str(text).splitlines(keepends=True) if "#" not in line)


def _combine_text(text_1: object, text_2: object) -> str:
    """Join non-empty text boxes without inserting an empty line."""

    values = (str(text_1), str(text_2))
    return "\n".join(value for value in values if value.strip())


def _get_prompt_control_node_class():
    """Use only the private bundled scheduler, never external node mappings."""
    from ._vendor_prompt_control.lora_schedule import PCLazyLoraLoader

    return PCLazyLoraLoader


class ScheduleLorasTwoText:
    """Schedule LoRAs from two text boxes and return each box separately."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "optional": {
                "model": ("MODEL", {"rawLink": True}),
                "clip": ("CLIP", {"rawLink": True}),
                "text_1": (
                    "STRING",
                    {"multiline": True, "default": "", "dynamicPrompts": False},
                ),
                "text_2": (
                    "STRING",
                    {"multiline": True, "default": "", "dynamicPrompts": False},
                ),
            },
            "hidden": {"unique_id": "UNIQUE_ID"},
        }

    RETURN_TYPES = ("MODEL", "CLIP", "STRING", "STRING")
    RETURN_NAMES = ("model", "clip", "loras_text", "under_text")
    OUTPUT_TOOLTIPS = (
        "Model with the LoRA schedule applied.",
        "CLIP with the LoRA schedule applied.",
        "Contents of the upper text_1 box, excluding lines containing #.",
        "Contents of the lower text_2 box only, excluding lines containing #.",
    )
    FUNCTION = "apply"
    CATEGORY = "EasyUse-Anima/Text"
    DESCRIPTION = (
        "Uses a bundled copy of PC: Schedule LoRAs; Prompt Control is not required. "
        "Both boxes are used for scheduling; loras_text returns the upper box "
        "and under_text returns only the lower box. "
        "Lines containing # are omitted from both text outputs."
    )

    def apply(self, unique_id, model=None, clip=None, text_1="", text_2=""):
        combined_text = _combine_text(text_1, text_2)
        prompt_control_node = _get_prompt_control_node_class()()
        response = prompt_control_node.apply(
            unique_id=unique_id,
            model=model,
            clip=clip,
            text=combined_text,
        )

        if not isinstance(response, dict) or "result" not in response:
            raise RuntimeError("PC: Schedule LoRAs returned an invalid response.")

        original_result = tuple(response["result"])
        if len(original_result) < 2:
            raise RuntimeError("PC: Schedule LoRAs did not return MODEL and CLIP.")

        wrapped_response = dict(response)
        wrapped_response["result"] = (
            original_result[0],
            original_result[1],
            _filter_output_lines(text_1),
            _filter_output_lines(text_2),
        )
        return wrapped_response


NODE_CLASS_MAPPINGS = {
    "easy animaScheduleLorasTwoText": ScheduleLorasTwoText,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "easy animaScheduleLorasTwoText": "PC: Schedule LoRAs Plus",
}
