using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace B3MobileTraces
{
    /// <summary>
    /// 游玩轨迹控制：启动/结束录制，逐条收集操作结果，计算错误率与 P95，并写入 result_XX.json。
    /// 版本号取自 Application.version（PlayerSettings.bundleVersion），场景名取自当前活动场景，
    /// 确保 result 与评审、TRACE_LABEL 的版本/场景口径一致。
    /// </summary>
    public class GameController : MonoBehaviour
    {
        public PlayerTrace playerTrace;

        [Header("本局入口")]
        [Tooltip("trace_XX 的序号（1..12）")]
        public int traceIndex = 1;

        [Tooltip("场景代号，写入 inputs/result 的 scene_en")]
        public string sceneEn = "MinecartCorridor";

        [Header("操作判定口径")]
        public int viewportWidth = 1080;
        public int viewportHeight = 1920;
        public int minHoldMs = 50;
        public int maxHoldMs = 2000;

        [Header("状态（只读）")]
        public bool TraceFinished { get; private set; }

        public const int ResultOk = 0;
        public const int ResultInvalidTap = 101;
        public const int ResultOutOfBounds = 102;
        public const int ResultTimeout = 103;

        [Serializable]
        public class OperationResult
        {
            public int seq;
            public int frame_no;
            public long timestamp_ms;
            public string action;
            public int result;
            public int duration_ms;
        }

        [Serializable]
        private class ResultCodeEntry
        {
            public int code;
            public string label;
        }

        [Serializable]
        private class ResultDocument
        {
            public string trace_id;
            public string version;
            public string scene;
            public string scene_en;
            public string trace_file;
            public string inputs_file;
            public int fps;
            public int duration_ms;
            public int result_initial;
            public int total_operations;
            public int error_count;
            public float error_rate;
            public int p95_latency_ms;
            public OperationResult[] operations;
            public ResultCodeEntry[] result_codes;
        }

        private readonly List<OperationResult> _operationResults = new List<OperationResult>();
        private int _lastEventFrame;
        private bool _started;

        private void Start()
        {
            if (playerTrace == null)
            {
                Debug.LogError("GameController: 未绑定 PlayerTrace，无法开始录制。");
                enabled = false;
                return;
            }

            _operationResults.Clear();
            _lastEventFrame = 0;
            TraceFinished = false;
            playerTrace.OnRecordingCompleted += HandleRecordingCompleted;
            _started = true;
            playerTrace.BeginRecording(traceIndex, sceneEn);
        }

        private void OnDestroy()
        {
            if (playerTrace != null)
            {
                playerTrace.OnRecordingCompleted -= HandleRecordingCompleted;
            }
        }

        /// <summary>供未来接入游戏逻辑调用：记录一次操作结果（result 初始为 0）。</summary>
        public OperationResult RecordOperation(
            int seq,
            int frameNo,
            long timestampMs,
            string action,
            float x,
            float y,
            int durationMs)
        {
            int result = EvaluateResult(action, x, y, durationMs);
            OperationResult item = new OperationResult
            {
                seq = seq,
                frame_no = frameNo,
                timestamp_ms = timestampMs,
                action = action,
                result = result,
                duration_ms = durationMs,
            };
            _operationResults.Add(item);
            _lastEventFrame = frameNo;
            return item;
        }

        /// <summary>
        /// 操作有效性判定：result 初始为 0；动作非法或过短 =&gt; 101，
        /// 坐标越界 =&gt; 102，长按超时 =&gt; 103。越界优先于无效点击。
        /// </summary>
        public int EvaluateResult(string action, float x, float y, int durationMs)
        {
            if (x < 0f || x >= viewportWidth || y < 0f || y >= viewportHeight)
            {
                return ResultOutOfBounds;
            }
            if (action != "tap" && action != "swipe" && action != "hold")
            {
                return ResultInvalidTap;
            }
            if (durationMs < minHoldMs)
            {
                return ResultInvalidTap;
            }
            if (action == "hold" && durationMs > maxHoldMs)
            {
                return ResultTimeout;
            }
            return ResultOk;
        }

        private void HandleRecordingCompleted()
        {
            TraceFinished = true;
            WriteResultFile();
        }

        private void WriteResultFile()
        {
            int total = _operationResults.Count;
            int errorCount = 0;
            int[] durations = new int[total];
            for (int i = 0; i < total; i++)
            {
                OperationResult op = _operationResults[i];
                if (op.result != ResultOk)
                {
                    errorCount++;
                }
                durations[i] = op.duration_ms;
            }
            Array.Sort(durations);

            int p95 = p95LatencyMs(durations);
            ResultDocument document = new ResultDocument
            {
                trace_id = string.Format("trace_{0:00}", traceIndex),
                version = Application.version,
                scene = SceneManager.GetActiveScene().name,
                scene_en = sceneEn,
                trace_file = string.Format("trace_{0:00}.mp4", traceIndex),
                inputs_file = string.Format("inputs_{0:00}.json", traceIndex),
                fps = playerTrace != null ? playerTrace.targetFps : 30,
                duration_ms = Mathf.RoundToInt(
                    (playerTrace != null ? playerTrace.requiredDurationSeconds : 90f) * 1000f),
                result_initial = ResultOk,
                total_operations = total,
                error_count = errorCount,
                error_rate = total > 0 ? (float)errorCount / total : 0f,
                p95_latency_ms = p95,
                operations = _operationResults.ToArray(),
                result_codes = BuildResultCodes(),
            };

            string directory = ResolveDirectory();
            Directory.CreateDirectory(directory);
            string path = Path.Combine(directory, string.Format("result_{0:00}.json", traceIndex));
            File.WriteAllText(path, JsonUtility.ToJson(document, true));
        }

        /// <summary>P95 口径：升序排序后取第 ceil(n * 0.95) 位（1-based）。</summary>
        public static int p95LatencyMs(int[] sortedDurations)
        {
            if (sortedDurations == null || sortedDurations.Length == 0)
            {
                return 0;
            }
            int position = Mathf.CeilToInt(sortedDurations.Length * 0.95f);
            if (position < 1)
            {
                position = 1;
            }
            if (position > sortedDurations.Length)
            {
                position = sortedDurations.Length;
            }
            return sortedDurations[position - 1];
        }

        private static ResultCodeEntry[] BuildResultCodes()
        {
            return new[]
            {
                new ResultCodeEntry { code = ResultOk, label = "成功" },
                new ResultCodeEntry { code = ResultInvalidTap, label = "无效点击" },
                new ResultCodeEntry { code = ResultOutOfBounds, label = "越界操作" },
                new ResultCodeEntry { code = ResultTimeout, label = "操作超时" },
            };
        }

        private string ResolveDirectory()
        {
            if (playerTrace != null && !string.IsNullOrEmpty(playerTrace.outputDirectory))
            {
                return playerTrace.outputDirectory;
            }
            return Path.Combine(Application.persistentDataPath, "traces");
        }

        /// <summary>供外部游戏逻辑查询最近一次操作帧号，避免结果与输入错位。</summary>
        public int LastEventFrame
        {
            get { return _lastEventFrame; }
        }
    }
}
