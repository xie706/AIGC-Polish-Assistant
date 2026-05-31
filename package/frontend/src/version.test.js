import test from 'node:test';
import assert from 'node:assert/strict';

import {
  LOCAL_BUILD_VERSION,
  LOCAL_BUILD_LABEL,
  REPORT_PROCESS_PARALLELISM,
  REPORT_PROCESS_NOTE,
} from './version.js';

test('local build metadata exposes a visible version label and report parallelism note', () => {
  assert.equal(LOCAL_BUILD_VERSION, '2.5.4');
  assert.equal(LOCAL_BUILD_LABEL, 'Local v2.5.4');
  assert.equal(REPORT_PROCESS_PARALLELISM, 5);
  assert.equal(REPORT_PROCESS_NOTE, 'Report parallel x5');
});
