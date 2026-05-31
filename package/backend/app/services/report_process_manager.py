import asyncio
from datetime import datetime
from typing import Any, Dict, Optional

from app.config import settings
from app.services.ai_service import AIService, get_default_enhance_prompt, get_default_polish_prompt, get_emotion_polish_prompt
from app.services.report_docx_optimizer import (
    ReportDocxOptimizer,
    VALID_MODE_STRATEGIES,
    extract_high_risk_snippets_from_report_bytes,
)
from app.utils.auth import generate_session_id


class ReportProcessJobManager:
    def __init__(self):
        self._jobs: Dict[str, Dict[str, Any]] = {}
        self._lock = asyncio.Lock()

    async def create_job(
        self,
        user_id: int,
        original_filename: str,
        docx_bytes: bytes,
        report_bytes: bytes,
        threshold: int,
        mode_strategy: str,
        max_segments: int,
        custom_stages: Optional[list] = None,
    ) -> Dict[str, Any]:
        if mode_strategy not in VALID_MODE_STRATEGIES:
            raise ValueError(f"mode_strategy invalid: {mode_strategy}")

        job_id = generate_session_id()
        now = datetime.utcnow().isoformat()
        job = {
            "job_id": job_id,
            "user_id": user_id,
            "status": "queued",
            "progress": 0.0,
            "stage": "queued",
            "message": "任务已创建，等待执行",
            "processed": 0,
            "total": 0,
            "threshold": threshold,
            "mode_strategy": mode_strategy,
            "max_segments": max_segments,
            "custom_stages": custom_stages,
            "summary": None,
            "error": None,
            "stop_requested": False,
            "output_filename": original_filename,
            "output_bytes": None,
            "created_at": now,
            "updated_at": now,
            "finished_at": None,
        }

        async with self._lock:
            self._jobs[job_id] = job

        task = asyncio.create_task(
            self._run_job(
                job_id=job_id,
                docx_bytes=docx_bytes,
                report_bytes=report_bytes,
                threshold=threshold,
                mode_strategy=mode_strategy,
                max_segments=max_segments,
                custom_stages=custom_stages,
            )
        )

        async with self._lock:
            self._jobs[job_id]["task"] = task

        return self._snapshot(job)

    async def request_stop(self, job_id: str, user_id: int) -> Dict[str, Any]:
        job = await self._get_owned_job(job_id, user_id)
        if job["status"] in {"completed", "failed", "stopped"}:
            return self._snapshot(job)

        async with self._lock:
            self._jobs[job_id]["stop_requested"] = True
            self._jobs[job_id]["message"] = "已收到中断请求，正在生成已处理结果"
            self._jobs[job_id]["updated_at"] = datetime.utcnow().isoformat()
        return self._snapshot(self._jobs[job_id])

    async def get_job(self, job_id: str, user_id: int) -> Dict[str, Any]:
        job = await self._get_owned_job(job_id, user_id)
        return self._snapshot(job)

    async def get_output(self, job_id: str, user_id: int) -> Dict[str, Any]:
        job = await self._get_owned_job(job_id, user_id)
        output = job.get("output_bytes")
        if not output:
            raise ValueError("任务尚未生成输出文件")
        return {
            "bytes": output,
            "filename": job.get("output_filename") or "report_processed.docx",
            "summary": job.get("summary") or {},
            "status": job.get("status"),
            "threshold": job.get("threshold"),
        }

    async def _run_job(
        self,
        job_id: str,
        docx_bytes: bytes,
        report_bytes: bytes,
        threshold: int,
        mode_strategy: str,
        max_segments: int,
        custom_stages: Optional[list] = None,
    ) -> None:
        try:
            await self._update(job_id, status="processing", stage="parsing", progress=3.0, message="正在解析查重报告")

            # Report PDF parsing is CPU-bound and may take noticeable time.
            # Run it in a worker thread so API endpoints (status/stop) remain responsive.
            parse_result = await asyncio.to_thread(
                extract_high_risk_snippets_from_report_bytes,
                report_bytes,
                threshold,
            )
            target_items = parse_result.get("target_snippet_items", [])
            if not target_items:
                raise ValueError(f"未找到 AIGC 率 > {threshold}% 的片段")

            await self._update(
                job_id,
                stage="preparing",
                progress=8.0,
                message=f"已识别高风险片段 {len(target_items)} 个，正在初始化模型",
            )

            polish_service = AIService(
                model=settings.POLISH_MODEL,
                api_key=settings.POLISH_API_KEY or settings.OPENAI_API_KEY,
                base_url=settings.POLISH_BASE_URL or settings.OPENAI_BASE_URL,
            )
            enhance_service = AIService(
                model=settings.ENHANCE_MODEL,
                api_key=settings.ENHANCE_API_KEY or settings.OPENAI_API_KEY,
                base_url=settings.ENHANCE_BASE_URL or settings.OPENAI_BASE_URL,
            )
            emotion_service = AIService(
                model=settings.EMOTION_MODEL or settings.POLISH_MODEL,
                api_key=settings.EMOTION_API_KEY or settings.POLISH_API_KEY or settings.OPENAI_API_KEY,
                base_url=settings.EMOTION_BASE_URL or settings.POLISH_BASE_URL or settings.OPENAI_BASE_URL,
            )
            processor = ReportDocxOptimizer(
                polish_service=polish_service,
                enhance_service=enhance_service,
                emotion_service=emotion_service,
                polish_prompt=get_default_polish_prompt(),
                enhance_prompt=get_default_enhance_prompt(),
                emotion_prompt=get_emotion_polish_prompt(),
            )

            def should_stop() -> bool:
                job = self._jobs.get(job_id) or {}
                return bool(job.get("stop_requested"))

            async def progress_callback(payload: Dict[str, Any]) -> None:
                await self._update(
                    job_id,
                    stage=payload.get("stage") or "processing",
                    progress=float(payload.get("progress") or 0.0),
                    processed=int(payload.get("processed") or 0),
                    total=int(payload.get("total") or 0),
                    message=payload.get("message") or "处理中",
                )

            output_bytes, summary = await processor.process_docx_with_targets(
                docx_bytes=docx_bytes,
                target_items=target_items,
                mode_strategy=mode_strategy,
                max_segments=max_segments,
                custom_stages=custom_stages,
                progress_callback=progress_callback,
                should_stop=should_stop,
            )

            completed_status = "stopped" if summary.get("interrupted") else "completed"
            await self._update(
                job_id,
                status=completed_status,
                stage="finished",
                progress=100.0,
                summary={
                    **summary,
                    "high_risk_count": len(target_items),
                    "threshold": threshold,
                },
                output_bytes=output_bytes,
                message="处理中断，已生成部分结果" if completed_status == "stopped" else "处理完成",
            )
        except Exception as e:
            await self._update(
                job_id,
                status="failed",
                stage="failed",
                message="处理失败",
                error=str(e),
            )

    async def _get_owned_job(self, job_id: str, user_id: int) -> Dict[str, Any]:
        async with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                raise KeyError("job not found")
            if int(job.get("user_id") or 0) != int(user_id):
                raise PermissionError("job not owned by user")
            return job

    async def _update(self, job_id: str, **fields: Any) -> None:
        async with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            for key, value in fields.items():
                job[key] = value
            job["updated_at"] = datetime.utcnow().isoformat()
            if job.get("status") in {"completed", "failed", "stopped"}:
                job["finished_at"] = datetime.utcnow().isoformat()

    @staticmethod
    def _snapshot(job: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "job_id": job.get("job_id"),
            "status": job.get("status"),
            "progress": float(job.get("progress") or 0.0),
            "stage": job.get("stage"),
            "message": job.get("message"),
            "processed": int(job.get("processed") or 0),
            "total": int(job.get("total") or 0),
            "summary": job.get("summary"),
            "error": job.get("error"),
            "threshold": job.get("threshold"),
            "mode_strategy": job.get("mode_strategy"),
            "max_segments": job.get("max_segments"),
            "has_output": bool(job.get("output_bytes")),
            "created_at": job.get("created_at"),
            "updated_at": job.get("updated_at"),
            "finished_at": job.get("finished_at"),
        }


_report_process_job_manager = ReportProcessJobManager()


def get_report_process_job_manager() -> ReportProcessJobManager:
    return _report_process_job_manager
