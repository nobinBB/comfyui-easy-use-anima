import importlib.util
import unittest
from pathlib import Path
from unittest import mock


class ScheduleLorasTwoTextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        module_path = Path(__file__).parents[1] / "schedule_loras_two_text.py"
        spec = importlib.util.spec_from_file_location(
            "schedule_loras_two_text_test", module_path
        )
        cls.module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(cls.module)

    def test_exposes_two_multiline_text_boxes_and_text_output(self):
        inputs = self.module.ScheduleLorasTwoText.INPUT_TYPES()["optional"]
        self.assertTrue(inputs["text_1"][1]["multiline"])
        self.assertTrue(inputs["text_2"][1]["multiline"])
        self.assertEqual(
            self.module.ScheduleLorasTwoText.RETURN_NAMES,
            ("model", "clip", "loras_text", "under_text"),
        )

    def test_combines_non_empty_boxes_with_newline(self):
        self.assertEqual(self.module._combine_text("first", "second"), "first\nsecond")
        self.assertEqual(self.module._combine_text("first", ""), "first")
        self.assertEqual(self.module._combine_text("", "second"), "second")

    def test_filters_entire_hash_lines_without_altering_other_lines(self):
        cases = (
            ("", ""),
            ("  keep\n\nlast  ", "  keep\n\nlast  "),
            ("# comment", ""),
            ("# first\n  # second\n", ""),
            ("keep\n# comment\nlast", "keep\nlast"),
            ("keep # inline comment\nlast", "last"),
            ("first\r\n# comment\r\nlast\r\n", "first\r\nlast\r\n"),
            ("first\nlast # comment", "first\n"),
        )
        for source, expected in cases:
            with self.subTest(source=source):
                self.assertEqual(self.module._filter_output_lines(source), expected)

    def test_filters_both_text_outputs_without_changing_scheduler_input(self):
        calls = []

        class FakePromptControlNode:
            def apply(self, **kwargs):
                calls.append(kwargs)
                return {"result": ("scheduled-model", "scheduled-clip")}

        upper = "# note\n<lora:style:0.8>"
        lower = "portrait\nremove this # note\nblue eyes"
        with mock.patch.object(self.module, "_get_prompt_control_node_class", return_value=FakePromptControlNode):
            result = self.module.ScheduleLorasTwoText().apply(
                unique_id="42", text_1=upper, text_2=lower
            )["result"]
        self.assertEqual(result[2], "<lora:style:0.8>")
        self.assertEqual(result[3], "portrait\nblue eyes")
        self.assertEqual(calls[0]["text"], upper + "\n" + lower)

    def test_delegates_to_prompt_control_and_returns_separate_text(self):
        calls = []

        class FakePromptControlNode:
            def apply(self, **kwargs):
                calls.append(kwargs)
                return {
                    "result": ("scheduled-model", "scheduled-clip"),
                    "expand": {"nodes": []},
                }

        with mock.patch.object(self.module, "_get_prompt_control_node_class", return_value=FakePromptControlNode):
            result = self.module.ScheduleLorasTwoText().apply(
                unique_id="42",
                model="model",
                clip="clip",
                text_1="<lora:style:0.8>",
                text_2="portrait",
            )

        self.assertEqual(calls[0]["text"], "<lora:style:0.8>\nportrait")
        self.assertEqual(
            result["result"],
            (
                "scheduled-model",
                "scheduled-clip",
                "<lora:style:0.8>",
                "portrait",
            ),
        )
        self.assertEqual(result["expand"], {"nodes": []})

    def test_under_text_is_exact_lower_box_even_when_empty(self):
        class FakePromptControlNode:
            def apply(self, **kwargs):
                return {"result": ("scheduled-model", "scheduled-clip")}

        upper = "<lora:upper:0.8>"
        with mock.patch.object(self.module, "_get_prompt_control_node_class", return_value=FakePromptControlNode):
            for lower in ("", "  lower\nprompt  ", "<lora:lower:0.5>"):
                with self.subTest(lower=lower):
                    result = self.module.ScheduleLorasTwoText().apply(
                        unique_id="42", text_1=upper, text_2=lower
                    )["result"]
                    self.assertEqual(result[2], upper)
                    self.assertEqual(result[3], lower)
                    self.assertNotIn(upper, result[3])

    def test_registers_only_existing_plus_node(self):
        self.assertEqual(list(self.module.NODE_CLASS_MAPPINGS), ["easy animaScheduleLorasTwoText"])


if __name__ == "__main__":
    unittest.main()
