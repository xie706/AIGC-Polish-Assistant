import io
import asyncio
import sys
import unittest
from pathlib import Path
from types import ModuleType

from docx import Document
from docx.enum.text import WD_COLOR_INDEX


BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

ai_service_stub = ModuleType("app.services.ai_service")
ai_service_stub.AIService = object
sys.modules.setdefault("app.services.ai_service", ai_service_stub)


import app.services.report_docx_optimizer as report_docx_optimizer

from app.services.report_docx_optimizer import (
    MODE_CUSTOM,
    MODE_EMOTION_POLISH,
    ReportDocxOptimizer,
    extract_high_risk_snippets_from_report_bytes,
    extract_positioned_page_score_items,
    validate_custom_stage_configs,
)


class FakePolishService:
    def __init__(self):
        self.calls = []

    async def polish_text(self, text, prompt, history=None, stream=False):
        self.calls.append(
            {
                "text": text,
                "prompt": prompt,
                "history": history or [],
                "stream": stream,
            }
        )
        if prompt.startswith("CUSTOM::"):
            return f"CUSTOM_OUTPUT:{prompt}"
        return f"POLISHED:{text}"


class FakeEnhanceService:
    async def enhance_text(self, text, prompt, history=None, stream=False):
        return f"ENHANCED:{text}"


class FakeEmotionService:
    def __init__(self):
        self.calls = []

    async def polish_text(self, text, prompt, history=None, stream=False):
        self.calls.append(
            {
                "text": text,
                "prompt": prompt,
                "history": history or [],
                "stream": stream,
            }
        )
        return f"EMOTION:{text}"


class FatalRewriteError(Exception):
    fatal_report_error = True


class ConcurrencyTrackingPolishService:
    def __init__(
        self,
        delays=None,
        gate_events=None,
        fail_texts=None,
        fail_exceptions=None,
        output_prefix="POLISHED",
    ):
        self.calls = []
        self.delays = delays or {}
        self.gate_events = gate_events or {}
        self.fail_texts = set(fail_texts or [])
        self.fail_exceptions = fail_exceptions or {}
        self.output_prefix = output_prefix
        self.active = 0
        self.max_active = 0
        self.started_texts = []
        self.finished_events = {}

    async def polish_text(self, text, prompt, history=None, stream=False):
        self.calls.append(
            {
                "text": text,
                "prompt": prompt,
                "history": history or [],
                "stream": stream,
            }
        )
        self.started_texts.append(text)
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        finished_event = self.finished_events.setdefault(text, asyncio.Event())

        try:
            delay = self.delays.get(text, 0.0)
            if delay:
                await asyncio.sleep(delay)

            gate_event = self.gate_events.get(text)
            if gate_event is not None:
                await gate_event.wait()

            if text in self.fail_exceptions:
                raise self.fail_exceptions[text]
            if text in self.fail_texts:
                raise RuntimeError(f"boom:{text}")

            return f"{self.output_prefix}:{text}"
        finally:
            finished_event.set()
            self.active -= 1


def build_docx_bytes(paragraphs):
    doc = Document()
    for paragraph in paragraphs:
        doc.add_paragraph(paragraph)
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def make_long_paragraph(label):
    return (
        f"Paragraph {label} contains enough stable content for report driven matching "
        f"and concurrency verification with repeated marker {label} repeated marker {label}."
    )


