using System;
using System.Collections.Generic;
using UnityEngine;

namespace StarportWardens
{
    public enum GameState
    {
        Boot,
        Preparing,
        Running,
        Victory,
        Defeat
    }

    [Serializable]
    public class EnemyRuntime
    {
        public int id;
        public string type;
        public int wave;
        public float hp;
        public float maxHp;
        public float speed;
        public float pathProgress;
        public int reward;
        public int baseDamage;
        public float slowFactor;
        public float slowTimer;
    }

    /// <summary>
    /// Fixed-timestep tower defense loop. Boundary rules:
    ///   - an enemy leaks when pathProgress >= 1.0 (upper bound);
    ///   - the level is lost when BaseHp <= 0;
    ///   - the level is won when all waves are spawned and no enemy is alive.
    /// </summary>
    public class GameLoop : MonoBehaviour
    {
        public static GameLoop Instance { get; private set; }

        public event Action<GameState> StateChanged;

        [Header("Scene wiring")]
        public string initialLevelId = "level_01_tutorial";
        public WaveSpawner waveSpawner;
        public TowerAI towerAI;
        public UIManager uiManager;
        public SaveLoad saveLoad;

        public GameConfig Config { get; private set; }
        public LevelConfig Level { get; private set; }
        public GameState State { get; private set; } = GameState.Boot;
        public int BaseHp { get; private set; }
        public int Gold { get; private set; }
        public float Elapsed { get; private set; }
        public int CurrentWave { get; private set; }
        public int EnemiesDefeated { get; private set; }
        public int EnemiesLeaked { get; private set; }
        public int Score { get; private set; }

        public readonly List<EnemyRuntime> Enemies = new List<EnemyRuntime>();

        private float _accumulator;
        private int _nextEnemyId = 1;
        private bool _levelActive;

        private void Awake()
        {
            Instance = this;
            Config = GameConfigLoader.Load();
            if (waveSpawner == null) waveSpawner = GetComponent<WaveSpawner>();
            if (towerAI == null) towerAI = GetComponent<TowerAI>();
            if (uiManager == null) uiManager = GetComponent<UIManager>();
            if (saveLoad == null) saveLoad = GetComponent<SaveLoad>();
        }

        private void Start()
        {
            if (uiManager != null)
            {
                uiManager.Bind(this);
            }

            StartLevel(initialLevelId);
        }

        public void StartLevel(string levelId)
        {
            if (waveSpawner == null)
            {
                waveSpawner = GetComponent<WaveSpawner>();
            }

            Level = waveSpawner.LoadLevel(levelId);
            BaseHp = Level.base_hp;
            Gold = Level.starting_gold;
            Elapsed = 0f;
            CurrentWave = 0;
            EnemiesDefeated = 0;
            EnemiesLeaked = 0;
            Score = 0;
            _accumulator = 0f;
            _nextEnemyId = 1;
            _levelActive = true;
            Enemies.Clear();
            towerAI.ResetForLevel(Level, Config);
            waveSpawner.Begin(Level, Config);
            SetState(GameState.Preparing);
            if (uiManager != null)
            {
                uiManager.Refresh();
            }
        }

        public void BeginWaves()
        {
            if (State == GameState.Preparing)
            {
                SetState(GameState.Running);
            }
        }

        public void RestoreProgress(int baseHp, int gold, int currentWave, int enemiesDefeated, float elapsed)
        {
            BaseHp = Mathf.Clamp(baseHp, 0, Level.base_hp);
            Gold = Mathf.Max(0, gold);
            CurrentWave = currentWave;
            EnemiesDefeated = enemiesDefeated;
            Elapsed = elapsed;
            SetState(BaseHp > 0 ? GameState.Running : GameState.Defeat);
            if (uiManager != null)
            {
                uiManager.Refresh();
            }
        }

        public void SpawnEnemy(EnemySpawn spawn, int wave)
        {
            Enemies.Add(new EnemyRuntime
            {
                id = _nextEnemyId++,
                type = spawn.type,
                wave = wave,
                hp = spawn.hp,
                maxHp = spawn.hp,
                speed = spawn.speed,
                pathProgress = 0f,
                reward = spawn.reward,
                baseDamage = spawn.base_damage,
                slowFactor = 0f,
                slowTimer = 0f
            });
            CurrentWave = Mathf.Max(CurrentWave, wave);
        }

        public void NotifyWavesExhausted()
        {
            // Victory is evaluated inside Tick once the last enemy leaves the field.
        }

        public void ApplyDamage(EnemyRuntime enemy, float damage)
        {
            if (enemy == null)
            {
                return;
            }

            enemy.hp -= damage;
            if (enemy.hp <= 0f)
            {
                Gold += enemy.reward;
                Score += 100;
                EnemiesDefeated++;
                Enemies.Remove(enemy);
            }
        }

        public void SpendGold(int amount)
        {
            if (amount <= Gold)
            {
                Gold -= amount;
            }
        }

        public Vector3 PathPoint(float progress)
        {
            float length = Level != null ? Level.path_length : Config.enemy_path_length;
            return new Vector3(progress * length, 0f, 0f);
        }

        private void Update()
        {
            if (!_levelActive || State != GameState.Running)
            {
                return;
            }

            _accumulator += Time.deltaTime;
            int ticks = 0;
            while (_accumulator >= Config.fixed_timestep && ticks < Config.max_ticks_per_frame)
            {
                Tick(Config.fixed_timestep);
                _accumulator -= Config.fixed_timestep;
                ticks++;
                if (State != GameState.Running)
                {
                    break;
                }
            }
        }

        public void Tick(float dt)
        {
            Elapsed += dt;
            waveSpawner.Tick(dt);
            MoveEnemies(dt);
            towerAI.Tick(dt);
            CheckWinLose();
            if (uiManager != null)
            {
                uiManager.Refresh();
            }
        }

        private void MoveEnemies(float dt)
        {
            float pathLength = Mathf.Max(0.01f, Level.path_length);
            for (int i = Enemies.Count - 1; i >= 0; i--)
            {
                EnemyRuntime enemy = Enemies[i];
                if (enemy.slowTimer > 0f)
                {
                    enemy.slowTimer -= dt;
                    if (enemy.slowTimer <= 0f)
                    {
                        enemy.slowFactor = 0f;
                    }
                }

                float speed = enemy.speed * (1f - enemy.slowFactor);
                enemy.pathProgress += (speed / pathLength) * dt;
                if (enemy.pathProgress >= 1.0f)
                {
                    BaseHp -= enemy.baseDamage;
                    EnemiesLeaked++;
                    Enemies.RemoveAt(i);
                }
            }
        }

        private void CheckWinLose()
        {
            if (BaseHp <= 0)
            {
                BaseHp = 0;
                SetState(GameState.Defeat);
                _levelActive = false;
                return;
            }

            if (waveSpawner.AllWavesSpawned && Enemies.Count == 0)
            {
                SetState(GameState.Victory);
                _levelActive = false;
            }
        }

        private void SetState(GameState next)
        {
            State = next;
            StateChanged?.Invoke(next);
        }
    }
}
