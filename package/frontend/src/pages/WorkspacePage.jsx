import React, { useState, useEffect, useCallback, useMemo, useRef, memo } from 'react';
import { useNavigate } from 'react-router-dom';
import toast from 'react-hot-toast';
import {
  FileText, History, LogOut, Play,
  Users, Clock, AlertCircle, CheckCircle, Trash2, Info, Upload
} from 'lucide-react';
import { optimizationAPI } from '../api';
import {
  REPORT_CUSTOM_STAGE_MODE_OPTIONS,
  REPORT_CUSTOM_STAGE_PLACEHOLDER,
  appendCustomStage,
  buildReportCustomStagesPayload,
  createDefaultCustomStages,
  removeCustomStage,
  updateCustomStage,
  validateCustomStages,
} from './reportCustomStages';
import { LOCAL_BUILD_LABEL, REPORT_PROCESS_NOTE } from '../version';

const REPORT_JOB_STORAGE_KEY = 'active_report_job';
const REPORT_BUILD_NOTE = `${LOCAL_BUILD_LABEL} · ${REPORT_PROCESS_NOTE}`;

// 会话列表项组件 - 使用 memo 避免不必要重渲染
const SessionItem = memo(({ session, activeSession, onView, onDelete, onRetry }) => {
  const handleDelete = useCallback((e) => {
    e.stopPropagation();
    onDelete(session);
  }, [session, onDelete]);

  const handleRetry = useCallback((e) => {
    e.stopPropagation();
    if (session.status === 'failed') {
      onRetry(session);
    }
  }, [session, onRetry]);

  const handleView = useCallback(() => {
    onView(session.session_id);
  }, [session.session_id, onView]);

  return (
    <div
      onClick={handleView}
      className="group p-3 rounded-xl hover:bg-gray-50 transition-all cursor-pointer border border-transparent hover:border-gray-100 relative"
    >
      <div className="flex items-start justify-between mb-1.5 gap-2">
        <div className="flex items-center gap-1.5">
          {session.status === 'completed' && (
            <CheckCircle className="w-4 h-4 text-ios-green" />
          )}
          {session.status === 'processing' && (
            <div className="w-4 h-4 border-2 border-ios-blue border-t-transparent rounded-full animate-spin" />
          )}
          {session.status === 'failed' && (
            <AlertCircle className="w-4 h-4 text-ios-red" />
          )}
          {session.status === 'stopped' && (
            <AlertCircle className="w-4 h-4 text-orange-500" />
          )}
          <span className={`text-[13px] font-medium ${
            session.status === 'completed' ? 'text-black' :
            session.status === 'processing' ? 'text-ios-blue' :
            session.status === 'failed' ? 'text-ios-red' :
            session.status === 'stopped' ? 'text-orange-600' : 'text-ios-gray'
          }`}>
            {session.status === 'completed' && '已完成'}
            {session.status === 'processing' && '处理中'}
            {session.status === 'queued' && '排队中'}
            {session.status === 'failed' && '失败'}
            {session.status === 'stopped' && '已停止'}
          </span>
        </div>

        <span className="text-[11px] text-ios-gray/70 font-medium">
          {new Date(session.created_at).toLocaleDateString()}
        </span>
      </div>

      <p className="text-[13px] text-ios-gray leading-snug line-clamp-2 mb-2 pr-6">
        {session.preview_text || '暂无预览'}
      </p>

      {session.status === 'processing' && (
        <div className="w-full bg-gray-100 rounded-full h-1 mb-1">
          <div
            className="bg-ios-blue h-1 rounded-full"
            style={{ width: `${session.progress}%` }}
          />
        </div>
      )}

      {/* 操作按钮 */}
      <div className="flex items-center justify-between mt-1">
        {session.status === 'failed' && (
          <button
            onClick={handleRetry}
            className="px-2 py-1 text-xs bg-yellow-100 text-yellow-700 rounded hover:bg-yellow-200"
          >
            继续处理
          </button>
        )}
        <button
          onClick={handleDelete}
          className="p-1.5 text-gray-300 hover:text-ios-red hover:bg-red-50 rounded-lg transition-colors ml-auto"
          title="删除会话"
        >
          <Trash2 className="w-3.5 h-3.5" />
        </button>
      </div>

      {session.status === 'failed' && session.current_position < session.total_segments && (
        <div className="text-[11px] text-ios-red bg-red-50 px-2 py-1 rounded mt-1">
          {session.error_message ? '发生错误' : '网络超时'}
        </div>
      )}
    </div>
  );
});

SessionItem.displayName = 'SessionItem';

