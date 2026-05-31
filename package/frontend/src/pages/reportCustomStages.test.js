import test from 'node:test';
import assert from 'node:assert/strict';

import {
  createDefaultCustomStages,
  appendCustomStage,
  removeCustomStage,
  validateCustomStages,
  buildReportCustomStagesPayload,
} from './reportCustomStages.js';

test('createDefaultCustomStages returns one preset stage by default', () => {
  const stages = createDefaultCustomStages();
  assert.equal(stages.length, 1);
  assert.equal(stages[0].modeType, 'paper_polish');
  assert.equal(stages[0].customPrompt, '');
  assert.ok(stages[0].id);
});

test('buildReportCustomStagesPayload returns null for de_aigc_non_colloquial fixed strategy', () => {
  const stages = [
    { id: 'stage-1', modeType: 'paper_polish', customPrompt: '' },
    { id: 'stage-2', modeType: 'custom', customPrompt: 'custom {{text}}' },
  ];

  assert.equal(buildReportCustomStagesPayload('de_aigc_non_colloquial', stages), null);
});

test('appendCustomStage adds a new stage after existing ones', () => {
  const stages = appendCustomStage(createDefaultCustomStages());
  assert.equal(stages.length, 2);
  assert.equal(stages[1].id, 'stage-2');
  assert.equal(stages[1].modeType, 'paper_polish');
});

test('removeCustomStage keeps at least one stage', () => {
  const single = createDefaultCustomStages();
  assert.equal(removeCustomStage(single, single[0].id).length, 1);

  const stages = appendCustomStage(single);
  const result = removeCustomStage(stages, stages[0].id);
  assert.equal(result.length, 1);
  assert.equal(result[0].id, 'stage-2');
});

test('validateCustomStages rejects blank prompts for custom stages', () => {
  assert.equal(validateCustomStages(createDefaultCustomStages()).valid, true);

  const invalid = [
    { id: 'stage-1', modeType: 'custom', customPrompt: '   ' },
  ];
  const result = validateCustomStages(invalid);
  assert.equal(result.valid, false);
  assert.match(result.message, /提示词/);
});

test('buildReportCustomStagesPayload serializes stages only for custom mode strategy', () => {
  const stages = [
    { id: 'stage-1', modeType: 'paper_polish', customPrompt: '' },
    { id: 'stage-2', modeType: 'custom', customPrompt: '请处理 {{text}}' },
  ];

  assert.equal(buildReportCustomStagesPayload('auto', stages), null);

  const payload = buildReportCustomStagesPayload('custom', stages);
  assert.equal(typeof payload, 'string');

  const parsed = JSON.parse(payload);
  assert.deepEqual(parsed, stages);
});
