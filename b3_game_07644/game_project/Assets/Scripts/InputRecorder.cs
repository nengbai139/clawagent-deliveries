using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using UnityEngine;

namespace StarportWardens
{
    [Serializable]
    public class TraceFrameRecord
    {
        public int frame;
        public long timestamp_ms;
        public string file;
        public string sha256;
        public int wave;
        public int base_hp;
        public int gold;
        public int enemies_alive;
    }

    [Serializable]
    public class TraceResultRecord
    {
        public int frame;
        public long timestamp_ms;
        public string @event;
        public string detail;
    }

    [Serializable]
    public class TraceRecordingMeta
    {
        public int input_fps;
        public int frame_step_ms;
        public int input_frames;
        public long duration_ms;
        public int screenshot_interval_frames;
        public int screenshot_count;
        public int alignment_tolerance_frames;
        public float measured_max_error_frames;
    }

    [Serializable]
    public class TraceResultSummary
    {
        public string outcome;
        public int waves_completed;
        public int total_waves;
        public int enemies_spawned;
        public int enemies_defeated;
        public int enemies_leaked;
        public int base_hp_end;
        public int base_hp_max;
        public int gold_end;
        public int score;
        public long duration_ms;
    }

    [Serializable]
    public class TraceSummary
    {
        public string trace_id;
        public string scene;
        public string level_id;
        public string version;
        public TraceRecordingMeta recording;
        public TraceResultSummary result;
        public TraceFrameRecord[] frames;
        public TraceResultRecord[] results;
    }

    /// <summary>
    /// Records the three aligned trace elements required by the delivery:
    /// screen frames (frames/), operations (input_log.csv) and results (summary.json).
    /// Columns: timestamp_ms,frame,input_event,scene,version.
    /// </summary>
    public class InputRecorder : MonoBehaviour
    {
        private const string Header = "timestamp_ms,frame,input_event,scene,version";

        public bool IsRecording { get; private set; }

        private string _traceId;
        private string _scene;
        private string _version;
        private string _outputDir;
        private string _framesDir;
        private int _inputFps;
        private int _screenshotInterval;
        private int _tolerance;
        private int _frame;
        private long _startMs;
        private float _frameTimer;
        private readonly StringBuilder _csv = new StringBuilder();
        private readonly List<TraceFrameRecord> _frameRecords = new List<TraceFrameRecord>();
        private readonly List<TraceResultRecord> _resultRecords = new List<TraceResultRecord>();
        private GameLoop _loop;

        public void Begin(GameLoop loop, string traceId, string sceneName, string version, int inputFps, int screenshotIntervalFrames, int toleranceFrames)
        {
            _loop = loop;
            _traceId = traceId;
            _scene = sceneName;
            _version = version;
            _inputFps = inputFps;
            _screenshotInterval = screenshotIntervalFrames;
            _tolerance = toleranceFrames;
            _outputDir = Path.Combine(Application.persistentDataPath, "traces", traceId);
            _framesDir = Path.Combine(_outputDir, "frames");
            Directory.CreateDirectory(_framesDir);
            _frame = 0;
            _startMs = NowMs();
            _frameTimer = 0f;
            _csv.Length = 0;
            _csv.AppendLine(Header);
            _frameRecords.Clear();
            _resultRecords.Clear();
            IsRecording = true;
        }

        private void Update()
        {
            if (!IsRecording)
            {
                return;
            }

            float step = 1f / Mathf.Max(1, _inputFps);
            _frameTimer += Time.deltaTime;
            if (_frameTimer < step)
            {
                return;
            }

            _frameTimer -= step;
            string inputEvent = CurrentInputEvent();
            long timestamp = NowMs() - _startMs;
            _csv.Append(timestamp.ToString(CultureInfo.InvariantCulture)).Append(',')
                .Append(_frame.ToString(CultureInfo.InvariantCulture)).Append(',')
                .Append(inputEvent).Append(',')
                .Append(_scene).Append(',')
                .Append(_version).AppendLine();

            if (_frame % Mathf.Max(1, _screenshotInterval) == 0)
            {
                CaptureFrame(timestamp);
            }

            _frame++;
        }

        private string CurrentInputEvent()
        {
            if (Input.GetMouseButtonDown(0))
            {
                return "click";
            }

            if (Input.GetKeyDown(KeyCode.Space))
            {
                return "start_wave";
            }

            return "none";
        }