const WorkspacePage = () => {
  const [text, setText] = useState('');
  const [processingMode, setProcessingMode] = useState('paper_polish_enhance');
  const [taskType, setTaskType] = useState('text');
  const [thesisFile, setThesisFile] = useState(null);
  const [reportFile, setReportFile] = useState(null);
  const [threshold, setThreshold] = useState(50);
  const [modeStrategy, setModeStrategy] = useState('auto');
  const [customStages, setCustomStages] = useState(() => createDefaultCustomStages());
  const [maxSegments, setMaxSegments] = useState(0);
  const [isReportSubmitting, setIsReportSubmitting] = useState(false);
  const [isReportStopping, setIsReportStopping] = useState(false);
  const [isReportDownloading, setIsReportDownloading] = useState(false);
  const [reportJob, setReportJob] = useState(null);
  const [reportSummary, setReportSummary] = useState(null);
  const reportDownloadedJobRef = useRef(null);
  const [sessions, setSessions] = useState([]);
  const [queueStatus, setQueueStatus] = useState(null);
  const [activeSession, setActiveSession] = useState(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isLoadingSessions, setIsLoadingSessions] = useState(false);
  const navigate = useNavigate();

  const persistReportJob = useCallback((job) => {
    if (!job?.job_id) {
      localStorage.removeItem(REPORT_JOB_STORAGE_KEY);
      return;
    }

    localStorage.setItem(REPORT_JOB_STORAGE_KEY, JSON.stringify({
      job_id: job.job_id,
      status: job.status || 'queued',
      has_output: !!job.has_output,
      updated_at: Date.now(),
    }));
  }, []);

  const restoreStoredReportJob = useCallback(() => {
    try {
      const raw = localStorage.getItem(REPORT_JOB_STORAGE_KEY);
      if (!raw) return null;
      const parsed = JSON.parse(raw);
      if (!parsed?.job_id) {
        localStorage.removeItem(REPORT_JOB_STORAGE_KEY);
        return null;
      }
      return parsed;
    } catch {
      localStorage.removeItem(REPORT_JOB_STORAGE_KEY);
      return null;
    }
  }, []);

  // 使用 useCallback 优化函数引用稳定性
  const loadSessions = useCallback(async () => {
    try {
      setIsLoadingSessions(true);
      const response = await optimizationAPI.listSessions();
      setSessions(response.data);

      // 查找正在处理的会话
      const processing = response.data.find(
        s => s.status === 'processing' || s.status === 'queued'
      );
      if (processing) {
        setActiveSession(processing.session_id);
      }
    } catch (error) {
      const errorMessage = error instanceof Error && error.message
        ? error.message
        : await readBlobErrorMessage(error);
      toast.error(errorMessage || '下载失败，请点击下方按钮重试下载');
      throw error;
      console.error('加载会话失败:', error);
    } finally {
      setIsLoadingSessions(false);
    }
  }, []);

  // loadQueueStatus 不依赖 activeSession，避免 useEffect 重复触发
  const loadQueueStatus = useCallback(async () => {
    try {
      const response = await optimizationAPI.getQueueStatus();
      setQueueStatus(response.data);
    } catch (error) {
      console.error('加载队列状态失败:', error);
    }
  }, []);

  const updateSessionProgress = useCallback(async (sessionId) => {
    try {
      const response = await optimizationAPI.getSessionProgress(sessionId);
      const progress = response.data;

      // 更新会话列表中的进度 - 只在数据有变化时更新
      setSessions(prev => {
        const target = prev.find(s => s.session_id === sessionId);
        if (target && target.progress === progress.progress && target.status === progress.status) {
          return prev; // 无变化，不触发重渲染
        }
        return prev.map(s =>
          s.session_id === sessionId ? { ...s, ...progress } : s
        );
      });

      // 如果会话完成,刷新列表
      if (progress.status === 'completed' || progress.status === 'failed') {
        setActiveSession(null);
        loadSessions();

        if (progress.status === 'completed') {
          toast.success('优化完成!');
        } else {
          toast.error(`优化失败: ${progress.error_message}`);
        }
      }
    } catch (error) {
      console.error('更新进度失败:', error);
    }
  }, [loadSessions]);

  // 初始加载 - 只在组件挂载时执行一次
  useEffect(() => {
    loadSessions();
    loadQueueStatus();
  }, [loadSessions, loadQueueStatus]);

  // 队列状态轮询 - 独立的 useEffect，避免与初始加载混淆
  useEffect(() => {
    const interval = setInterval(loadQueueStatus, 15000);
    return () => clearInterval(interval);
  }, [loadQueueStatus]);

  useEffect(() => {
    // 如果有活跃会话,每4秒更新进度（进一步降低频率）
    if (activeSession) {
      const interval = setInterval(() => {
        updateSessionProgress(activeSession);
      }, 4000);
      return () => clearInterval(interval);
    }
  }, [activeSession, updateSessionProgress]);

  const handleStartOptimization = useCallback(async () => {
    if (!text.trim()) {
      toast.error('请输入要优化的文本');
      return;
    }

    if (isSubmitting) {
      return;
    }

    try {
      setIsSubmitting(true);
      const response = await optimizationAPI.startOptimization({
        original_text: text,
        processing_mode: processingMode,
      });

      setActiveSession(response.data.session_id);
      toast.success('优化任务已启动');
      setText('');
      loadSessions();
    } catch (error) {
      toast.error('启动优化失败: ' + error.response?.data?.detail);
    } finally {
      setIsSubmitting(false);
    }
  }, [text, processingMode, isSubmitting, loadSessions]);

  const readBlobErrorMessage = useCallback(async (error) => {
    const payload = error?.response?.data;
    if (!(payload instanceof Blob)) {
      return error?.response?.data?.detail || error?.message || '下载失败';
    }

    try {
      const textContent = await payload.text();
      const parsed = JSON.parse(textContent);
      return parsed?.detail || textContent || '下载失败';
    } catch {
      try {
        const textContent = await payload.text();
        return textContent || '下载失败';
      } catch {
        return error?.message || '下载失败';
      }
    }
  }, []);

  const downloadReportOutput = useCallback(async (jobId, completedStatus = 'completed') => {
    try {
      setIsReportDownloading(true);
      const response = await optimizationAPI.downloadReportProcessJob(jobId, { timeout: 180000 });
      const contentType = response.headers?.['content-type'] || '';
      if (typeof contentType === 'string' && contentType.includes('application/json')) {
        const textContent = await response.data.text();
        const parsed = JSON.parse(textContent);
        throw new Error(parsed?.detail || '下载失败');
      }
      const contentDisposition = response.headers?.['content-disposition'];
      const outputName = getFilenameFromDisposition(contentDisposition) || 'report_processed.docx';
      const blob = new Blob([
        response.data,
      ], { type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' });
      const downloadUrl = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = downloadUrl;
      link.download = outputName;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(downloadUrl);

      const summary = {
        threshold: response.headers?.['x-report-threshold'] || String(threshold),
        highRiskCount: reportJob?.summary?.high_risk_count || '-',
        targetCount: response.headers?.['x-report-target-count'] || '-',
        matchedCount: response.headers?.['x-report-matched-count'] || '-',
        processedCount: response.headers?.['x-report-processed-count'] || '-',
        changedCount: response.headers?.['x-report-changed-count'] || '-',
        interrupted: response.headers?.['x-report-interrupted'] === 'true',
        modeCounts: response.headers?.['x-report-mode-counts'] || '-',
      };
      setReportSummary(summary);
      if (completedStatus === 'stopped') {
        toast.success('任务已中断，已下载当前已处理结果');
      } else {
        toast.success('处理完成，已下载结果文档');
      }
    } catch (error) {
      toast.error(error?.response?.data?.detail || '下载失败，请点击下方按钮重试下载');
      throw error;
    } finally {
      setIsReportDownloading(false);
    }
  }, [reportJob, threshold]);

  const loadReportJobStatus = useCallback(async (jobId) => {
    const response = await optimizationAPI.getReportProcessJobStatus(jobId);
    const job = response.data;
    setReportJob(job);
    persistReportJob(job);

    if ((job.status === 'completed' || job.status === 'stopped') && job.has_output && reportDownloadedJobRef.current !== job.job_id) {
      try {
        reportDownloadedJobRef.current = job.job_id;
        await downloadReportOutput(job.job_id, job.status);
      } catch {
        reportDownloadedJobRef.current = null;
      }
      setIsReportSubmitting(false);
      setIsReportStopping(false);
    }

    if (job.status === 'failed') {
      setIsReportSubmitting(false);
      setIsReportStopping(false);
      toast.error(job.error || '报告处理失败');
    }
  }, [downloadReportOutput, persistReportJob]);

  const getFilenameFromDisposition = (contentDisposition) => {
    if (!contentDisposition) {
      return null;
    }

    const utf8Match = contentDisposition.match(/filename\*=UTF-8''([^;]+)/i);
    if (utf8Match && utf8Match[1]) {
      try {
        return decodeURIComponent(utf8Match[1]);
      } catch {
        return utf8Match[1];
      }
    }

    const asciiMatch = contentDisposition.match(/filename="?([^";]+)"?/i);
    if (asciiMatch && asciiMatch[1]) {
      return asciiMatch[1];
    }

    return null;
  };

  const handleModeStrategyChange = useCallback((value) => {
    setModeStrategy(value);
    if (value === 'custom') {
      setCustomStages((prev) => (Array.isArray(prev) && prev.length > 0 ? prev : createDefaultCustomStages()));
    }
  }, []);

  const handleAddCustomStage = useCallback(() => {
    setCustomStages((prev) => appendCustomStage(prev));
  }, []);

  const handleRemoveCustomStage = useCallback((stageId) => {
    setCustomStages((prev) => removeCustomStage(prev, stageId));
  }, []);

  const handleUpdateCustomStage = useCallback((stageId, patch) => {
    setCustomStages((prev) => updateCustomStage(prev, stageId, patch));
  }, []);

  const handleReportProcess = useCallback(async () => {
    if (!thesisFile) {
      toast.error('请先上传原文 DOCX 文件');
      return;
    }
    if (!reportFile) {
      toast.error('请先上传查重报告 PDF 文件');
      return;
    }
    if (isReportSubmitting) {
      return;
    }

    if (modeStrategy === 'custom') {
      const validation = validateCustomStages(customStages);
      if (!validation.valid) {
        toast.error(validation.message);
        return;
      }
    }

    try {
      setIsReportSubmitting(true);
      setReportSummary(null);
      const customStagesPayload = buildReportCustomStagesPayload(modeStrategy, customStages);

      const response = await optimizationAPI.startReportProcessJob(thesisFile, reportFile, {
        threshold,
        modeStrategy,
        customStages: customStagesPayload,
        maxSegments,
        timeout: 120000,
      });

      reportDownloadedJobRef.current = null;
      setReportJob(response.data);
      persistReportJob(response.data);
      toast.success('报告任务已启动，可实时查看进度');
    } catch (error) {
      if (error?.response?.data instanceof Blob) {
        try {
          const textContent = await error.response.data.text();
          const parsed = JSON.parse(textContent);
          toast.error(parsed?.detail || '处理失败，请稍后再试');
        } catch {
          toast.error('处理失败，请稍后再试');
        }
      } else {
        toast.error(error?.response?.data?.detail || '处理失败，请稍后再试');
      }
    } finally {
      if (!reportJob || (reportJob.status !== 'processing' && reportJob.status !== 'queued')) {
        setIsReportSubmitting(false);
      }
    }
  }, [thesisFile, reportFile, isReportSubmitting, threshold, modeStrategy, customStages, maxSegments, persistReportJob, reportJob]);

  const handleStopReportProcess = useCallback(async () => {
    if (!reportJob?.job_id) {
      return;
    }
    if (reportJob.status !== 'processing' && reportJob.status !== 'queued') {
      return;
    }

    try {
      setIsReportStopping(true);
      await optimizationAPI.stopReportProcessJob(reportJob.job_id);
      toast.success('已发送中断请求，正在导出当前已处理结果');
    } catch (error) {
      toast.error(error?.response?.data?.detail || '中断失败，请稍后再试');
      setIsReportStopping(false);
    }
  }, [reportJob]);

  const handleManualDownloadReport = useCallback(async () => {
    if (!reportJob?.job_id || !reportJob?.has_output) {
      toast.error('当前任务还没有可下载结果');
      return;
    }
    try {
      await downloadReportOutput(reportJob.job_id, reportJob.status || 'completed');
      reportDownloadedJobRef.current = reportJob.job_id;
    } catch {
      // 已在 downloadReportOutput 中提示
    }
  }, [reportJob, downloadReportOutput]);

  useEffect(() => {
    const storedJob = restoreStoredReportJob();
    if (!storedJob?.job_id) {
      return;
    }

    setTaskType('report');
    setReportJob(prev => (
      prev?.job_id === storedJob.job_id
        ? prev
        : {
            job_id: storedJob.job_id,
            status: storedJob.status || 'queued',
            has_output: !!storedJob.has_output,
          }
    ));

    loadReportJobStatus(storedJob.job_id).catch(() => {
      localStorage.removeItem(REPORT_JOB_STORAGE_KEY);
    });
  }, [loadReportJobStatus, restoreStoredReportJob]);

  useEffect(() => {
    if (!reportJob?.job_id) {
      return;
    }

    const shouldPoll = reportJob.status === 'processing' || reportJob.status === 'queued';
    if (!shouldPoll) {
      return;
    }

    const timer = setInterval(() => {
      loadReportJobStatus(reportJob.job_id).catch(() => {
        // 忽略单次轮询错误，等待下次重试
      });
    }, 2000);

    loadReportJobStatus(reportJob.job_id).catch(() => {
      // 忽略首次轮询错误
    });

    return () => clearInterval(timer);
  }, [reportJob, loadReportJobStatus]);

  const handleLogout = useCallback(() => {
    localStorage.removeItem('cardKey');
    navigate('/');
  }, [navigate]);

  const handleDeleteSession = useCallback(async (session) => {
    const confirmDelete = window.confirm('确认删除该会话及其结果吗?');
    if (!confirmDelete) {
      return;
    }

    try {
      await optimizationAPI.deleteSession(session.session_id);
      if (activeSession === session.session_id) {
        setActiveSession(null);
      }
      toast.success('会话已删除');
      await loadSessions();
    } catch (error) {
      console.error('删除会话失败:', error);
      toast.error(error.response?.data?.detail || '删除会话失败');
    }
  }, [activeSession, loadSessions]);

  const handleViewSession = useCallback((sessionId) => {
    navigate(`/session/${sessionId}`);
  }, [navigate]);

  const handleRetrySegment = useCallback(async (session) => {
    if (session.status !== 'failed') {
      return;
    }

    const confirmRetry = window.confirm('检测到会话执行失败。是否继续处理未完成的段落?');
    if (!confirmRetry) {
      return;
    }

    try {
      const response = await optimizationAPI.retryFailedSegments(session.session_id);
      setActiveSession(session.session_id);
      toast.success(response.data?.message || '已重新继续处理未完成段落');
      await loadSessions();
    } catch (error) {
      console.error('重试失败:', error);
      toast.error(error.response?.data?.detail || '重试失败，请稍后再试');
    }
  }, [loadSessions]);

  // 使用 useMemo 缓存当前活跃会话的数据
  const currentActiveSessionData = useMemo(() => {
    return sessions.find(s => s.session_id === activeSession);
  }, [sessions, activeSession]);


  return (
    <div className="min-h-screen bg-ios-background">
      {/* 顶部导航栏 - iOS Glass Style */}
      <nav className="bg-white/80 backdrop-blur-xl border-b border-ios-separator sticky top-0 z-50">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex justify-between items-center h-[52px]">
            <div className="flex items-center gap-2">
              <div className="w-8 h-8 bg-ios-blue rounded-lg flex items-center justify-center">
                <FileText className="w-5 h-5 text-white" />
              </div>
              <h1 className="text-[17px] font-semibold text-black tracking-tight">
                AIGC-Polish-Assistant
              </h1>
            </div>
            
            <div className="flex items-center gap-4">
              {/* 队列状态 */}
              {queueStatus && (
                <div className="flex items-center gap-3 text-[13px]">
                  <div className="flex items-center gap-1.5 bg-gray-100 px-2 py-1 rounded-md">
                    <Users className="w-3.5 h-3.5 text-ios-gray" />
                    <span className="text-ios-gray font-medium">
                      {queueStatus.current_users}/{queueStatus.max_users}
                    </span>
                  </div>
                  {queueStatus.queue_length > 0 && (
                    <div className="flex items-center gap-1.5 bg-orange-50 px-2 py-1 rounded-md">
                      <Clock className="w-3.5 h-3.5 text-ios-orange" />
                      <span className="text-ios-orange font-medium">
                        {queueStatus.queue_length} 排队
                      </span>
                    </div>
                  )}
                </div>
              )}
              
              <button
                onClick={handleLogout}
                className="text-ios-red text-[17px] hover:opacity-70 transition-opacity font-normal"
              >
                退出
              </button>
            </div>
          </div>
        </div>
      </nav>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* 左侧 - 输入区域 */}
          <div className="lg:col-span-2 space-y-6">
            
            {/* 说明卡片 */}
            <div className="bg-white rounded-2xl shadow-ios overflow-hidden">
              <div className="p-4 flex items-start gap-3 bg-blue-50/50">
                <Info className="w-5 h-5 text-ios-blue flex-shrink-0 mt-0.5" />
                <div className="text-[15px] text-black">
                  <p className="font-semibold mb-1 text-ios-blue">当前模式说明</p>
                  <p className="text-gray-700 leading-relaxed">
                    {processingMode === 'paper_polish' && '仅进行论文润色，提升文本的学术性和表达质量。'}
                    {processingMode === 'paper_enhance' && '直接进行原创性增强，跳过润色阶段，适合已经润色过的文本。'}
                    {processingMode === 'paper_polish_enhance' && '先进行论文润色，然后自动进行原创性增强，两阶段处理。'}
                    {processingMode === 'emotion_polish' && '专为感情文章设计，生成更自然、更具人性化的表达。'}
                  </p>
                </div>
              </div>
            </div>

            <div className="bg-white rounded-2xl shadow-ios p-5">
              <div className="h-[40px] flex items-center mb-2">
                <h2 className="text-[20px] font-bold text-black tracking-tight pl-1">
                  新建任务
                </h2>
              </div>

              <div className="mb-5">
                <label className="block text-[13px] font-medium text-ios-gray mb-2 ml-1 uppercase tracking-wide">
                  任务类型
                </label>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <button
                    type="button"
                    onClick={() => setTaskType('text')}
                    className={`text-left p-3.5 rounded-xl border transition-all ${
                      taskType === 'text'
                        ? 'bg-blue-50 border-ios-blue ring-1 ring-ios-blue/20'
                        : 'bg-white border-gray-200 hover:bg-gray-50'
                    }`}
                  >
                    <div className={`font-semibold text-[15px] ${taskType === 'text' ? 'text-ios-blue' : 'text-black'}`}>
                      文本优化
                    </div>
                    <div className="text-[13px] text-ios-gray mt-0.5">
                      粘贴文本后直接执行润色或增强
                    </div>
                  </button>
                  <button
                    type="button"
                    onClick={() => setTaskType('report')}
                    className={`text-left p-3.5 rounded-xl border transition-all ${
                      taskType === 'report'
                        ? 'bg-blue-50 border-ios-blue ring-1 ring-ios-blue/20'
                        : 'bg-white border-gray-200 hover:bg-gray-50'
                    }`}
                  >
                    <div className={`font-semibold text-[15px] ${taskType === 'report' ? 'text-ios-blue' : 'text-black'}`}>
                      报告驱动处理
                    </div>
                    <div className="text-[13px] text-ios-gray mt-0.5">
                      上传原文 DOCX + 报告 PDF 自动替换高风险片段
                    </div>
                  </button>
                </div>
              </div>

              {taskType === 'report' ? (
                <div className="space-y-4">
                  <div className="flex items-center justify-between gap-3 rounded-xl border border-blue-100 bg-blue-50/60 px-4 py-3">
                    <div>
                      <p className="text-[13px] font-semibold text-ios-blue">{LOCAL_BUILD_LABEL}</p>
                      <p className="text-[12px] text-ios-gray mt-0.5">
                        当前本地版已启用报告驱动并行处理，单次最多并行 5 块；每块内部阶段仍串行执行。
                      </p>
                    </div>
                    <div className="text-[12px] font-medium text-black whitespace-nowrap">
                      {REPORT_PROCESS_NOTE}
                    </div>
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    <div>
                      <label className="block text-[13px] font-medium text-ios-gray mb-2">原文 DOCX</label>
                      <input
                        type="file"
                        accept=".docx"
                        onChange={(e) => setThesisFile(e.target.files?.[0] || null)}
                        className="w-full text-[13px] bg-gray-50 rounded-xl px-3 py-2 border border-gray-200"
                      />
                      {thesisFile && (
                        <p className="mt-1 text-[12px] text-ios-gray">已选择: {thesisFile.name}</p>
                      )}
                    </div>
                    <div>
                      <label className="block text-[13px] font-medium text-ios-gray mb-2">查重报告 PDF</label>
                      <input
                        type="file"
                        accept=".pdf"
                        onChange={(e) => setReportFile(e.target.files?.[0] || null)}
                        className="w-full text-[13px] bg-gray-50 rounded-xl px-3 py-2 border border-gray-200"
                      />
                      {reportFile && (
                        <p className="mt-1 text-[12px] text-ios-gray">已选择: {reportFile.name}</p>
                      )}
                    </div>
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                    <div>
                      <label className="block text-[13px] font-medium text-ios-gray mb-2">AIGC 阈值 (%)</label>
                      <input
                        type="number"
                        min="0"
                        max="100"
                        value={threshold}
                        onChange={(e) => setThreshold(Number(e.target.value || 0))}
                        className="w-full px-3 py-2 bg-gray-50 rounded-xl border border-gray-200 text-[14px]"
                      />
                    </div>
                    <div>
                      <label className="block text-[13px] font-medium text-ios-gray mb-2">模式策略</label>
                      <select
                        value={modeStrategy}
                        onChange={(e) => handleModeStrategyChange(e.target.value)}
                        className="w-full px-3 py-2 bg-gray-50 rounded-xl border border-gray-200 text-[14px]"
                      >
                        <option value="auto">auto（自动）</option>
                        <option value="light">light（轻度）</option>
                        <option value="balanced">balanced（均衡）</option>
                        <option value="aggressive">aggressive（强改）</option>
                        <option value="emotion_polish">emotion_polish（感情润色）</option>
                        <option value="de_aigc_non_colloquial">降aigc非口语化</option>
                        <option value="custom">自定义</option>
                      </select>
                    </div>
                    <div>
                      <label className="block text-[13px] font-medium text-ios-gray mb-2">最大处理段数</label>
                      <input
                        type="number"
                        min="0"
                        value={maxSegments}
                        onChange={(e) => setMaxSegments(Number(e.target.value || 0))}
                        className="w-full px-3 py-2 bg-gray-50 rounded-xl border border-gray-200 text-[14px]"
                      />
                      <p className="mt-1 text-[11px] text-ios-gray">0 表示处理全部命中片段</p>
                    </div>
                  </div>

                  {modeStrategy === 'custom' && (
                    <div className="rounded-2xl border border-blue-100 bg-blue-50/40 p-4 space-y-4">
                      <div className="flex items-center justify-between gap-3">
                        <div>
                          <p className="text-[14px] font-semibold text-black">自定义阶段</p>
                          <p className="text-[12px] text-ios-gray mt-1">
                            每个命中段落会按阶段顺序处理。占位符使用 {REPORT_CUSTOM_STAGE_PLACEHOLDER}，未使用时默认追加在提示词末尾。
                          </p>
                        </div>
                        <button
                          type="button"
                          onClick={handleAddCustomStage}
                          className="px-3 py-2 rounded-xl bg-ios-blue text-white text-[13px] font-medium hover:opacity-90"
                        >
                          新增阶段
                        </button>
                      </div>

                      <div className="space-y-3">
                        {customStages.map((stage, index) => (
                          <div key={stage.id} className="rounded-2xl border border-white/80 bg-white p-4 space-y-3 shadow-sm">
                            <div className="flex items-center justify-between gap-3">
                              <p className="text-[14px] font-semibold text-black">阶段 {index + 1}</p>
                              {customStages.length > 1 && (
                                <button
                                  type="button"
                                  onClick={() => handleRemoveCustomStage(stage.id)}
                                  className="text-[12px] px-2.5 py-1.5 rounded-lg border border-red-200 text-red-500 hover:bg-red-50"
                                >
                                  删除阶段
                                </button>
                              )}
                            </div>

                            <div>
                              <label className="block text-[13px] font-medium text-ios-gray mb-2">阶段模式</label>
                              <select
                                value={stage.modeType}
                                onChange={(e) => handleUpdateCustomStage(stage.id, { modeType: e.target.value })}
                                className="w-full px-3 py-2 bg-gray-50 rounded-xl border border-gray-200 text-[14px]"
                              >
                                {REPORT_CUSTOM_STAGE_MODE_OPTIONS.map((option) => (
                                  <option key={option.value} value={option.value}>{option.label}</option>
                                ))}
                              </select>
                            </div>

                            {stage.modeType === 'custom' && (
                              <div>
                                <label className="block text-[13px] font-medium text-ios-gray mb-2">自定义提示词</label>
                                <textarea
                                  value={stage.customPrompt}
                                  onChange={(e) => handleUpdateCustomStage(stage.id, { customPrompt: e.target.value })}
                                  rows={4}
                                  placeholder={`请输入该阶段的提示词，可使用 ${REPORT_CUSTOM_STAGE_PLACEHOLDER} 指定文本插入位置`}
                                  className="w-full px-3 py-2 bg-gray-50 rounded-xl border border-gray-200 text-[14px] resize-y"
                                />
                              </div>
                            )}
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {reportSummary && (
                    <div className="bg-blue-50/60 border border-blue-100 rounded-xl p-3 text-[13px] text-ios-gray">
                      <p className="font-semibold text-ios-blue mb-1">处理结果摘要</p>
                      <p>阈值: {reportSummary.threshold}%</p>
                      <p>高风险片段: {reportSummary.highRiskCount}</p>
                      <p>目标片段: {reportSummary.targetCount}</p>
                      <p>匹配成功: {reportSummary.matchedCount}</p>
                      <p>已处理段数: {reportSummary.processedCount || '-'}</p>
                      <p>实际改写: {reportSummary.changedCount}</p>
                      <p>是否中断: {reportSummary.interrupted ? '是' : '否'}</p>
                      <p>策略统计: {reportSummary.modeCounts}</p>
                    </div>
                  )}

                  {reportJob && (
                    <div className="bg-gray-50 border border-gray-200 rounded-xl p-3 text-[13px] text-ios-gray">
                      <div className="flex items-center justify-between mb-2">
                        <p className="font-semibold text-black">任务进度</p>
                        <p className="text-ios-blue font-semibold">{(reportJob.progress || 0).toFixed(1)}%</p>
                      </div>
                      <div className="w-full bg-gray-200 rounded-full h-2 mb-2">
                        <div
                          className="bg-ios-blue h-2 rounded-full transition-all duration-300"
                          style={{ width: `${Math.max(0, Math.min(100, reportJob.progress || 0))}%` }}
                        />
                      </div>
                      <p>状态: {reportJob.status}</p>
                      <p>阶段: {reportJob.stage || '-'}</p>
                      <p>进度: {reportJob.processed || 0}/{reportJob.total || 0}</p>
                      <p className="mt-1">{reportJob.message || ''}</p>
                    </div>
                  )}

                  <div className="mt-2 flex justify-end">
                    <div className="flex items-center gap-3">
                      {(reportJob?.status === 'processing' || reportJob?.status === 'queued') && (
                        <button
                          onClick={handleStopReportProcess}
                          disabled={isReportStopping}
                          className="flex items-center gap-2 bg-red-500 hover:bg-red-600 disabled:bg-gray-300 disabled:cursor-not-allowed text-white font-semibold py-3 px-5 rounded-xl transition-all active:scale-[0.98] shadow-sm text-[15px]"
                        >
                          {isReportStopping ? '中断中...' : '中断并导出已处理文件'}
                        </button>
                      )}
                      {(reportJob?.status === 'completed' || reportJob?.status === 'stopped') && reportJob?.has_output && (
                        <button
                          onClick={handleManualDownloadReport}
                          disabled={isReportDownloading}
                          className="flex items-center gap-2 bg-emerald-600 hover:bg-emerald-700 disabled:bg-gray-300 disabled:cursor-not-allowed text-white font-semibold py-3 px-5 rounded-xl transition-all active:scale-[0.98] shadow-sm text-[15px]"
                        >
                          {isReportDownloading ? '下载中...' : '手动下载结果'}
                        </button>
                      )}
                      <button
                        onClick={handleReportProcess}
                        disabled={!thesisFile || !reportFile || isReportSubmitting || (reportJob?.status === 'processing' || reportJob?.status === 'queued')}
                        className="flex items-center gap-2 bg-ios-blue hover:bg-blue-600 disabled:bg-gray-300 disabled:cursor-not-allowed text-white font-semibold py-3 px-8 rounded-xl transition-all active:scale-[0.98] shadow-sm text-[17px]"
                      >
                        {isReportSubmitting ? (
                          <>
                            <div className="w-5 h-5 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                            处理中...
                          </>
                        ) : (
                          <>
                            <Upload className="w-5 h-5" />
                            上传并处理后下载
                          </>
                        )}
                      </button>
                    </div>
                  </div>
                </div>
              ) : (
                <>
              
              {/* 处理模式选择 - iOS Segmented Control Style */}
              <div className="mb-5">
                <label className="block text-[13px] font-medium text-ios-gray mb-2 ml-1 uppercase tracking-wide">
                  选择模式
                </label>
                <div className="space-y-3">
                  {[
                    { id: 'paper_polish', title: '论文润色', desc: '提升学术表达质量' },
                    { id: 'paper_enhance', title: '论文增强', desc: '直接提升原创性' },
                    { id: 'paper_polish_enhance', title: '润色 + 增强', desc: '两阶段完整处理' },
                    { id: 'emotion_polish', title: '感情文章润色', desc: '自然、人性化表达' }
                  ].map((mode) => (
                    <label
                      key={mode.id}
                      className={`flex items-center p-3.5 rounded-xl cursor-pointer transition-all border ${
                        processingMode === mode.id
                          ? 'bg-blue-50 border-ios-blue ring-1 ring-ios-blue/20'
                          : 'bg-white border-gray-200 hover:bg-gray-50'
                      }`}
                    >
                      <input
                        type="radio"
                        name="processingMode"
                        value={mode.id}
                        checked={processingMode === mode.id}
                        onChange={(e) => setProcessingMode(e.target.value)}
                        className="mr-3 w-5 h-5 text-ios-blue focus:ring-ios-blue border-gray-300"
                      />
                      <div>
                        <div className={`font-semibold text-[15px] ${processingMode === mode.id ? 'text-ios-blue' : 'text-black'}`}>
                          {mode.title}
                        </div>
                        <div className="text-[13px] text-ios-gray mt-0.5">
                          {mode.desc}
                        </div>
                      </div>
                    </label>
                  ))}
                </div>
              </div>
              
              <div className="relative">
                <textarea
                  value={text}
                  onChange={(e) => setText(e.target.value)}
                  placeholder="在此粘贴您的内容..."
                  className="w-full h-64 px-4 py-3 bg-gray-50 rounded-xl focus:bg-white focus:ring-2 focus:ring-ios-blue/20 transition-all text-[16px] leading-relaxed text-black placeholder-gray-400 border-none outline-none resize-none"
                />
                <div className="absolute bottom-3 right-3 text-[12px] text-ios-gray bg-white/80 px-2 py-1 rounded-md backdrop-blur-sm">
                  {text.length} 字
                </div>
              </div>
              
              <div className="mt-5 flex justify-end">
                <button
                  onClick={handleStartOptimization}
                  disabled={!text.trim() || activeSession || isSubmitting}
                  className="flex items-center gap-2 bg-ios-blue hover:bg-blue-600 disabled:bg-gray-300 disabled:cursor-not-allowed text-white font-semibold py-3 px-8 rounded-xl transition-all active:scale-[0.98] shadow-sm text-[17px]"
                >
                  {isSubmitting ? (
                    <>
                      <div className="w-5 h-5 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                      提交中...
                    </>
                  ) : (
                    <>
                      <Play className="w-5 h-5 fill-current" />
                      开始优化
                    </>
                  )}
                </button>
              </div>
                </>
              )}
            </div>

            {/* 活跃会话进度 */}
            {activeSession && currentActiveSessionData && (
              <div className="bg-white rounded-2xl shadow-ios p-5 border border-blue-100">
                <div className="flex items-center justify-between mb-4">
                  <h2 className="text-[17px] font-bold text-black flex items-center gap-2">
                    <div className="w-2 h-2 rounded-full bg-ios-blue animate-pulse" />
                    正在处理
                  </h2>
                  <span className="text-[13px] font-medium px-2 py-1 bg-blue-50 text-ios-blue rounded-md">
                    进行中
                  </span>
                </div>

                {(() => {
                  const session = currentActiveSessionData;
                  const getStageName = (stage) => {
                    if (stage === 'polish') return '论文润色';
                    if (stage === 'emotion_polish') return '感情文章润色';
                    if (stage === 'enhance') return '原创性增强';
                    return stage;
                  };
                  return (
                    <div className="space-y-4">
                      <div>
                        <div className="flex justify-between text-[13px] mb-2 font-medium">
                          <span className="text-ios-gray">
                            当前阶段: <span className="text-black">{getStageName(session.current_stage)}</span>
                          </span>
                          <span className="text-ios-blue">
                            {session.progress.toFixed(1)}%
                          </span>
                        </div>
                        <div className="w-full bg-gray-100 rounded-full h-2">
                          <div
                            className="bg-ios-blue h-2 rounded-full transition-all duration-500 ease-out shadow-[0_0_10px_rgba(0,122,255,0.3)]"
                            style={{ width: `${session.progress}%` }}
                          />
                        </div>
                      </div>

                      <div className="flex justify-between items-center text-[13px]">
                        <span className="text-ios-gray">
                          进度: <span className="font-medium text-black">{session.current_position + 1}</span> / {session.total_segments} 段
                        </span>

                        {session.status === 'queued' && queueStatus?.your_position && (
                          <div className="flex items-center gap-1.5 text-ios-orange">
                            <Clock className="w-3.5 h-3.5" />
                            <span>
                              排队第 {queueStatus.your_position} 位
                              (~{Math.ceil(queueStatus.estimated_wait_time / 60)}分)
                            </span>
                          </div>
                        )}
                      </div>
                    </div>
                  );
                })()}
              </div>
            )}
          </div>

          {/* 右侧 - 历史会话 */}
          <div className="space-y-6">
            <div className="bg-white rounded-2xl shadow-ios overflow-hidden flex flex-col h-[calc(100vh-140px)] sticky top-24">
              <div className="p-5 border-b border-gray-100 bg-white/50 backdrop-blur-sm z-10 h-[72px] flex items-center">
                <div className="flex items-center gap-2">
                  <History className="w-5 h-5 text-ios-gray" />
                  <h2 className="text-[20px] font-bold text-black tracking-tight">
                    历史记录
                  </h2>
                </div>
              </div>
              
              <div className="flex-1 overflow-y-auto p-3 space-y-3 custom-scrollbar h-full">
                {isLoadingSessions ? (
                  <div className="flex items-center justify-center py-12">
                    <div className="w-6 h-6 border-2 border-ios-gray/30 border-t-ios-gray rounded-full animate-spin" />
                  </div>
                ) : sessions.length === 0 ? (
                  <div className="text-center py-12 space-y-2">
                    <div className="w-12 h-12 bg-gray-50 rounded-full flex items-center justify-center mx-auto text-gray-300">
                      <History className="w-6 h-6" />
                    </div>
                    <p className="text-ios-gray text-sm">
                      暂无会话记录
                    </p>
                  </div>
                ) : (
                  sessions.map((session) => (
                    <SessionItem
                      key={session.id}
                      session={session}
                      activeSession={activeSession}
                      onView={handleViewSession}
                      onDelete={handleDeleteSession}
                      onRetry={handleRetrySegment}
                    />
                  ))
                )}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default WorkspacePage;
