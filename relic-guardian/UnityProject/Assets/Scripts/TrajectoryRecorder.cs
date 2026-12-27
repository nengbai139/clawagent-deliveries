using System;
using System.Globalization;
using System.IO;
using UnityEngine;

namespace RelicGuardian
{
    /// <summary>
    /// 游玩轨迹采集：每帧记录 Unix 毫秒时间戳、画面帧号、操作键值、结果状态，
    /// 并附带版本号与场景名。三列（时间戳/帧号/操作键值）任一为空则不写入；
    /// 满足 flushEveryRows 或退出应用时落盘到 Trajectories/session_XX.csv。
    /// </summary>
    public class TrajectoryRecorder : MonoBehaviour
    {
        private const string CsvHeader = "timestamp_ms,frame_no,input_key,result,version,scene";
        private const string FilePrefix = "session_";
        private const string FileSuffix = ".csv";
        private const string FallbackInputKey = "Idle";

        private LevelManager _manager;
        private RecordingSettings _settings;
        private StreamWriter _writer;
        private bool _closed;
        private int _rowsSinceFlush;
        private long _lastTimestampMs;

        public string CurrentFile { get; private set; } = string.Empty;
        public int RowsWritten { get; private set; }

        private void Start()
        {
            _manager = LevelManager.Instance != null
                ? LevelManager.Instance
                : FindObjectOfType<LevelManager>();
            if (_manager == null)
            {
                Debug.LogError("TrajectoryRecorder requires a LevelManager in the scene.");
                enabled = false;
                return;
            }
            _settings = GameConfig.Current.recording;
            if (!OpenSessionFile())
            {
                enabled = false;
            }
        }

        private void LateUpdate()
        {
            if (_closed || _manager == null || _writer == null)
            {
                return;
            }

            long timestampMs = DateTimeOffset.UtcNow.ToUnixTimeMilliseconds();
            if (timestampMs <= _lastTimestampMs)
            {
                timestampMs = _lastTimestampMs + 1;
            }

            int frameNo = Time.frameCount;
            PlayerController player = FindObjectOfType<PlayerController>();
            string inputKey = player == null ? FallbackInputKey : player.LastInputKey;
            if (string.IsNullOrWhiteSpace(inputKey))
            {
                return;
            }
            if (frameNo <= 0 || timestampMs <= 0)
            {
                return;
            }

            string result = _manager.ConsumeResultStatus();
            if (string.IsNullOrWhiteSpace(result))
            {
                return;
            }
            string version = _manager.Version;
            string scene = _manager.SceneName;
            if (string.IsNullOrWhiteSpace(version) || string.IsNullOrWhiteSpace(scene))
            {
                return;
            }

            _writer.WriteLine(string.Join(
                ",",
                timestampMs.ToString(CultureInfo.InvariantCulture),
                frameNo.ToString(CultureInfo.InvariantCulture),
                inputKey,
                result,
                version,
                scene));
            _lastTimestampMs = timestampMs;
            RowsWritten++;
            _rowsSinceFlush++;
            if (_rowsSinceFlush >= _settings.flushEveryRows)
            {
                Flush();
            }
        }

        private void OnApplicationQuit()
        {
            FlushAndClose();
        }

        private void OnDestroy()
        {
            FlushAndClose();
        }

        private bool OpenSessionFile()
        {
            string directory = Path.GetFullPath(Path.Combine(Application.dataPath, _settings.trajectoryDir));
            Directory.CreateDirectory(directory);
            int nextIndex = FindNextSessionIndex(directory);
            if (nextIndex > _settings.maxSessionFiles)
            {
                Debug.LogError("Trajectory session limit reached (" + _settings.maxSessionFiles + ").");
                return false;
            }
            string fileName = FilePrefix + nextIndex.ToString("D2", CultureInfo.InvariantCulture) + FileSuffix;
            CurrentFile = Path.Combine(directory, fileName);
            _writer = new StreamWriter(CurrentFile, append: false, new UTF8Encoding(encoderShouldEmitUTF8Identifier: false));
            _writer.WriteLine(CsvHeader);
            _closed = false;
            return true;
        }

        private static int FindNextSessionIndex(string directory)
        {
            int maxIndex = 0;
            string[] existing = Directory.GetFiles(directory, FilePrefix + "*" + FileSuffix);
            foreach (string path in existing)
            {
                string name = Path.GetFileNameWithoutExtension(path);
                string digits = name.Substring(FilePrefix.Length);
                int parsed;
                if (int.TryParse(digits, NumberStyles.Integer, CultureInfo.InvariantCulture, out parsed))
                {
                    if (parsed > maxIndex)
                    {
                        maxIndex = parsed;
                    }
                }
            }
            return maxIndex + 1;
        }

        private void Flush()
        {
            if (_writer == null)
            {
                return;
            }
            _writer.Flush();
            _rowsSinceFlush = 0;
        }

        private void FlushAndClose()
        {
            if (_closed)
            {
                return;
            }
            _closed = true;
            if (_writer == null)
            {
                return;
            }
            _writer.Flush();
            _writer.Dispose();
            _writer = null;
        }
    }
}
