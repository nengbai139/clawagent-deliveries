using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using UnityEngine;

namespace B3MpTrajectory
{
    /// <summary>
    /// 对局结果落盘：写入 match_id、winner、score、duration_ms、version。
    /// 任一字段缺失即抛异常，避免产生半截结果。
    /// </summary>
    public static class ResultLogger
    {
        [Serializable]
        private class MatchResult
        {
            public string match_id;
            public string winner;
            public string winner_client_id;
            public int score;
            public int duration_ms;
            public string version;
            public string result_status;
        }

        public static void WriteResult(
            string matchId,
            string winner,
            int winnerClientId,
            int score,
            int durationMs,
            string version)
        {
            Validate(matchId, nameof(matchId));
            Validate(winner, nameof(winner));
            Validate(version, nameof(version));
            if (durationMs <= 0)
                throw new ArgumentException("duration_ms must be > 0", nameof(durationMs));

            var result = new MatchResult
            {
                match_id = matchId,
                winner = winner,
                winner_client_id = winnerClientId.ToString(),
                score = score,
                duration_ms = durationMs,
                version = version,
                result_status = "completed"
            };

            string json = JsonUtility.ToJson(result, true);
            string trajectoryDir = Path.Combine(Application.dataPath, "..", "..", "..", "trajectory");
            Directory.CreateDirectory(trajectoryDir);
            string path = Path.Combine(trajectoryDir, $"result_{matchId}.json");
            File.WriteAllText(path, json, Encoding.UTF8);
        }

        private static void Validate(string value, string field)
        {
            if (string.IsNullOrWhiteSpace(value))
                throw new InvalidOperationException($"result field missing: {field}");
        }
    }

    public static class ScoreBoard
    {
        public struct Outcome
        {
            public string WinnerPlayerId;
            public int WinnerClientId;
            public int WinnerScore;
        }

        public static Outcome Compute(IList<PlayerController> players)
        {
            if (players == null || players.Count == 0)
                throw new InvalidOperationException("no players registered");

            PlayerController best = players[0];
            foreach (PlayerController player in players)
            {
                if (player.Score > best.Score)
                    best = player;
            }
            return new Outcome
            {
                WinnerPlayerId = best.PlayerId,
                WinnerClientId = best.VirtualClientId,
                WinnerScore = best.Score
            };
        }
    }
}
