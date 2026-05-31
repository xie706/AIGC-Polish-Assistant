export const REPORT_CUSTOM_STAGE_PLACEHOLDER = '{{text}}';

export const REPORT_CUSTOM_STAGE_MODE_OPTIONS = [
  { value: 'paper_polish', label: '文本润色' },
  { value: 'paper_enhance', label: '原创增强' },
  { value: 'paper_polish_enhance', label: '润色 + 增强' },
  { value: 'emotion_polish', label: '情感润色' },
  { value: 'custom', label: '自定义提示词' },
];

export function createCustomStage(index = 0) {
  return {
    id: `stage-${index + 1}`,
    modeType: 'paper_polish',
    customPrompt: '',
  };
}

export function createDefaultCustomStages() {
  return [createCustomStage(0)];
}

export function appendCustomStage(stages = []) {
  return [...stages, createCustomStage(stages.length)];
}

export function removeCustomStage(stages = [], stageId) {
  if (!Array.isArray(stages) || stages.length <= 1) {
    return createDefaultCustomStages();
  }

  const nextStages = stages.filter((stage) => stage.id !== stageId);
  return nextStages.length > 0 ? nextStages : createDefaultCustomStages();
}

export function updateCustomStage(stages = [], stageId, patch = {}) {
  return stages.map((stage) => (
    stage.id === stageId
      ? {
          ...stage,
          ...patch,
        }
      : stage
  ));
}

export function validateCustomStages(stages = []) {
  if (!Array.isArray(stages) || stages.length === 0) {
    return { valid: false, message: '至少需要一个处理阶段' };
  }

  for (const stage of stages) {
    if (stage.modeType === 'custom' && !String(stage.customPrompt || '').trim()) {
      return { valid: false, message: '自定义阶段提示词不能为空' };
    }
  }

  return { valid: true, message: '' };
}

export function buildReportCustomStagesPayload(modeStrategy, stages = []) {
  if (modeStrategy !== 'custom') {
    return null;
  }

  return JSON.stringify(stages.map((stage) => ({
    id: stage.id,
    modeType: stage.modeType,
    customPrompt: stage.customPrompt || '',
  })));
}
