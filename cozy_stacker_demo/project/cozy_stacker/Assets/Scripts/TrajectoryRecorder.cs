using System.IO;
using System.Text;
using UnityEngine;

namespace CozyStacker
{
    /// <summary>
    /// 固定 30fps 采样，将 frame_ms,level_id,scene,action,result 写入 CSV。
    /// 帧号溢出（超过 900 帧）时停止记录并标记 pending。
    /// </summary>
    public class TrajectoryRecorder : MonoBehaviour
    {
        public const string CsvHeader = "frame_ms,level_id,scene,action,result";
        public const int Fps = LevelDefinition.Fps;
        public const int MaxFrames = LevelDefinition.TotalDeliveredFrames;
        public const string OverflowMarker = "pending";

        public string outputRelativePath = "trajectory/cozy_stacker_trajectory.csv";

        private StreamWriter writer;
        private int frameIndex;
        private bool overflow;

        public void OpenWriter(string outputPath)
        {
            CloseWriter();
            string directory = Path.GetDirectoryName(outputPath);
            if (!string.IsNullOrEmpty(directory))
            {
                Directory.CreateDirectory(directory);
            }
            writer = new StreamWriter(outputPath, false, new UTF8Encoding(false));
            writer.Write(CsvHeader + "\n");
        }

        public void BeginLevel(string version, string levelId, string sceneName)
        {
            if (writer == null)
            {
                OpenWriter(outputRelativePath);
            }
            frameIndex = 0;
            overflow = false;
        }

        public void RecordFrame(string levelId, string sceneName, string action, string result)
        {
            if (writer == null || overflow)
            {
                return;
            }
            if (frameIndex >= MaxFrames)
            {
                // 帧号溢出：停止记录并标记 pending（后续帧不再写入）
                overflow = true;
                return;
            }

            // 30fps 累计毫秒，四舍五入
            int frameMs = (frameIndex * 1000 + 15) / Fps;
            writer.Write($"{frameMs},{levelId},{sceneName},{action},{result}\n");
            frameIndex++;
        }

        public void CloseWriter()
        {
            if (writer != null)
            {
                writer.Flush();
                writer.Dispose();
                writer = null;
            }
        }

        private void OnDestroy()
        {
            CloseWriter();
        }
    }
}
