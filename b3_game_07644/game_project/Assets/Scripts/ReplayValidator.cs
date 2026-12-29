using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using UnityEngine;

namespace StarportWardens
{
    [Serializable]
    public class ReplayValidationReport
    {
        public string traceId;
        public bool passed;
        public float maxErrorFrames;
        public int checkedFrames;
        public int checkedResults;
        public List<string> errors = new List<string>();
    }

    /// <summary>
    /// Replays input_log.csv against frames/ and the result records in summary.json.
    /// Alignment rule: |timestamp_ms - frame * frame_step_ms| / frame_step_ms <= tolerance
    /// (tolerance defaults to 1 frame from game_config.json).
    /// </summary>
    public class ReplayValidator : MonoBehaviour
    {
        public ReplayValidationReport ValidateTrace(string traceDir)
        {
            ReplayValidationReport report = new ReplayValidationReport();
            string summaryPath = Path.Combine(traceDir, "summary.json");
            string csvPath = Path.Combine(traceDir, "input_log.csv");
            if (!File.Exists(summaryPath) || !File.Exists(csvPath))
            {
                report.errors.Add("missing summary.json or input_log.csv");
                return report;
            }

            TraceSummary summary = JsonUtility.FromJson<TraceSummary>(File.ReadAllText(summaryPath));
            report.traceId = summary.trace_id;
            float stepMs = Mathf.Max(1f, summary.recording.frame_step_ms);
            float tolerance = Mathf.Max(0f, summary.recording.alignment_tolerance_frames);

            Dictionary<int, long> rows = ParseInputLog(csvPath, report);
            if (report.errors.Count > 0)
            {
                return report;
            }

            for (int i = 0; i < summary.frames.Length; i++)
            {
                TraceFrameRecord frame = summary.frames[i];
                long ts;
                if (!rows.TryGetValue(frame.frame, out ts))
                {
                    report.errors.Add("screen frame missing in input_log: " + frame.frame);
                    continue;
                }

                float error = Mathf.Abs(ts - frame.frame * stepMs) / stepMs;
                if (error > report.maxErrorFrames) report.maxErrorFrames = error;
                if (error > tolerance)
                {
                    report.errors.Add("screen/input misaligned at frame " + frame.frame + ": " + error);
                }

                if (!File.Exists(Path.Combine(traceDir, frame.file)))
                {
                    report.errors.Add("missing frame image: " + frame.file);
                }

                report.checkedFrames++;
            }

            for (int i = 0; i < summary.results.Length; i++)
            {
                TraceResultRecord result = summary.results[i];
                long ts;
                if (!rows.TryGetValue(result.frame, out ts))
                {
                    report.errors.Add("result frame missing in input_log: " + result.frame);
                    continue;
                }

                float error = Mathf.Abs(ts - result.frame * stepMs) / stepMs;
                if (error > report.maxErrorFrames) report.maxErrorFrames = error;
                if (error > tolerance)
                {
                    report.errors.Add("result misaligned at frame " + result.frame + ": " + error);
                }

                report.checkedResults++;
            }

            report.passed = report.errors.Count == 0 && report.maxErrorFrames <= tolerance;
            return report;
        }

        private static Dictionary<int, long> ParseInputLog(string csvPath, ReplayValidationReport report)
        {
            Dictionary<int, long> rows = new Dictionary<int, long>();
            string[] lines = File.ReadAllLines(csvPath);
            if (lines.Length == 0 || lines[0] != "timestamp_ms,frame,input_event,scene,version")
            {
                report.errors.Add("unexpected input_log.csv header");
                return rows;
            }

            for (int i = 1; i < lines.Length; i++)
            {
                if (string.IsNullOrWhiteSpace(lines[i]))
                {
                    continue;
                }

                string[] cols = lines[i].Split(',');
                if (cols.Length != 5)
                {
                    report.errors.Add("bad CSV column count at line " + (i + 1));
                    continue;
                }

                long timestamp;
                int frame;
                if (!long.TryParse(cols[0], NumberStyles.Integer, CultureInfo.InvariantCulture, out timestamp) ||
                    !int.TryParse(cols[1], NumberStyles.Integer, CultureInfo.InvariantCulture, out frame))
                {
                    report.errors.Add("bad CSV number at line " + (i + 1));
                    continue;
                }

                rows[frame] = timestamp;
            }

            return rows;
        }

        public List<ReplayValidationReport> ValidateAll(string tracesRoot)
        {
            List<ReplayValidationReport> reports = new List<ReplayValidationReport>();
            if (!Directory.Exists(tracesRoot))
            {
                return reports;
            }

            string[] dirs = Directory.GetDirectories(tracesRoot, "trace_*");
            Array.Sort(dirs, StringComparer.Ordinal);
            for (int i = 0; i < dirs.Length; i++)
            {
                reports.Add(ValidateTrace(dirs[i]));
            }

            return reports;
        }
    }
}
