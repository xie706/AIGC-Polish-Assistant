import io
import asyncio
import os
import re
import sys
import difflib
import inspect
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from docx import Document
from docx.enum.text import WD_COLOR_INDEX

from app.services.ai_service import AIService


REPORT_SCORE_PATTERN = re.compile(r"AI\s*([0-9]{1,3})\s*%", re.IGNORECASE)
REPORT_MIN_SNIPPET_LEN = 40
REPORT_UNIT_SPLIT_PATTERN = re.compile(r"(?<=[。！？?!；;，,、：:])\s+")

MODE_AUTO = "auto"
MODE_LIGHT = "light"
MODE_BALANCED = "balanced"
MODE_AGGRESSIVE = "aggressive"
MODE_EMOTION_POLISH = "emotion_polish"
MODE_CUSTOM = "custom"
MODE_DE_AIGC_NON_COLLOQUIAL = "de_aigc_non_colloquial"
PROCESSING_MODE_PAPER_POLISH = "paper_polish"
PROCESSING_MODE_PAPER_ENHANCE = "paper_enhance"
PROCESSING_MODE_PAPER_POLISH_ENHANCE = "paper_polish_enhance"
DE_AIGC_NON_COLLOQUIAL_CUSTOM_PROMPT = """你现在要对中文学术文本做“最小幅度科研化润色”。

任务目标：
在不改变原意、不增加信息、不明显增强AI模板痕迹的前提下，把文本中明显不适合论文的口语、俗语、生活化表达、叙事化表达和不规范搭配，修改为更自然、更克制、更接近学术论文综述风格的表达。

核心要求：
1. 只改必须改的地方，尽量少改。
2. 保留原句骨架、原有信息顺序、原有叙述节奏。
3. 不要把文本整体重写成标准论文模板腔。
4. 不要主动补充观点、结论、因果关系或总结语。
5. 修改后的文本应像“人工轻度润色稿”，而不是“AI重写稿”。

重点处理对象：
- 明显口语词：弄、法子、路子、捋清楚、好不好使、有多有戏、说白了、真用起来、往前赶、往前推、铺开、卡住了等；
- 生活化评价：挺明显、很实在、不太够、没那么容易等；
- 叙事/比喻表达：刚露头的苗头、底子铺出来、往深里接到一块去等；
- 论文中不够规范的搭配。

替换原则：
- 能改词就不改短语；
- 能改短语就不改整句；
- 能局部修正就不整体重写；
- 优先用中性、常见、自然的科研表达，不要用过度正式、生硬或模板化的学术套话。

定向替换参考：
- 一路往前赶/一路往前走 → 持续发展/持续演进
- 往前推 → 持续推进/持续发展
- 往上推了一截 → 进一步提升
- 做出了进展 → 取得了进展
- 捋清楚 → 进行梳理
- 说明白了 → 进行了说明 / 得到了说明
- 验过了 → 已被检验 / 已得到验证
- 能铺开的地方不少 → 应用范围不小 / 应用范围较广
- 真往现场落 → 落地性较强 / 具有较强落地性
- 真用起来，价值很实在 → 具有较高实际应用价值
- 弄过一套 → 提出了一套 / 构建了一套
- 法子 → 方法
- 路子 → 思路 / 路径
- 揉在一起 → 结合起来 / 融合起来
- 一块儿收进来 → 集成起来 / 纳入其中
- 挺明显 → 明显 / 较为明显
- 好不好使 → 效果 / 有效性
- 有多有戏 → 潜力如何 / 潜力较大
- 没那么容易 → 比较困难 / 难度较大
- 不太够 → 依然不足 / 仍显不足
- 火灾刚露头的苗头 → 火灾早期征兆
- 底子先铺出来了 → 打下了基础 / 奠定了基础
- 说白了 → 可以认为 / 本质上
- 往深里接到一块去 → 实现深度衔接 / 进行有效衔接
- 把这一步卡住了 → 在这一环节仍存在障碍 / 这一环节仍存在问题
- 真放到实际场景里看 → 从实际应用场景来看
- 合起来看 → 综合来看
- 更具体点 → 更具体地说 / 具体而言

禁止事项：
1. 禁止大幅改写原文。
2. 禁止统一使用“综上所述、值得注意的是、由此可见、进一步而言”等模板化连接词。
3. 禁止把多个句子改成相同句式。
4. 禁止为了显得学术而堆砌抽象名词。
5. 禁止改变年份、作者、术语、引用、事实信息。
6. 禁止出现替换后搭配不自然、同词重复、语义空转或生硬拔高。

内部处理顺序：
先识别最明显的不论文表达，再做局部替换，再检查替换后的自然度；如果替换后句子更像机械生成文本，则回退并采用更轻的修改方案。

输出要求：
只输出修改后的文本，不要解释，不要标注修改处，不要附加任何说明。"""
VALID_MODE_STRATEGIES = {
    MODE_AUTO,
    MODE_LIGHT,
    MODE_BALANCED,
    MODE_AGGRESSIVE,
    MODE_EMOTION_POLISH,
    MODE_CUSTOM,
    MODE_DE_AIGC_NON_COLLOQUIAL,
}
VALID_STAGE_MODE_TYPES = {
    PROCESSING_MODE_PAPER_POLISH,
    PROCESSING_MODE_PAPER_ENHANCE,
    PROCESSING_MODE_PAPER_POLISH_ENHANCE,
    MODE_EMOTION_POLISH,
    MODE_CUSTOM,
}
REPORT_PROCESS_MAX_CONCURRENCY = 5


