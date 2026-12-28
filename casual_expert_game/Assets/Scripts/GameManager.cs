using System.Collections.Generic;
using UnityEngine;

/// <summary>
/// 星屑点击场（休闲小品·专家）主控。
/// - 锁定 version=1.0.0 / scene_id=scene_01，开局重置计分，结算写入 run_result。
/// - 10 FPS（每帧 100ms）、600 帧、60 秒、初始 5 条命、目标分 700。
/// - 随机数与规则和 casual_expert_game/engine/game.py 完全同构（LCG + 固定生成表），
///   以便 Unity 工程与 headless 引擎产出同一条可对齐轨迹。
/// </summary>
public class GameManager : MonoBehaviour
{
    public const string Version = "1.0.0";
    public const string SceneId = "scene_01";
    public const string SceneName = "星屑点击场（休闲小品·专家）";

    public const int FrameRateHz = 10;
    public const int FrameMs = 1000 / FrameRateHz;
    public const int TotalFrames = 600;
    public const int TimeMs = TotalFrames * FrameMs;
    public const int TargetScoreGoal = 700;

    public const int TargetRadius = 34;
    public const int PlayfieldX0 = 60;
    public const int PlayfieldY0 = 140;
    public const int PlayfieldX1 = 1220;
    public const int PlayfieldY1 = 660;

    public const int SpawnStartFrame = 10;
    public const int SpawnInterval = 12;
    public const int SpawnPatternPeriod = 3;

    public int seed = 20261228;
    public string sessionId = "session_01";
    public ScoreCounter scoreCounter;

    public class Target
    {
        public int id;
        public string kind;
        public int x;
        public int y;
        public int radius;
        public int spawnFrame;
        public int ttl;

        public int ExpiresAt { get { return spawnFrame + ttl; } }
    }

    private readonly List<Target> targets = new List<Target>();
    private readonly Dictionary<int, List<Target>> spawnPlan = new Dictionary<int, List<Target>>();
    private uint rngState;
    private int nextId = 1;
    private int frame;
    private int targetsSpawned;
    private float frameTimer;
    private bool finished;
    private ScoreCounter.RunResult lastResult;

    public int CurrentFrame { get { return frame; } }
    public ScoreCounter.RunResult LastResult { get { return lastResult; } }

    private void Awake()
    {
        Application.targetFrameRate = FrameRateHz;
        if (scoreCounter == null)
        {
            scoreCounter = GetComponent<ScoreCounter>();
            if (scoreCounter == null) scoreCounter = gameObject.AddComponent<ScoreCounter>();
        }
        BuildSpawnPlan();
    }

    private void Start()
    {
        BeginSession();
    }

    public void BeginSession()
    {
        frame = 0;
        frameTimer = 0f;
        nextId = 1;
        targetsSpawned = 0;
        finished = false;
        lastResult = null;
        targets.Clear();
        rngState = (uint)seed;
        if (rngState == 0) rngState = 0x1A2B3C4D;
        spawnPlan.Clear();
        BuildSpawnPlan();
        scoreCounter.ResetScore();
    }

    private uint NextU32()
    {
        rngState = (1664525u * rngState + 1013904223u) & 0xFFFFFFFFu;
        return rngState;
    }

    private int NextRange(int lo, int hi)
    {
        return lo + (int)(NextU32() % (uint)(hi - lo + 1));
    }

    private static int TtlFor(string kind)
    {
        switch (kind)
        {
            case "gold": return 12;
            case "bomb": return 18;
            default: return 16;
        }
    }

    private void BuildSpawnPlan()
    {
        int wave = 0;
        for (int f = SpawnStartFrame; f < TotalFrames; f += SpawnInterval)
        {
            int count = (wave % SpawnPatternPeriod == 0) ? 2 : 1;
            var waveTargets = new List<Target>();
            for (int i = 0; i < count; i++)
            {
                int roll = (int)(NextU32() % 100u);
                string kind = roll < 12 ? "bomb" : (roll < 24 ? "gold" : "normal");
                int x = NextRange(PlayfieldX0, PlayfieldX1);
                int y = NextRange(PlayfieldY0, PlayfieldY1);
                waveTargets.Add(new Target
                {
                    id = nextId++,
                    kind = kind,
                    x = x,
                    y = y,
                    radius = TargetRadius,
                    spawnFrame = f,
                    ttl = TtlFor(kind)
                });
            }
            spawnPlan[f] = waveTargets;
            wave++;
        }
    }

    private void Update()
    {
        if (finished) return;
        frameTimer += Time.deltaTime;
        while (frameTimer >= FrameMs / 1000f && !finished)
        {
            frameTimer -= FrameMs / 1000f;
            StepFrame(Input.GetMouseButtonDown(0));
        }
    }

    public void StepFrame(bool tapPressed)
    {
        if (finished) return;
        if (spawnPlan.ContainsKey(frame))
        {
            var spawned = spawnPlan[frame];
            targets.AddRange(spawned);
            targetsSpawned += spawned.Count;
        }

        if (tapPressed)
        {
            Vector3 p = Camera.main != null
                ? Camera.main.ScreenToWorldPoint(Input.mousePosition)
                : Input.mousePosition;
            ApplyTap(Mathf.RoundToInt(p.x), Mathf.RoundToInt(p.y));
        }

        var remaining = new List<Target>();
        foreach (var t in targets)
        {
            if (frame - t.spawnFrame >= t.ttl)
            {
                if (t.kind != "bomb") scoreCounter.RegisterMiss();
            }
            else
            {
                remaining.Add(t);
            }
        }
        targets.Clear();
        targets.AddRange(remaining);

        frame++;
        if (frame >= TotalFrames)
        {
            Finish();
        }
    }

    public void ApplyTap(int x, int y)
    {
        scoreCounter.RegisterTap();
        Target hit = null;
        foreach (var t in targets)
        {
            int dx = x - t.x;
            int dy = y - t.y;
            if (dx * dx + dy * dy <= t.radius * t.radius)
            {
                if (hit == null || t.id > hit.id) hit = t;
            }
        }
        if (hit == null)
        {
            scoreCounter.RegisterEmptyTap();
            return;
        }
        targets.Remove(hit);
        if (hit.kind == "bomb") scoreCounter.RegisterBombHit();
        else if (hit.kind == "gold") scoreCounter.RegisterGoldHit();
        else scoreCounter.RegisterNormalHit();
    }

    private void Finish()
    {
        finished = true;
        lastResult = scoreCounter.BuildResult(
            sessionId,
            TimeMs,
            Version,
            SceneId,
            TotalFrames,
            FrameRateHz,
            seed,
            targetsSpawned,
            TargetScoreGoal);
    }
}
