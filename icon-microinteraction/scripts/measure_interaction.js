#!/usr/bin/env node
/* Quantitative measurement for task #02703.
 *
 * Runs the real interactions.js state machine three times with real timers:
 *   - long-press total duration = pointerdown -> bounceEnd (3 runs, median)
 *   - 100 consecutive event-loop frame intervals (P95 = 95th ascending value)
 *   - abnormal frame count (interval > 1200ms) + state-machine errors / frames
 *
 * Usage (from icon-microinteraction/):
 *   node scripts/measure_interaction.js
 *   node scripts/measure_interaction.js --json
 */
'use strict';

const path = require('path');
const lib = require(path.join(__dirname, '..', 'solution', 'interactions.js'));

const { IconStateMachine, FrameProbe, CONFIG, median, summarizeFrames } = lib;

function wait(ms) {
  return new Promise(function (resolve) { setTimeout(resolve, ms); });
}

async function runLongPress() {
  const machine = new IconStateMachine({ id: 'star' });
  machine.pointerEnter();
  machine.pointerDown();
  await wait(CONFIG.LONG_PRESS_MS + 30);
  const atLongPress = { state: machine.state, selected: machine.selected };
  machine.pointerUp();
  await wait(CONFIG.BOUNCE_MS + 80);

  const events = machine.events.map(function (e) { return e.type; });
  return {
    durationMs: machine.lastDurations.length ? machine.lastDurations[0] : null,
    atLongPress: atLongPress,
    stateAfter: machine.state,
    selectedAfter: machine.selected,
    errorCount: machine.errorCount,
    events: events,
    noClickAfterLongPress: events.indexOf('click') === -1
  };
}

async function sampleFrames(n) {
  const probe = new FrameProbe({ limit: n });
  probe.tick();
  for (let i = 0; i < n; i += 1) {
    await new Promise(function (resolve) { setImmediate(resolve); });
    probe.tick();
  }
  return probe.summary();
}

async function main() {
  const jsonOnly = process.argv.indexOf('--json') !== -1;

  const runs = [];
  for (let i = 0; i < 3; i += 1) {
    runs.push(await runLongPress());
  }
  const durations = runs.map(function (r) { return r.durationMs; });
  const longPressMedianMs = median(durations);
  const frames = await sampleFrames(CONFIG.FRAME_SAMPLE_SIZE);
  const machineErrorCount = runs.reduce(function (acc, r) { return acc + r.errorCount; }, 0);

  const totalFrames = frames.count;
  const abnormalFrames = frames.abnormalFrames + machineErrorCount;
  const errorRate = totalFrames > 0 ? abnormalFrames / totalFrames : 0;

  const checks = {
    threeRunsCaptured: durations.length === 3 && durations.every(function (d) { return typeof d === 'number' && d > 0; }),
    longPressMedianAtLeastThreshold:
      longPressMedianMs !== null && longPressMedianMs >= CONFIG.MEDIAN_THRESHOLD_MS,
    longPressNoClick: runs.every(function (r) { return r.noClickAfterLongPress; }),
    longPressSelectedReset: runs.every(function (r) { return r.selectedAfter === false; }),
    frameSampleSize: frames.count === CONFIG.FRAME_SAMPLE_SIZE,
    p95AtMostThreshold: frames.p95Ms <= CONFIG.P95_THRESHOLD_MS,
    errorRateAtMostMax: errorRate <= CONFIG.MAX_ERROR_RATE
  };
  const passed = Object.keys(checks).every(function (k) { return checks[k] === true; });

  const result = {
    measuredAt: new Date().toISOString(),
    environment: {
      node: process.version,
      platform: process.platform + '-' + process.arch
    },
    config: {
      longPressMs: CONFIG.LONG_PRESS_MS,
      bounceMs: CONFIG.BOUNCE_MS,
      frameSampleSize: CONFIG.FRAME_SAMPLE_SIZE,
      medianThresholdMs: CONFIG.MEDIAN_THRESHOLD_MS,
      p95ThresholdMs: CONFIG.P95_THRESHOLD_MS,
      abnormalFrameMs: CONFIG.ABNORMAL_FRAME_MS,
      maxErrorRate: CONFIG.MAX_ERROR_RATE
    },
    longPressRunsMs: durations,
    longPressMedianMs: longPressMedianMs,
    frames: frames,
    machineErrorCount: machineErrorCount,
    abnormalFrames: abnormalFrames,
    errorRate: errorRate,
    checks: checks,
    passed: passed
  };

  if (jsonOnly) {
    console.log(JSON.stringify(result, null, 2));
  } else {
    console.log('longPressRunsMs =', JSON.stringify(durations));
    console.log('longPressMedianMs =', longPressMedianMs, '(threshold >=', CONFIG.MEDIAN_THRESHOLD_MS + 'ms)');
    console.log('frames.count =', frames.count, 'frames.p95Ms =', frames.p95Ms, '(threshold <=', CONFIG.P95_THRESHOLD_MS + 'ms)');
    console.log('abnormalFrames =', abnormalFrames, 'errorRate =', errorRate);
    console.log('passed =', passed);
  }
  process.exitCode = passed ? 0 : 1;
}

main().catch(function (err) {
  console.error(err && err.stack ? err.stack : String(err));
  process.exitCode = 1;
});