@dataclass(frozen=True)
class ReportRewriteWorkItem:
    work_id: str
    paragraph_index: int
    original_text: str
    report_score: Optional[int]
    match_score: float
    target_text: str
    mode: str
    stage_modes: Tuple[str, ...] = ()


@dataclass(frozen=True)
class ReportRewriteWorkResult:
    work_id: str
    rewritten_text: str
    used_fallback: bool


def compact_text_for_match(text: str) -> str:
    compact = re.sub(r"\s+", "", str(text or ""))
    compact = re.sub(r"[^\w\u4e00-\u9fff]", "", compact, flags=re.UNICODE)
    return compact.lower()


def is_similar_report_snippet(candidate_compact: str, existing_compact: str) -> bool:
    if not candidate_compact or not existing_compact:
        return False

    if candidate_compact in existing_compact or existing_compact in candidate_compact:
        shorter = min(len(candidate_compact), len(existing_compact))
        if shorter >= REPORT_MIN_SNIPPET_LEN:
            return True

    min_len = min(len(candidate_compact), len(existing_compact))
    if min_len < 80:
        return False

    matcher = difflib.SequenceMatcher(None, candidate_compact, existing_compact, autojunk=False)
    overlap = matcher.find_longest_match(0, len(candidate_compact), 0, len(existing_compact)).size
    if overlap >= 56 and overlap / float(min_len) >= 0.55:
        return True

    return matcher.ratio() >= 0.86


def is_report_metadata_line(line: str) -> bool:
    cleaned = (line or "").strip()
    if not cleaned:
        return True
    if REPORT_SCORE_PATTERN.fullmatch(cleaned):
        return True

    lower_line = cleaned.lower()
    metadata_markers = [
        "paperpass",
        "www.paperpass.com",
        "aigc",
        "id:",
        "\u62a5\u544a\u7f16\u53f7",
        "\u68c0\u6d4b\u7248\u672c",
        "\u63d0\u4ea4\u65f6\u95f4",
        "\u8bba\u6587\u9898\u76ee",
        "\u8bba\u6587\u4f5c\u8005",
    ]
    if any(marker in lower_line for marker in metadata_markers):
        return True

    if re.fullmatch(r"[\d\s./:%~-]+", cleaned):
        return True
    if len(cleaned) <= 2 and not re.search(r"[A-Za-z\u4e00-\u9fff]", cleaned):
        return True
    return False


def extract_report_paragraphs(report_text: str, deduplicate: bool = True) -> List[Dict[str, Any]]:
    paragraphs: List[Dict[str, Any]] = []
    current_lines: List[str] = []
    current_start: Optional[int] = None
    cursor = 0

    def flush_paragraph(current_end: int) -> None:
        nonlocal current_lines, current_start
        if not current_lines:
            current_start = None
            return

        paragraph_text = " ".join(current_lines).strip()
        paragraph_compact = compact_text_for_match(paragraph_text)
        if len(paragraph_compact) >= REPORT_MIN_SNIPPET_LEN and not is_report_metadata_line(paragraph_text):
            paragraphs.append(
                {
                    "text": paragraph_text,
                    "start": current_start if current_start is not None else 0,
                    "end": current_end,
                    "compact": paragraph_compact,
                }
            )

        current_lines = []
        current_start = None

    for raw_line in report_text.splitlines(keepends=True):
        line = raw_line.rstrip("\r\n")
        start = cursor
        end = cursor + len(raw_line)
        cursor = end
        stripped = line.strip()

        if not stripped:
            flush_paragraph(start)
            continue
        if is_report_metadata_line(stripped):
            flush_paragraph(start)
            continue

        if current_start is None:
            current_start = start
        current_lines.append(stripped)

        assembled = "".join(current_lines)
        if len(assembled) >= 240 and re.search(r"[銆傦紒锛?!]$", stripped):
            flush_paragraph(end)

    flush_paragraph(len(report_text))

    if not deduplicate:
        return paragraphs

    dedup: Dict[str, Dict[str, Any]] = {}
    for item in paragraphs:
        key = item["compact"]
        if key and key not in dedup:
            dedup[key] = item
    return list(dedup.values())


def extract_clean_report_text(report_text: str) -> str:
    cleaned_lines: List[str] = []
    for raw_line in report_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if is_report_metadata_line(line):
            continue
        cleaned_lines.append(line)
    return " ".join(cleaned_lines).strip()