        private void CaptureFrame(long timestamp)
        {
            string fileName = "frame_" + _frameRecords.Count.ToString("D4") + ".png";
            string fullPath = Path.Combine(_framesDir, fileName);
            ScreenCapture.CaptureScreenshot(fullPath);
            _frameRecords.Add(new TraceFrameRecord
            {
                frame = _frame,
                timestamp_ms = timestamp,
                file = "frames/" + fileName,
                sha256 = ComputeFileSha256(fullPath),
                wave = _loop != null ? _loop.CurrentWave : 0,
                base_hp = _loop != null ? _loop.BaseHp : 0,
                gold = _loop != null ? _loop.Gold : 0,
                enemies_alive = _loop != null ? _loop.Enemies.Count : 0
            });
        }

        public void AddResult(string eventName, string detail)
        {
            if (!IsRecording)
            {
                return;
            }

            _resultRecords.Add(new TraceResultRecord
            {
                frame = _frame,
                timestamp_ms = NowMs() - _startMs,
                @event = eventName,
                detail = detail
            });
        }

        public void Complete(string outcome, int wavesCompleted, int totalWaves)
        {
            if (!IsRecording)
            {
                return;
            }

            IsRecording = false;
            File.WriteAllText(Path.Combine(_outputDir, "input_log.csv"), _csv.ToString(), Encoding.UTF8);

            float stepMs = 1000f / Mathf.Max(1, _inputFps);
            float maxError = 0f;
            for (int i = 0; i < _frameRecords.Count; i++)
            {
                float error = Mathf.Abs(_frameRecords[i].timestamp_ms - _frameRecords[i].frame * stepMs) / stepMs;
                if (error > maxError) maxError = error;
            }

            TraceSummary summary = new TraceSummary
            {
                trace_id = _traceId,
                scene = _scene,
                level_id = _loop != null && _loop.Level != null ? _loop.Level.level_id : string.Empty,
                version = _version,
                recording = new TraceRecordingMeta
                {
                    input_fps = _inputFps,
                    frame_step_ms = Mathf.RoundToInt(stepMs),
                    input_frames = _frame,
                    duration_ms = _frameRecords.Count > 0 ? _frameRecords[_frameRecords.Count - 1].timestamp_ms : 0,
                    screenshot_interval_frames = _screenshotInterval,
                    screenshot_count = _frameRecords.Count,
                    alignment_tolerance_frames = _tolerance,
                    measured_max_error_frames = maxError
                },
                result = new TraceResultSummary
                {
                    outcome = outcome,
                    waves_completed = wavesCompleted,
                    total_waves = totalWaves,
                    enemies_spawned = _loop != null ? _loop.EnemiesDefeated + _loop.EnemiesLeaked : 0,
                    enemies_defeated = _loop != null ? _loop.EnemiesDefeated : 0,
                    enemies_leaked = _loop != null ? _loop.EnemiesLeaked : 0,
                    base_hp_end = _loop != null ? _loop.BaseHp : 0,
                    base_hp_max = _loop != null && _loop.Level != null ? _loop.Level.base_hp : 0,
                    gold_end = _loop != null ? _loop.Gold : 0,
                    score = _loop != null ? _loop.Score : 0,
                    duration_ms = _frameRecords.Count > 0 ? _frameRecords[_frameRecords.Count - 1].timestamp_ms : 0
                },
                frames = _frameRecords.ToArray(),
                results = _resultRecords.ToArray()
            };
            File.WriteAllText(Path.Combine(_outputDir, "summary.json"), JsonUtility.ToJson(summary, true), Encoding.UTF8);
        }

        private static long NowMs()
        {
            return DateTimeOffset.UtcNow.ToUnixTimeMilliseconds();
        }

        private static string ComputeFileSha256(string path)
        {
            if (!File.Exists(path))
            {
                return string.Empty;
            }

            using (System.Security.Cryptography.SHA256 sha = System.Security.Cryptography.SHA256.Create())
            using (FileStream stream = File.OpenRead(path))
            {
                byte[] hash = sha.ComputeHash(stream);
                return BitConverter.ToString(hash).Replace("-", string.Empty).ToLowerInvariant();
            }
        }
    }
}
