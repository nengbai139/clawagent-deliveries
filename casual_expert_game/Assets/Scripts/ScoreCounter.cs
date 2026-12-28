using System;
using UnityEngine;

/// <summary>
/// 星屑点击场（休闲小品·专家）计分器。
/// 维护 score / combo / lives，并在结算时输出与 run_result.json 同名字段的结算结果。
/// 与 casual_expert_game/engine/game.py 保持同一口径（v1.0.0 / scene_01）。
/// </summary>
public class ScoreCounter : MonoBehaviour
{
    public const int NormalBaseScore = 10;
    public const int GoldBaseScore = 50;
    public const int BombPenalty = 40;
    public const int MaxComboMultiplier = 10;
    public const int MaxLives = 5;

    public int Score { get; private set; }
    public int Combo { get; private set; }
    public int Lives { get; private set; }
    public int TargetsHit { get; private set; }
    public int TargetsMissed { get; private set; }
    public int BombsHit { get; private set; }
    public int TapsCount { get; private set; }

    [Serializable]
    public class RunResult
    {
        public string session_id;
        public int score;
        public int time_ms;
        public string version;
        public string scene_id;
        public string result;
        public int total_frames;
        public int frame_rate_hz;
        public int seed;
        public int taps_count;
        public int lives_left;
        public int targets_spawned;
        public int targets_hit;
        public int targets_missed;
        public int bombs_hit;
        public int target_score;
    }

    public void ResetScore()
    {
        Score = 0;
        Combo = 0;
        Lives = MaxLives;
        TargetsHit = 0;
        TargetsMissed = 0;
        BombsHit = 0;
        TapsCount = 0;
    }

    public void RegisterTap()
    {
        TapsCount += 1;
    }

    public void RegisterEmptyTap()
    {
        Combo = 0;
    }

    public void RegisterNormalHit()
    {
        TargetsHit += 1;
        Combo += 1;
        int multiplier = Mathf.Min(Combo, MaxComboMultiplier);
        Score += NormalBaseScore * multiplier;
    }

    public void RegisterGoldHit()
    {
        TargetsHit += 1;
        Combo += 1;
        Score += GoldBaseScore;
    }

    public void RegisterBombHit()
    {
        BombsHit += 1;
        Lives = Mathf.Max(0, Lives - 1);
        Score = Mathf.Max(0, Score - BombPenalty);
        Combo = 0;
    }

    public void RegisterMiss()
    {
        TargetsMissed += 1;
        Lives = Mathf.Max(0, Lives - 1);
        Combo = 0;
    }

    public string Outcome(int targetScoreGoal)
    {
        if (Lives <= 0) return "game_over";
        if (Score >= targetScoreGoal) return "cleared";
        return "timeout";
    }

    public RunResult BuildResult(
        string sessionId,
        int timeMs,
        string version,
        string sceneId,
        int totalFrames,
        int frameRateHz,
        int seed,
        int targetsSpawned,
        int targetScoreGoal)
    {
        return new RunResult
        {
            session_id = sessionId,
            score = Score,
            time_ms = timeMs,
            version = version,
            scene_id = sceneId,
            result = Outcome(targetScoreGoal),
            total_frames = totalFrames,
            frame_rate_hz = frameRateHz,
            seed = seed,
            taps_count = TapsCount,
            lives_left = Lives,
            targets_spawned = targetsSpawned,
            targets_hit = TargetsHit,
            targets_missed = TargetsMissed,
            bombs_hit = BombsHit,
            target_score = targetScoreGoal
        };
    }
}
