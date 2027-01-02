using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;

namespace B3MobileTraces
{
    /// <summary>
    /// 采集移动端触控操作并按固定帧间隔写入 inputs_XX.json。
    /// 轨迹三要素之一（操作）：frame_no 与录制画面同一帧号来源（Time.frameCount），
    /// timestamp_ms 由帧号按固定 fps 换算，保证与 mp4 帧号对齐偏差 &lt;= 1000/fps 毫秒。
    /// </summary>
    [DisallowMultipleComponent]
    public class PlayerTrace : MonoBehaviour
    {
        [Header("录制口径（可在 Inspector 调整）")]
        [Tooltip("单条轨迹最短时长（秒），不足则标记 completed=false")]
        public float requiredDurationSeconds = 90f;

        [Tooltip("轨迹帧率，必须与录制视频帧率一致")]
        public int targetFps = 30;

        [Tooltip("固定采样间隔（帧）：每隔 N 帧采样一次触控")]
        public int sampleIntervalFrames = 10;

        [Tooltip("输出目录（默认 Application.persistentDataPath/traces）")]
        public string outputDirectory = "";

        public int ReferenceWidth = 1080;
        public int ReferenceHeight = 1920;

        [Header("状态（只读）")]
        public bool IsRecording { get; private set; }
        public bool Completed { get; private set; }
        public int TraceIndex { get; private set; } = 1;

        /// <summary>录制达到 requiredDurationSeconds 后触发，供 GameController 落盘 result_XX.json。</summary>
        public event Action OnRecordingCompleted;

        [Serializable]
        public class TraceEventItem
        {
            public int seq;
            public int frame_no;
            public long timestamp_ms;
            public string action;
            public float x;
            public float y;
            public float end_x;
            public float end_y;
        }

        [Serializable]
        private class InputsDocument
        {
            public string trace_id;
            public string version;
            public string scene;
            public string scene_en;
            public string difficulty;
            public string platform;
            public string orientation;
            public ResolutionInfo resolution;
            public int fps;
            public int duration_ms;
            public int sample_interval_frames;
            public int required_duration_ms;
            public bool completed;
            public List<TraceEventItem> events = new List<TraceEventItem>();
        }

        [Serializable]
        private class ResolutionInfo
        {
            public int width;
            public int height;
        }

        private readonly List<TraceEventItem> _events = new List<TraceEventItem>();
        private InputsDocument _document;
        private int _startFrame;
        private int _lastSampleFrame;
        private bool _touchActive;
        private Vector2 _gestureStart;
        private int _sequence;
        private bool _hasWritten;

        public void BeginRecording(int traceIndex, string sceneEn)
        {
            if (IsRecording)
            {
                Debug.LogWarning("PlayerTrace: 已在录制中，忽略重复 BeginRecording。");
                return;
            }

            if (targetFps <= 0)
            {
                throw new ArgumentOutOfRangeException(nameof(targetFps), "targetFps 必须大于 0");
            }
            if (sampleIntervalFrames <= 0)
            {
                throw new ArgumentOutOfRangeException(nameof(sampleIntervalFrames), "sampleIntervalFrames 必须大于 0");
            }
            if (requiredDurationSeconds <= 0f)
            {
                throw new ArgumentOutOfRangeException(nameof(requiredDurationSeconds), "requiredDurationSeconds 必须大于 0");
            }

            TraceIndex = traceIndex;
            _events.Clear();
            _sequence = 0;
            _touchActive = false;
            _hasWritten = false;
            Completed = false;
            _startFrame = Time.frameCount;
            _lastSampleFrame = _startFrame - sampleIntervalFrames;

            _document = new InputsDocument
            {
                trace_id = string.Format("trace_{0:00}", traceIndex),
                version = Application.version,
                scene = UnityEngine.SceneManagement.SceneManager.GetActiveScene().name,
                scene_en = string.IsNullOrEmpty(sceneEn) ? "SampleScene" : sceneEn,
                difficulty = "expert",
                platform = "mobile",
                orientation = "portrait",
                resolution = new ResolutionInfo { width = ReferenceWidth, height = ReferenceHeight },
                fps = targetFps,
                duration_ms = Mathf.RoundToInt(requiredDurationSeconds * 1000f),
                sample_interval_frames = sampleIntervalFrames,
                required_duration_ms = Mathf.RoundToInt(requiredDurationSeconds * 1000f),
                completed = false,
                events = _events,
            };
            IsRecording = true;
        }