class ReportDocxOptimizerTests(unittest.TestCase):
    def test_de_aigc_non_colloquial_mode_is_registered(self):
        self.assertEqual(
            getattr(report_docx_optimizer, "MODE_DE_AIGC_NON_COLLOQUIAL", None),
            "de_aigc_non_colloquial",
        )
        self.assertIn(
            "de_aigc_non_colloquial",
            report_docx_optimizer.VALID_MODE_STRATEGIES,
        )

    def test_de_aigc_non_colloquial_mode_runs_emotion_then_builtin_custom_prompt_and_highlights(self):
        original_text = "这是一段用于命中报告驱动处理的中文学术文本，火灾刚露头的苗头已经比较明显，真放到实际场景里看，这个法子真用起来价值很实在。"
        source = Document()
        source.add_paragraph(original_text)
        buffer = io.BytesIO()
        source.save(buffer)

        polish_service = FakePolishService()
        emotion_service = FakeEmotionService()
        optimizer = ReportDocxOptimizer(
            polish_service=polish_service,
            enhance_service=FakeEnhanceService(),
            emotion_service=emotion_service,
            polish_prompt="polish prompt",
            enhance_prompt="enhance prompt",
            emotion_prompt="emotion prompt",
        )

        output_bytes, summary = asyncio.run(
            optimizer.process_docx_with_targets(
                docx_bytes=buffer.getvalue(),
                target_items=[{"text": original_text, "score": 93}],
                mode_strategy="de_aigc_non_colloquial",
            )
        )

        output_doc = Document(io.BytesIO(output_bytes))
        paragraph = output_doc.paragraphs[0]

        self.assertEqual(len(emotion_service.calls), 1)
        self.assertEqual(emotion_service.calls[0]["text"], original_text)
        self.assertEqual(emotion_service.calls[0]["prompt"], "emotion prompt")
        self.assertEqual(len(polish_service.calls), 1)
        self.assertEqual(polish_service.calls[0]["text"], f"EMOTION:{original_text}")
        self.assertIn("最小幅度科研化润色", polish_service.calls[0]["prompt"])
        self.assertIn("不改变原意", polish_service.calls[0]["prompt"])
        self.assertEqual(paragraph.text, f"POLISHED:EMOTION:{original_text}")
        self.assertEqual(summary["changed_count"], 1)
        self.assertEqual(summary["mode_counts"].get("de_aigc_non_colloquial"), 1)
        self.assertEqual(summary["mode_counts"].get("stage:emotion_polish"), 1)
        self.assertEqual(summary["mode_counts"].get("stage:custom"), 1)
        self.assertTrue(any(run.font.highlight_color == WD_COLOR_INDEX.YELLOW for run in paragraph.runs if run.text))

    def test_positioned_score_anchors_to_following_paragraph_on_sample_page(self):
        from pypdf import PdfReader

        sample_pdf = Path(__file__).resolve().parents[3] / "免费_PDF打印版_AIGC检测报告_[4.4].pdf"
        reader = PdfReader(str(sample_pdf))
        if reader.is_encrypted:
            reader.decrypt("")

        items = extract_positioned_page_score_items(reader.pages[11], threshold=50)

        self.assertGreaterEqual(len(items), 4)
        self.assertEqual(items[0]["score"], 70)
        self.assertIn("上述场景存在较为明显的共性特征", items[0]["snippet"])

    def test_sample_pdf_keeps_each_high_risk_score_marker(self):
        sample_pdf = Path(__file__).resolve().parents[3] / "免费_PDF打印版_AIGC检测报告_[4.4].pdf"

        result = extract_high_risk_snippets_from_report_bytes(sample_pdf.read_bytes(), threshold=50)

        self.assertEqual(len(result["all_scores"]), 200)
        self.assertEqual(len(result["high_risk_items"]), len(result["all_scores"]))

    def test_emotion_polish_mode_rewrites_and_highlights_changed_paragraph(self):
        original_text = "这是一段需要处理的原文，这段内容专门用于报告驱动检测的命中验证，长度足够，能够稳定匹配到对应段落。"
        source = Document()
        source.add_paragraph(original_text)
        buffer = io.BytesIO()
        source.save(buffer)

        emotion_service = FakeEmotionService()
        optimizer = ReportDocxOptimizer(
            polish_service=FakePolishService(),
            enhance_service=FakeEnhanceService(),
            emotion_service=emotion_service,
            polish_prompt="polish prompt",
            enhance_prompt="enhance prompt",
            emotion_prompt="emotion prompt",
        )

        output_bytes, summary = asyncio.run(
            optimizer.process_docx_with_targets(
                docx_bytes=buffer.getvalue(),
                target_items=[{"text": original_text, "score": 91}],
                mode_strategy=MODE_EMOTION_POLISH,
            )
        )

        output_doc = Document(io.BytesIO(output_bytes))
        paragraph = output_doc.paragraphs[0]

        self.assertEqual(paragraph.text, f"EMOTION:{original_text}")
        self.assertEqual(summary["changed_count"], 1)
        self.assertEqual(summary["mode_counts"], {MODE_EMOTION_POLISH: 1})
        self.assertEqual(len(emotion_service.calls), 1)
        self.assertEqual(emotion_service.calls[0]["prompt"], "emotion prompt")
        self.assertTrue(any(run.font.highlight_color == WD_COLOR_INDEX.YELLOW for run in paragraph.runs if run.text))

    def test_custom_stage_chain_uses_previous_stage_output_and_highlights_changed_paragraph(self):
        original_text = "这是一个需要串联处理的原始段落，用于验证报告驱动自定义阶段是否按顺序传递输出结果。"
        source = Document()
        source.add_paragraph(original_text)
        buffer = io.BytesIO()
        source.save(buffer)

        polish_service = FakePolishService()
        optimizer = ReportDocxOptimizer(
            polish_service=polish_service,
            enhance_service=FakeEnhanceService(),
            emotion_service=FakeEmotionService(),
            polish_prompt="polish prompt",
            enhance_prompt="enhance prompt",
            emotion_prompt="emotion prompt",
        )

        output_bytes, summary = asyncio.run(
            optimizer.process_docx_with_targets(
                docx_bytes=buffer.getvalue(),
                target_items=[{"text": original_text, "score": 88}],
                mode_strategy=MODE_CUSTOM,
                custom_stages=[
                    {"id": "stage-1", "modeType": "paper_polish", "customPrompt": ""},
                    {"id": "stage-2", "modeType": "custom", "customPrompt": "CUSTOM::before {{text}} after"},
                ],
            )
        )

        output_doc = Document(io.BytesIO(output_bytes))
        paragraph = output_doc.paragraphs[0]

        self.assertEqual(paragraph.text, "CUSTOM_OUTPUT:CUSTOM::before POLISHED:这是一个需要串联处理的原始段落，用于验证报告驱动自定义阶段是否按顺序传递输出结果。 after")
        self.assertEqual(summary["changed_count"], 1)
        self.assertEqual(summary["mode_counts"].get("custom"), 1)
        self.assertEqual(summary["mode_counts"].get("stage:paper_polish"), 1)
        self.assertEqual(summary["mode_counts"].get("stage:custom"), 1)
        self.assertEqual(polish_service.calls[0]["text"], original_text)
        self.assertEqual(polish_service.calls[1]["text"], f"POLISHED:{original_text}")
        self.assertEqual(polish_service.calls[1]["prompt"], f"CUSTOM::before POLISHED:{original_text} after")
        self.assertTrue(any(run.font.highlight_color == WD_COLOR_INDEX.YELLOW for run in paragraph.runs if run.text))

    def test_custom_stage_without_placeholder_appends_text_to_prompt(self):
        stages = validate_custom_stage_configs(
            [
                {"id": "stage-1", "modeType": "custom", "customPrompt": "CUSTOM::tail prompt"},
            ]
        )
        self.assertEqual(stages[0]["customPrompt"], "CUSTOM::tail prompt")

        polish_service = FakePolishService()
        optimizer = ReportDocxOptimizer(
            polish_service=polish_service,
            enhance_service=FakeEnhanceService(),
            emotion_service=FakeEmotionService(),
            polish_prompt="polish prompt",
            enhance_prompt="enhance prompt",
            emotion_prompt="emotion prompt",
        )

        rewritten_text, used_fallback = asyncio.run(
            optimizer._rewrite_by_stage_chain(
                "原始文本",
                stages,
            )
        )

        self.assertFalse(used_fallback)
        self.assertEqual(rewritten_text, "CUSTOM_OUTPUT:CUSTOM::tail prompt\n原始文本")
        self.assertEqual(polish_service.calls[0]["text"], "原始文本")
        self.assertEqual(polish_service.calls[0]["prompt"], "CUSTOM::tail prompt\n\n原始文本")

    def test_validate_custom_stage_configs_rejects_invalid_payloads(self):
        with self.assertRaisesRegex(ValueError, "at least one"):
            validate_custom_stage_configs([])

        with self.assertRaisesRegex(ValueError, "customPrompt"):
            validate_custom_stage_configs(
                [{"id": "stage-1", "modeType": "custom", "customPrompt": "   "}]
            )

        with self.assertRaisesRegex(ValueError, "modeType"):
            validate_custom_stage_configs(
                [{"id": "stage-1", "modeType": "unknown", "customPrompt": ""}]
            )

    def test_report_processing_runs_five_segments_concurrently_without_duplicates(self):
        paragraphs = [make_long_paragraph(index) for index in range(6)]
        optimizer = ReportDocxOptimizer(
            polish_service=ConcurrencyTrackingPolishService(
                delays={text: 0.05 for text in paragraphs}
            ),
            enhance_service=FakeEnhanceService(),
            emotion_service=FakeEmotionService(),
            polish_prompt="polish prompt",
            enhance_prompt="enhance prompt",
            emotion_prompt="emotion prompt",
        )

        output_bytes, summary = asyncio.run(
            optimizer.process_docx_with_targets(
                docx_bytes=build_docx_bytes(paragraphs),
                target_items=[{"text": text, "score": 88} for text in paragraphs],
                mode_strategy="light",
            )
        )

        output_doc = Document(io.BytesIO(output_bytes))

        self.assertEqual(summary["processed_count"], len(paragraphs))
        self.assertEqual(summary["changed_count"], len(paragraphs))
        self.assertEqual(len(optimizer.polish_service.calls), len(paragraphs))
        self.assertEqual(
            sorted(call["text"] for call in optimizer.polish_service.calls),
            sorted(paragraphs),
        )
        self.assertEqual(optimizer.polish_service.max_active, 5)
        self.assertEqual(
            [paragraph.text for paragraph in output_doc.paragraphs],
            [f"POLISHED:{text}" for text in paragraphs],
        )

    def test_fast_segment_commits_before_slow_segment_finishes(self):
        slow_text = make_long_paragraph("slow")
        fast_text = make_long_paragraph("fast")
        polish_service = ConcurrencyTrackingPolishService(
            delays={
                slow_text: 0.2,
                fast_text: 0.01,
            }
        )
        optimizer = ReportDocxOptimizer(
            polish_service=polish_service,
            enhance_service=FakeEnhanceService(),
            emotion_service=FakeEmotionService(),
            polish_prompt="polish prompt",
            enhance_prompt="enhance prompt",
            emotion_prompt="emotion prompt",
        )

        progress_observations = []

        async def progress_callback(payload):
            if payload.get("stage") != "processing":
                return
            processed = int(payload.get("processed") or 0)
            if processed <= 0:
                return
            progress_observations.append(
                (
                    processed,
                    polish_service.finished_events[slow_text].is_set(),
                )
            )

        asyncio.run(
            optimizer.process_docx_with_targets(
                docx_bytes=build_docx_bytes([slow_text, fast_text]),
                target_items=[
                    {"text": slow_text, "score": 91},
                    {"text": fast_text, "score": 89},
                ],
                mode_strategy="light",
                progress_callback=progress_callback,
            )
        )

        self.assertIn((1, False), progress_observations)

    def test_stop_request_keeps_completed_segments_and_skips_unfinished_ones(self):
        paragraphs = [make_long_paragraph(index) for index in range(6)]
        gate_events = {text: asyncio.Event() for text in paragraphs[1:5]}
        polish_service = ConcurrencyTrackingPolishService(
            delays={paragraphs[0]: 0.01},
            gate_events=gate_events,
        )
        optimizer = ReportDocxOptimizer(
            polish_service=polish_service,
            enhance_service=FakeEnhanceService(),
            emotion_service=FakeEmotionService(),
            polish_prompt="polish prompt",
            enhance_prompt="enhance prompt",
            emotion_prompt="emotion prompt",
        )

        stop_requested = {"value": False}

        async def progress_callback(payload):
            if int(payload.get("processed") or 0) == 1:
                stop_requested["value"] = True

        output_bytes, summary = asyncio.run(
            optimizer.process_docx_with_targets(
                docx_bytes=build_docx_bytes(paragraphs),
                target_items=[{"text": text, "score": 86} for text in paragraphs],
                mode_strategy="light",
                progress_callback=progress_callback,
                should_stop=lambda: stop_requested["value"],
            )
        )

        output_doc = Document(io.BytesIO(output_bytes))
        committed_texts = [paragraph.text for paragraph in output_doc.paragraphs if paragraph.text.startswith("POLISHED:")]

        self.assertTrue(summary["interrupted"])
        self.assertEqual(summary["processed_count"], 1)
        self.assertEqual(summary["changed_count"], 1)
        self.assertEqual(committed_texts, [f"POLISHED:{paragraphs[0]}"])
        self.assertNotIn(paragraphs[5], polish_service.started_texts)

    def test_fatal_worker_error_cancels_parallel_processing(self):
        paragraphs = [make_long_paragraph(index) for index in range(5)]
        gate_events = {text: asyncio.Event() for text in paragraphs[1:]}
        polish_service = ConcurrencyTrackingPolishService(
            delays={paragraphs[0]: 0.01},
            gate_events=gate_events,
            fail_exceptions={paragraphs[0]: FatalRewriteError("boom-fatal")},
        )
        optimizer = ReportDocxOptimizer(
            polish_service=polish_service,
            enhance_service=FakeEnhanceService(),
            emotion_service=FakeEmotionService(),
            polish_prompt="polish prompt",
            enhance_prompt="enhance prompt",
            emotion_prompt="emotion prompt",
        )

        with self.assertRaisesRegex(FatalRewriteError, "boom-fatal"):
            asyncio.run(
                optimizer.process_docx_with_targets(
                    docx_bytes=build_docx_bytes(paragraphs),
                    target_items=[{"text": text, "score": 83} for text in paragraphs],
                    mode_strategy="light",
                )
            )


if __name__ == "__main__":
    unittest.main()