def split_report_unit(text: str) -> List[str]:
    normalized = normalize_generated_text(text)
    if not normalized:
        return []

    comma_parts = [part.strip() for part in re.split(r"(?<=[，,、：:])\s+", normalized) if part.strip()]
    if len(comma_parts) >= 2:
        midpoint = max(1, len(comma_parts) // 2)
        left = " ".join(comma_parts[:midpoint]).strip()
        right = " ".join(comma_parts[midpoint:]).strip()
        if left and right:
            return [left, right]

    midpoint = len(normalized) // 2
    for offset in range(0, 32):
        candidates = [midpoint + offset, midpoint - offset]
        for pos in candidates:
            if pos <= 0 or pos >= len(normalized):
                continue
            if normalized[pos] not in "，,、：:；;。！？?! ":
                continue
            left = normalized[: pos + 1].strip()
            right = normalized[pos + 1 :].strip()
            if left and right:
                return [left, right]

    left = normalized[:midpoint].strip()
    right = normalized[midpoint:].strip()
    if left and right:
        return [left, right]
    return [normalized]


def extract_page_units(page_text: str) -> List[str]:
    paragraphs = extract_report_paragraphs(page_text, deduplicate=False)
    units: List[str] = []

    for paragraph in paragraphs:
        text = normalize_generated_text(paragraph.get("text", ""))
        if not text:
            continue
        parts = [part.strip() for part in REPORT_UNIT_SPLIT_PATTERN.split(text) if part.strip()]
        if not parts:
            parts = [text]
        for part in parts:
            compact = compact_text_for_match(part)
            if len(compact) >= 10:
                units.append(part)

    if units:
        return units

    fallback_text = extract_clean_report_text(page_text)
    return [fallback_text] if fallback_text else []


def expand_report_units(units: List[str], target_count: int) -> List[str]:
    expanded = list(units)
    if target_count <= 0:
        return expanded

    while len(expanded) < target_count:
        split_index = -1
        split_len = 0
        for idx, unit in enumerate(expanded):
            unit_len = len(compact_text_for_match(unit))
            if unit_len > split_len and unit_len >= 24:
                split_index = idx
                split_len = unit_len

        if split_index < 0:
            break

        pieces = split_report_unit(expanded[split_index])
        if len(pieces) <= 1:
            break

        expanded = expanded[:split_index] + pieces + expanded[split_index + 1 :]

    return expanded


def group_report_units(units: List[str], group_count: int) -> List[str]:
    if group_count <= 0 or not units:
        return []

    prepared_units = expand_report_units(units, group_count)
    lengths = [max(1, len(compact_text_for_match(unit))) for unit in prepared_units]
    groups: List[str] = []
    index = 0
    remaining_total = sum(lengths)

    for group_index in range(group_count):
        groups_left = group_count - group_index
        if groups_left == 1:
            groups.append(normalize_generated_text(" ".join(prepared_units[index:])))
            break

        target_length = max(1.0, remaining_total / float(groups_left))
        current_units: List[str] = []
        current_length = 0

        while index < len(prepared_units):
            units_after_take = len(prepared_units) - (index + 1)
            groups_after = groups_left - 1
            unit_text = prepared_units[index]
            unit_length = lengths[index]

            if current_units and units_after_take >= groups_after and current_length + unit_length > target_length * 1.18:
                break

            current_units.append(unit_text)
            current_length += unit_length
            index += 1

            if current_length >= target_length * 0.82 and (len(prepared_units) - index) >= groups_after:
                break

        if not current_units and index < len(prepared_units):
            current_units.append(prepared_units[index])
            current_length += lengths[index]
            index += 1

        groups.append(normalize_generated_text(" ".join(current_units)))
        remaining_total -= current_length

    while len(groups) < group_count:
        groups.append(groups[-1] if groups else "")

    return groups[:group_count]


def extract_page_snippets(page_text: str, score_count: int) -> List[str]:
    if score_count <= 0:
        return []

    page_paragraphs = [
        normalize_generated_text(item.get("text", ""))
        for item in extract_report_paragraphs(page_text, deduplicate=False)
        if len(compact_text_for_match(item.get("text", ""))) >= 10
    ]
    if len(page_paragraphs) >= score_count:
        grouped = group_report_units(page_paragraphs, score_count)
    else:
        grouped = group_report_units(extract_page_units(page_text), score_count)

    fallback_text = extract_clean_report_text(page_text)
    if not fallback_text:
        return grouped

    snippets: List[str] = []
    for idx, snippet in enumerate(grouped):
        normalized = normalize_generated_text(snippet)
        compact = compact_text_for_match(normalized)
        if normalized and len(compact) < 20:
            context_parts: List[str] = []
            if idx > 0:
                context_parts.append(grouped[idx - 1])
            context_parts.append(normalized)
            if idx + 1 < len(grouped):
                context_parts.append(grouped[idx + 1])
            normalized = normalize_generated_text(" ".join(part for part in context_parts if part))
            compact = compact_text_for_match(normalized)

        if normalized and len(compact) >= 10:
            snippets.append(normalized)
        else:
            snippets.append(fallback_text)
    return snippets


def extract_context_snippet(report_text: str, pos: int, window_size: int = 900) -> str:
    window_start = max(0, pos - window_size)
    window_end = min(len(report_text), pos + 120)
    context = report_text[window_start:window_end]

    cleaned_lines: List[str] = []
    for raw in context.splitlines():
        line = raw.strip()
        if not line:
            continue
        if is_report_metadata_line(line):
            continue
        cleaned_lines.append(line)

    merged = " ".join(cleaned_lines).strip()
    if not merged:
        return ""
    if len(merged) > 320:
        merged = merged[-320:]
    return merged.strip()


def extract_positioned_page_lines(page) -> List[Dict[str, Any]]:
    raw_fragments: List[Tuple[int, float, str]] = []

    def visitor(text, cm, tm, font_dict, font_size):
        cleaned = str(text or "").strip()
        if not cleaned:
            return
        raw_fragments.append((int(round(float(tm[5] or 0.0))), float(tm[4] or 0.0), cleaned))

    page.extract_text(visitor_text=visitor)

    buckets: Dict[int, List[Tuple[float, str]]] = {}
    for y, x, text in raw_fragments:
        buckets.setdefault(y, []).append((x, text))

    lines: List[Dict[str, Any]] = []
    for y in sorted(buckets.keys(), reverse=True):
        items = sorted(buckets[y], key=lambda item: item[0])
        text = " ".join(part for _, part in items).strip()
        if not text:
            continue
        lines.append(
            {
                "y": float(y),
                "x": min(x for x, _ in items),
                "text": text,
            }
        )
    return lines


def extract_positioned_page_score_items(page, threshold: int = 50) -> List[Dict[str, Any]]:
    lines = extract_positioned_page_lines(page)
    score_indexes: List[Tuple[int, int]] = []
    for idx, line in enumerate(lines):
        match = REPORT_SCORE_PATTERN.search(line["text"])
        if not match:
            continue
        score = int(match.group(1))
        if score > threshold:
            score_indexes.append((idx, score))

    results: List[Dict[str, Any]] = []
    for order, (score_idx, score) in enumerate(score_indexes):
        next_score_idx = score_indexes[order + 1][0] if order + 1 < len(score_indexes) else len(lines)
        snippet_lines: List[str] = []
        previous_y: Optional[float] = None

        for idx in range(score_idx + 1, next_score_idx):
            line = lines[idx]
            text = str(line.get("text") or "").strip()
            if not text or is_report_metadata_line(text):
                continue

            compact = compact_text_for_match(text)
            if not snippet_lines:
                if len(compact) < 12:
                    continue
                if line["x"] > 160 and len(compact) < REPORT_MIN_SNIPPET_LEN:
                    continue
                snippet_lines.append(text)
                previous_y = float(line["y"])
                continue

            gap = (previous_y - float(line["y"])) if previous_y is not None else 0.0
            if gap > 30:
                break
            if line["x"] > 160 and len(compact) < REPORT_MIN_SNIPPET_LEN:
                break

            snippet_lines.append(text)
            previous_y = float(line["y"])

        snippet = normalize_generated_text(" ".join(snippet_lines))
        results.append({"score": score, "snippet": snippet})

    return results


def extract_high_risk_snippets_from_report_bytes(report_bytes: bytes, threshold: int = 50) -> Dict[str, Any]:
    try:
        from pypdf import PdfReader  # type: ignore
    except Exception:
        base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
        vendor_dir = os.path.join(base_dir, "_vendor")
        fallback_paths = [
            vendor_dir,
            os.getenv("REPORT_PDF_SITE_PACKAGES", "").strip(),
        ]
        for path in fallback_paths:
            if path and os.path.isdir(path) and path not in sys.path:
                sys.path.insert(0, path)
        try:
            from pypdf import PdfReader  # type: ignore
        except Exception as e:
            raise RuntimeError(
                "pypdf is required for report parsing. Install `pypdf` in backend environment "
                "or provide REPORT_PDF_SITE_PACKAGES."
            ) from e

    if not report_bytes:
        raise ValueError("Empty report PDF content")

    reader = PdfReader(io.BytesIO(report_bytes))
    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception as e:
            raise ValueError(f"Cannot decrypt report PDF: {e}")

    page_texts: List[str] = []
    for page in reader.pages:
        page_texts.append(page.extract_text() or "")
    report_text = "\n\n".join(page_texts).strip()
    if not report_text:
        raise ValueError("Cannot extract text from report PDF")

    all_scores: List[int] = []
    high_risk_items: List[Dict[str, Any]] = []

    for page, page_text in zip(reader.pages, page_texts):
        page_scores = [int(match.group(1)) for match in REPORT_SCORE_PATTERN.finditer(page_text or "")]
        if not page_scores:
            continue

        all_scores.extend(page_scores)
        high_risk_scores = [score for score in page_scores if score > threshold]
        if not high_risk_scores:
            continue

        positioned_items = extract_positioned_page_score_items(page, threshold=threshold)
        use_positioned_items = len(positioned_items) == len(high_risk_scores)

        page_snippets = extract_page_snippets(page_text, len(high_risk_scores))
        fallback_snippet = extract_clean_report_text(page_text)

        for idx, score in enumerate(high_risk_scores):
            if use_positioned_items:
                snippet = positioned_items[idx].get("snippet") or ""
                if len(compact_text_for_match(snippet)) < REPORT_MIN_SNIPPET_LEN:
                    snippet = page_snippets[idx] if idx < len(page_snippets) else fallback_snippet
            else:
                snippet = page_snippets[idx] if idx < len(page_snippets) else fallback_snippet

            snippet = normalize_generated_text(snippet or fallback_snippet)
            if not compact_text_for_match(snippet):
                continue
            high_risk_items.append({"score": score, "snippet": snippet})

    if not all_scores:
        raise ValueError("Cannot find AI score markers in report PDF")

    return {
        "threshold": threshold,
        "all_scores": all_scores,
        "high_risk_items": high_risk_items,
        "target_snippet_items": [
            {"text": item["snippet"], "score": item["score"]}
            for item in high_risk_items
            if item.get("snippet")
        ],
    }


def longest_common_span(a: str, b: str) -> int:
    if not a or not b:
        return 0
    matcher = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return matcher.find_longest_match(0, len(a), 0, len(b)).size


def score_target_match(target_compact: str, paragraph_compact: str) -> float:
    if not target_compact or not paragraph_compact:
        return 0.0

    if target_compact in paragraph_compact or paragraph_compact in target_compact:
        return 1.0

    probe_len = min(160, len(target_compact))
    if probe_len >= 36:
        if target_compact[:probe_len] in paragraph_compact or target_compact[-probe_len:] in paragraph_compact:
            return 0.92

    min_len = min(len(target_compact), len(paragraph_compact))
    if min_len < 40:
        return 0.0

    overlap = longest_common_span(target_compact, paragraph_compact)
    overlap_ratio = overlap / float(min_len)
    if overlap >= 48 and overlap_ratio >= 0.28:
        return min(0.9, 0.55 + overlap_ratio)

    if min_len >= 80:
        ratio = difflib.SequenceMatcher(None, target_compact, paragraph_compact, autojunk=False).ratio()
        if ratio >= 0.42 and overlap >= 36:
            return min(0.88, ratio)

    return 0.0


def resolve_mode_by_score(score: Optional[int]) -> str:
    if score is None:
        return MODE_BALANCED
    if score >= 85:
        return MODE_AGGRESSIVE
    if score >= 70:
        return MODE_BALANCED
    if score > 50:
        return MODE_LIGHT
    return MODE_BALANCED


def normalize_generated_text(text: str) -> str:
    normalized = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    normalized = re.sub(r"\n{2,}", "\n", normalized)
    return normalized.strip()


def validate_custom_stage_configs(stage_configs: Optional[List[Dict[str, Any]]]) -> List[Dict[str, str]]:
    if not isinstance(stage_configs, list) or not stage_configs:
        raise ValueError("custom stages must contain at least one stage")

    normalized_configs: List[Dict[str, str]] = []
    for index, item in enumerate(stage_configs, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"custom stage #{index} must be an object")

        mode_type = str(item.get("modeType") or item.get("mode_type") or "").strip()
        if mode_type not in VALID_STAGE_MODE_TYPES:
            raise ValueError(f"custom stage #{index} has invalid modeType")

        custom_prompt = str(item.get("customPrompt") or item.get("custom_prompt") or "")
        if mode_type == MODE_CUSTOM and not custom_prompt.strip():
            raise ValueError(f"custom stage #{index} requires customPrompt")

        normalized_configs.append(
            {
                "id": str(item.get("id") or f"stage-{index}"),
                "modeType": mode_type,
                "customPrompt": custom_prompt,
            }
        )

    return normalized_configs


def get_fixed_stage_chain(mode_strategy: str) -> Optional[List[Dict[str, str]]]:
    if mode_strategy == MODE_DE_AIGC_NON_COLLOQUIAL:
        return [
            {"id": "emotion-polish", "modeType": MODE_EMOTION_POLISH, "customPrompt": ""},
            {"id": "non-colloquial-custom", "modeType": MODE_CUSTOM, "customPrompt": DE_AIGC_NON_COLLOQUIAL_CUSTOM_PROMPT},
        ]
    return None


def apply_text_to_paragraph(paragraph, text: str) -> None:
    if not paragraph:
        return
    for run in paragraph.runs:
        run.text = ""
    if paragraph.runs:
        paragraph.runs[0].text = text
    else:
        paragraph.add_run(text)


def highlight_paragraph_in_yellow(paragraph) -> None:
    if not paragraph:
        return
    for run in paragraph.runs:
        if run.text:
            run.font.highlight_color = WD_COLOR_INDEX.YELLOW


class ReportDocxOptimizer:
    def __init__(
        self,
        polish_service: AIService,
        enhance_service: AIService,
        emotion_service: AIService,
        polish_prompt: str,
        enhance_prompt: str,
        emotion_prompt: str,
    ):
        self.polish_service = polish_service
        self.enhance_service = enhance_service
        self.emotion_service = emotion_service
        self.polish_prompt = polish_prompt
        self.enhance_prompt = enhance_prompt
        self.emotion_prompt = emotion_prompt

    @staticmethod
    async def _run_cancellable(coro, should_stop=None, poll_interval: float = 0.2):
        """Run coro and cooperatively cancel it when should_stop() is True."""
        if not should_stop:
            return await coro

        task = asyncio.create_task(coro)
        try:
            while True:
                done, _ = await asyncio.wait({task}, timeout=poll_interval)
                if done:
                    return task.result()
                if should_stop():
                    task.cancel()
                    try:
                        await task
                    except asyncio.CancelledError:
                        pass
                    raise asyncio.CancelledError("Stop requested")
        finally:
            if not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

    @staticmethod
    def _fallback_rewrite(text: str, mode: str) -> str:
        original = str(text or "")
        rewritten = original

        replacements = {
            "\u7efc\u4e0a\u6240\u8ff0": "\u7efc\u5408\u6765\u770b",
            "\u603b\u800c\u8a00\u4e4b": "\u7efc\u5408\u6765\u770b",
            "\u56e0\u6b64": "\u7531\u6b64",
            "\u6b64\u5916": "\u53e6\u5916",
            "\u503c\u5f97\u6ce8\u610f\u7684\u662f": "\u9700\u8981\u5173\u6ce8\u7684\u662f",
            "\u7814\u7a76\u8868\u660e": "\u7814\u7a76\u7ed3\u679c\u663e\u793a",
            "\u53ef\u4ee5": "\u80fd\u591f",
            "\u901a\u8fc7": "\u501f\u52a9",
            "\u5e76\u4e14": "\u540c\u65f6",
        }
        for src, dst in replacements.items():
            rewritten = rewritten.replace(src, dst)

        if mode == MODE_AGGRESSIVE:
            rewritten = rewritten.replace("\u53ef\u4ee5\u770b\u51fa", "\u53ef\u89c1")
            rewritten = rewritten.replace("\u901a\u8fc7\u5206\u6790", "\u7ed3\u5408\u5206\u6790")
        elif mode == MODE_BALANCED:
            rewritten = rewritten.replace("\u53ef\u4ee5\u770b\u51fa", "\u80fd\u591f\u770b\u51fa")

        if rewritten == original and rewritten.strip():
            lead_map = {
                MODE_LIGHT: "\u4ece\u5b9e\u8df5\u89d2\u5ea6\u6765\u770b\uff0c",
                MODE_BALANCED: "\u4ece\u7cfb\u7edf\u5c42\u9762\u6765\u770b\uff0c",
                MODE_AGGRESSIVE: "\u7ed3\u5408\u672c\u6587\u573a\u666f\u53ef\u89c1\uff0c",
            }
            lead = lead_map.get(mode, "\u7efc\u5408\u6765\u770b\uff0c")
            if not rewritten.startswith(lead):
                rewritten = f"{lead}{rewritten}"

        rewritten = normalize_generated_text(rewritten)
        return rewritten or original

    async def _rewrite_by_mode(self, text: str, mode: str, should_stop=None) -> Tuple[str, bool]:
        original = str(text or "")
        if not original.strip():
            return original, False

        try:
            if mode == MODE_EMOTION_POLISH:
                rewritten = await self._run_cancellable(
                    self.emotion_service.polish_text(original, self.emotion_prompt, history=[], stream=False),
                    should_stop=should_stop,
                )
            elif mode == MODE_LIGHT:
                rewritten = await self._run_cancellable(
                    self.polish_service.polish_text(original, self.polish_prompt, history=[], stream=False),
                    should_stop=should_stop,
                )
            elif mode == MODE_AGGRESSIVE:
                polished = await self._run_cancellable(
                    self.polish_service.polish_text(original, self.polish_prompt, history=[], stream=False),
                    should_stop=should_stop,
                )
                enhanced = await self._run_cancellable(
                    self.enhance_service.enhance_text(polished, self.enhance_prompt, history=[], stream=False),
                    should_stop=should_stop,
                )
                rewritten = await self._run_cancellable(
                    self.enhance_service.enhance_text(enhanced, self.enhance_prompt, history=[], stream=False),
                    should_stop=should_stop,
                )
            else:
                polished = await self._run_cancellable(
                    self.polish_service.polish_text(original, self.polish_prompt, history=[], stream=False),
                    should_stop=should_stop,
                )
                rewritten = await self._run_cancellable(
                    self.enhance_service.enhance_text(polished, self.enhance_prompt, history=[], stream=False),
                    should_stop=should_stop,
                )

            rewritten = normalize_generated_text(rewritten)
            if not rewritten:
                return original, False
            return rewritten, False
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            if getattr(exc, "fatal_report_error", False):
                raise
            return self._fallback_rewrite(original, mode), True

    async def _rewrite_by_processing_mode(self, text: str, mode: str, should_stop=None) -> str:
        original = str(text or "")
        if not original.strip():
            return original

        if mode == PROCESSING_MODE_PAPER_POLISH:
            return await self._run_cancellable(
                self.polish_service.polish_text(original, self.polish_prompt, history=[], stream=False),
                should_stop=should_stop,
            )

        if mode == PROCESSING_MODE_PAPER_ENHANCE:
            return await self._run_cancellable(
                self.enhance_service.enhance_text(original, self.enhance_prompt, history=[], stream=False),
                should_stop=should_stop,
            )

        if mode == PROCESSING_MODE_PAPER_POLISH_ENHANCE:
            polished = await self._run_cancellable(
                self.polish_service.polish_text(original, self.polish_prompt, history=[], stream=False),
                should_stop=should_stop,
            )
            return await self._run_cancellable(
                self.enhance_service.enhance_text(polished, self.enhance_prompt, history=[], stream=False),
                should_stop=should_stop,
            )

        if mode == MODE_EMOTION_POLISH:
            return await self._run_cancellable(
                self.emotion_service.polish_text(original, self.emotion_prompt, history=[], stream=False),
                should_stop=should_stop,
            )

        raise ValueError(f"Unsupported stage mode: {mode}")

    @staticmethod
    def _build_custom_stage_prompt(text: str, prompt: str) -> str:
        base_prompt = str(prompt or "")
        source_text = str(text or "")
        if "{{text}}" in base_prompt:
            return base_prompt.replace("{{text}}", source_text)
        if not base_prompt.strip():
            return source_text
        return f"{base_prompt}\n\n{source_text}"

    async def _apply_custom_prompt(self, text: str, prompt: str, should_stop=None) -> str:
        final_prompt = self._build_custom_stage_prompt(text, prompt)
        return await self._run_cancellable(
            self.polish_service.polish_text(str(text or ""), final_prompt, history=[], stream=False),
            should_stop=should_stop,
        )

    async def _rewrite_by_stage_chain(
        self,
        text: str,
        custom_stages: List[Dict[str, Any]],
        should_stop=None,
    ) -> Tuple[str, bool]:
        current_text = str(text or "")
        stage_configs = validate_custom_stage_configs(custom_stages)

        try:
            for stage in stage_configs:
                mode_type = stage["modeType"]
                if mode_type == MODE_CUSTOM:
                    current_text = await self._apply_custom_prompt(
                        current_text,
                        stage.get("customPrompt") or "",
                        should_stop=should_stop,
                    )
                else:
                    current_text = await self._rewrite_by_processing_mode(
                        current_text,
                        mode_type,
                        should_stop=should_stop,
                    )
                current_text = normalize_generated_text(current_text) or current_text
            return current_text, False
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            if getattr(exc, "fatal_report_error", False):
                raise
            return self._fallback_rewrite(current_text, MODE_BALANCED), True

    @staticmethod
    async def _transition_work_state(
        work_states: Dict[str, str],
        work_id: str,
        expected_state: str,
        new_state: str,
        state_lock: asyncio.Lock,
    ) -> bool:
        async with state_lock:
            if work_states.get(work_id) != expected_state:
                return False
            work_states[work_id] = new_state
            return True

    def _build_rewrite_work_items(
        self,
        matched_items: List[Dict[str, Any]],
        paragraphs: List[Any],
        mode_strategy: str,
        custom_stages: Optional[List[Dict[str, Any]]] = None,
    ) -> List[ReportRewriteWorkItem]:
        stage_chain = custom_stages if mode_strategy == MODE_CUSTOM else get_fixed_stage_chain(mode_strategy)
        stage_modes = tuple(stage["modeType"] for stage in (stage_chain or []))
        work_items: List[ReportRewriteWorkItem] = []

        for index, item in enumerate(matched_items):
            paragraph_index = int(item["paragraph_index"])
            original_text = (paragraphs[paragraph_index].text or "").strip()
            if not original_text:
                continue

            if mode_strategy == MODE_AUTO:
                mode = resolve_mode_by_score(item.get("report_score"))
            elif mode_strategy == MODE_CUSTOM:
                mode = MODE_CUSTOM
            else:
                mode = mode_strategy

            work_items.append(
                ReportRewriteWorkItem(
                    work_id=f"work-{index}",
                    paragraph_index=paragraph_index,
                    original_text=original_text,
                    report_score=item.get("report_score"),
                    match_score=round(float(item.get("match_score") or 0.0), 4),
                    target_text=str(item.get("target_text") or ""),
                    mode=mode,
                    stage_modes=stage_modes,
                )
            )

        return work_items

    async def _rewrite_work_item(
        self,
        work_item: ReportRewriteWorkItem,
        custom_stages: Optional[List[Dict[str, Any]]] = None,
        should_stop=None,
    ) -> ReportRewriteWorkResult:
        fixed_stages = get_fixed_stage_chain(work_item.mode)
        if work_item.mode == MODE_CUSTOM or fixed_stages is not None:
            rewritten_text, used_fallback = await self._rewrite_by_stage_chain(
                work_item.original_text,
                fixed_stages or custom_stages or [],
                should_stop=should_stop,
            )
        else:
            rewritten_text, used_fallback = await self._rewrite_by_mode(
                work_item.original_text,
                work_item.mode,
                should_stop=should_stop,
            )

        rewritten_text = normalize_generated_text(rewritten_text)
        if not rewritten_text:
            rewritten_text = work_item.original_text

        return ReportRewriteWorkResult(
            work_id=work_item.work_id,
            rewritten_text=rewritten_text,
            used_fallback=used_fallback,
        )

    async def _commit_work_result(
        self,
        work_item: ReportRewriteWorkItem,
        rewrite_result: ReportRewriteWorkResult,
        paragraphs: List[Any],
        work_states: Dict[str, str],
        stats: Dict[str, Any],
        total_items: int,
        commit_lock: asyncio.Lock,
        notify,
    ) -> bool:
        payload: Optional[Dict[str, Any]] = None

        async with commit_lock:
            if work_states.get(work_item.work_id) != "in_flight":
                return False

            paragraph = paragraphs[work_item.paragraph_index]
            current_text = (paragraph.text or "").strip()
            if current_text != work_item.original_text:
                raise RuntimeError(
                    f"Paragraph {work_item.paragraph_index} changed before report rewrite commit"
                )

            changed = rewrite_result.rewritten_text != work_item.original_text
            if changed:
                apply_text_to_paragraph(paragraph, rewrite_result.rewritten_text)
                highlight_paragraph_in_yellow(paragraph)
                stats["changed_count"] += 1

            if rewrite_result.used_fallback:
                stats["fallback_count"] += 1

            stats["processed_count"] += 1
            mode_counts = stats["mode_counts"]
            mode_counts[work_item.mode] = mode_counts.get(work_item.mode, 0) + 1
            if work_item.stage_modes:
                for stage_mode in work_item.stage_modes:
                    stage_key = f"stage:{stage_mode}"
                    mode_counts[stage_key] = mode_counts.get(stage_key, 0) + 1

            work_states[work_item.work_id] = "committed"
            stats["details"].append(
                {
                    "paragraph_index": work_item.paragraph_index,
                    "report_score": work_item.report_score,
                    "match_score": work_item.match_score,
                    "mode": work_item.mode,
                    "stage_modes": list(work_item.stage_modes),
                    "changed": changed,
                    "before_preview": work_item.original_text[:160],
                    "after_preview": rewrite_result.rewritten_text[:160],
                }
            )

            segment_progress = 15.0
            if total_items:
                segment_progress = 15.0 + (80.0 * (stats["processed_count"] / float(total_items)))

            payload = {
                "stage": "processing",
                "progress": min(95.0, segment_progress),
                "processed": stats["processed_count"],
                "total": total_items,
                "message": f"处理中 {stats['processed_count']}/{total_items}",
            }

        if payload:
            await notify(payload)
        return True

    async def process_docx_with_targets(
        self,
        docx_bytes: bytes,
        target_items: List[Dict[str, Any]],
        mode_strategy: str = MODE_AUTO,
        max_segments: int = 0,
        custom_stages: Optional[List[Dict[str, Any]]] = None,
        progress_callback=None,
        should_stop=None,
    ) -> Tuple[bytes, Dict[str, Any]]:
        async def notify(payload: Dict[str, Any]) -> None:
            if not progress_callback:
                return
            try:
                result = progress_callback(payload)
                if inspect.isawaitable(result):
                    await result
            except Exception:
                return

        if mode_strategy not in VALID_MODE_STRATEGIES:
            raise ValueError(f"Unsupported mode_strategy: {mode_strategy}")
        if mode_strategy == MODE_CUSTOM:
            custom_stages = validate_custom_stage_configs(custom_stages)

        if not docx_bytes:
            raise ValueError("Empty docx content")

        target_rules: List[Dict[str, Any]] = []
        for item in target_items:
            text = str(item.get("text") or item.get("snippet") or "").strip()
            if not text:
                continue
            compact = compact_text_for_match(text)
            if not compact:
                continue
            score = item.get("score")
            if score is not None:
                try:
                    score = int(score)
                except Exception:
                    score = None
            target_rules.append({"text": text, "compact": compact, "score": score})

        if not target_rules:
            raise ValueError("No valid target snippets provided")

        await notify(
            {
                "stage": "matching",
                "progress": 10.0,
                "processed": 0,
                "total": 0,
                "message": "已提取高风险片段，正在匹配原文段落",
            }
        )

        doc = Document(io.BytesIO(docx_bytes))
        paragraphs = list(doc.paragraphs)

        candidates: List[Dict[str, Any]] = []
        for para_idx, paragraph in enumerate(paragraphs):
            text = (paragraph.text or "").strip()
            if not text:
                continue
            paragraph_compact = compact_text_for_match(text)
            if len(paragraph_compact) < 20:
                continue
            for target_idx, rule in enumerate(target_rules):
                score = score_target_match(rule["compact"], paragraph_compact)
                if score >= 0.33:
                    candidates.append(
                        {
                            "paragraph_index": para_idx,
                            "target_index": target_idx,
                            "match_score": score,
                            "report_score": rule.get("score"),
                            "target_text": rule.get("text", ""),
                        }
                    )

        candidates.sort(
            key=lambda x: (
                float(x.get("match_score") or 0.0),
                int(x.get("report_score") or 0),
            ),
            reverse=True,
        )

        used_paragraphs = set()
        used_targets = set()
        matched_items: List[Dict[str, Any]] = []
        for candidate in candidates:
            para_idx = candidate["paragraph_index"]
            target_idx = candidate["target_index"]
            if para_idx in used_paragraphs or target_idx in used_targets:
                continue
            used_paragraphs.add(para_idx)
            used_targets.add(target_idx)
            matched_items.append(candidate)

        matched_items.sort(key=lambda x: x["paragraph_index"])

        if max_segments > 0 and len(matched_items) > max_segments:
            matched_items = sorted(
                matched_items,
                key=lambda x: (
                    int(x.get("report_score") or 0),
                    float(x.get("match_score") or 0.0),
                ),
                reverse=True,
            )[:max_segments]
            matched_items.sort(key=lambda x: x["paragraph_index"])

        await notify(
            {
                "stage": "processing",
                "progress": 15.0,
                "processed": 0,
                "total": len(matched_items),
                "message": f"已匹配 {len(matched_items)} 段，开始执行改写",
            }
        )

        work_items = self._build_rewrite_work_items(
            matched_items,
            paragraphs,
            mode_strategy,
            custom_stages=custom_stages,
        )
        work_states = {item.work_id: "pending" for item in work_items}
        stats: Dict[str, Any] = {
            "processed_count": 0,
            "changed_count": 0,
            "fallback_count": 0,
            "mode_counts": {},
            "details": [],
        }
        commit_lock = asyncio.Lock()
        work_queue: asyncio.Queue[ReportRewriteWorkItem] = asyncio.Queue()
        for item in work_items:
            work_queue.put_nowait(item)

        async def worker() -> None:
            while True:
                if should_stop and should_stop():
                    return

                try:
                    work_item = work_queue.get_nowait()
                except asyncio.QueueEmpty:
                    return

                try:
                    claimed = await self._transition_work_state(
                        work_states,
                        work_item.work_id,
                        "pending",
                        "in_flight",
                        commit_lock,
                    )
                    if not claimed:
                        continue

                    if should_stop and should_stop():
                        await self._transition_work_state(
                            work_states,
                            work_item.work_id,
                            "in_flight",
                            "cancelled",
                            commit_lock,
                        )
                        return

                    try:
                        rewrite_result = await self._rewrite_work_item(
                            work_item,
                            custom_stages=custom_stages,
                            should_stop=should_stop,
                        )
                    except asyncio.CancelledError:
                        await self._transition_work_state(
                            work_states,
                            work_item.work_id,
                            "in_flight",
                            "cancelled",
                            commit_lock,
                        )
                        return

                    await self._commit_work_result(
                        work_item,
                        rewrite_result,
                        paragraphs,
                        work_states,
                        stats,
                        len(work_items),
                        commit_lock,
                        notify,
                    )
                finally:
                    work_queue.task_done()

        worker_count = min(REPORT_PROCESS_MAX_CONCURRENCY, len(work_items))
        worker_tasks = [asyncio.create_task(worker()) for _ in range(worker_count)]

        try:
            if worker_tasks:
                await asyncio.gather(*worker_tasks)
        except BaseException:
            for task in worker_tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*worker_tasks, return_exceptions=True)
            raise

        async with commit_lock:
            stop_active = bool(should_stop and should_stop())
            if stop_active:
                for work_id, state in list(work_states.items()):
                    if state == "pending":
                        work_states[work_id] = "cancelled"
            interrupted = any(state == "cancelled" for state in work_states.values())
            processed_count = int(stats["processed_count"])
            changed_count = int(stats["changed_count"])
            fallback_count = int(stats["fallback_count"])
            mode_counts = dict(stats["mode_counts"])
            change_details = sorted(
                list(stats["details"]),
                key=lambda detail: int(detail["paragraph_index"]),
            )

        output_buffer = io.BytesIO()
        doc.save(output_buffer)
        output_buffer.seek(0)

        final_status = "stopped" if interrupted else "completed"
        await notify(
            {
                "stage": "finalizing",
                "progress": 100.0,
                "processed": processed_count,
                "total": len(matched_items),
                "status": final_status,
                "message": "处理中断，已生成部分结果" if interrupted else "处理完成，已生成结果文档",
            }
        )

        summary = {
            "target_count": len(target_rules),
            "selected_count": len(matched_items),
            "matched_count": len(matched_items),
            "processed_count": processed_count,
            "changed_count": changed_count,
            "fallback_count": fallback_count,
            "interrupted": interrupted,
            "mode_counts": mode_counts,
            "details": change_details,
        }
        return output_buffer.getvalue(), summary