        private void Update()
        {
            if (!IsRecording)
            {
                return;
            }

            int currentFrame = Time.frameCount;
            long elapsedMs = FrameToMilliseconds(currentFrame - _startFrame);
            if (elapsedMs >= _document.required_duration_ms)
            {
                StopRecording();
                return;
            }

            if (currentFrame - _lastSampleFrame >= sampleIntervalFrames)
            {
                _lastSampleFrame = currentFrame;
                SampleTouch(currentFrame);
            }
        }

        private void SampleTouch(int currentFrame)
        {
            if (Input.touchCount <= 0)
            {
                _touchActive = false;
                return;
            }

            Touch touch = Input.GetTouch(0);
            TraceEventItem item = new TraceEventItem
            {
                seq = ++_sequence,
                frame_no = currentFrame,
                timestamp_ms = FrameToMilliseconds(currentFrame - _startFrame),
                action = ResolveAction(touch),
                x = ToReferenceX(touch.position.x),
                y = ToReferenceY(touch.position.y),
            };

            if (touch.phase == TouchPhase.Began)
            {
                _touchActive = true;
                _gestureStart = touch.position;
            }

            if (item.action == "swipe")
            {
                Vector2 start = _touchActive ? _gestureStart : touch.position;
                item.end_x = ToReferenceX(start.x);
                item.end_y = ToReferenceY(start.y);
            }

            if (touch.phase == TouchPhase.Ended || touch.phase == TouchPhase.Canceled)
            {
                _touchActive = false;
            }

            _events.Add(item);
        }

        private static string ResolveAction(Touch touch)
        {
            if (touch.phase == TouchPhase.Moved)
            {
                return "swipe";
            }
            if (touch.phase == TouchPhase.Began)
            {
                return "tap";
            }
            return "hold";
        }

        private float ToReferenceX(float screenX)
        {
            if (Screen.width <= 0)
            {
                return 0f;
            }
            return Mathf.Clamp(screenX * ReferenceWidth / Screen.width, 0f, ReferenceWidth - 1f);
        }

        private float ToReferenceY(float screenY)
        {
            if (Screen.height <= 0)
            {
                return 0f;
            }
            return Mathf.Clamp(screenY * ReferenceHeight / Screen.height, 0f, ReferenceHeight - 1f);
        }

        private long FrameToMilliseconds(int framesSinceStart)
        {
            return (long)Math.Round(framesSinceStart * 1000.0 / targetFps);
        }

        /// <summary>
        /// 手动结束或满 90 秒自动结束。未满 requiredDurationSeconds 时 completed=false，
        /// 仍落盘以便排查不完整文件（与 STRUCTURE.md 口径一致）。
        /// </summary>
        public void StopRecording()
        {
            if (!IsRecording)
            {
                return;
            }
            IsRecording = false;

            int elapsedFrames = Time.frameCount - _startFrame;
            long elapsedMs = FrameToMilliseconds(elapsedFrames);
            bool reachedRequired = elapsedMs >= _document.required_duration_ms;
            Completed = reachedRequired;
            _document.completed = reachedRequired;

            WriteInputsFile();

            if (reachedRequired && !_hasWritten)
            {
                _hasWritten = true;
                OnRecordingCompleted?.Invoke();
            }
        }

        private string ResolveOutputDirectory()
        {
            if (!string.IsNullOrEmpty(outputDirectory))
            {
                return outputDirectory;
            }
            return Path.Combine(Application.persistentDataPath, "traces");
        }

        private void WriteInputsFile()
        {
            string directory = ResolveOutputDirectory();
            Directory.CreateDirectory(directory);
            string path = Path.Combine(directory, string.Format("inputs_{0:00}.json", TraceIndex));
            File.WriteAllText(path, JsonUtility.ToJson(_document, true));
        }

        public int RecordedEventCount
        {
            get { return _events.Count; }
        }
    }
}
