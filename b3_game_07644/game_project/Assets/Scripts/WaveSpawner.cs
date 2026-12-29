using System;
using System.Collections.Generic;
using UnityEngine;

namespace StarportWardens
{
    [Serializable]
    public class EnemySpawn
    {
        public string type;
        public int count;
        public float hp;
        public float speed;
        public int reward;
        public int base_damage;
        public float spawn_gap;
    }

    [Serializable]
    public class WaveConfig
    {
        public int wave;
        public float spawn_interval;
        public EnemySpawn[] enemies;
    }

    [Serializable]
    public class LevelConfig
    {
        public string level_id;
        public string scene;
        public string display_name;
        public string version;
        public string difficulty;
        public int base_hp;
        public int starting_gold;
        public int build_slots;
        public float path_length;
        public WaveConfig[] waves;
    }

    /// <summary>
    /// Reads level definitions from Assets/Resources/Levels/<level_id>.json and
    /// spawns enemies on the fixed timestep driven by GameLoop.
    /// </summary>
    public class WaveSpawner : MonoBehaviour
    {
        public const string LevelsResourceRoot = "Levels/";

        private GameLoop _loop;
        private LevelConfig _level;
        private bool _active;
        private int _waveIndex;
        private int _spawnEntryIndex;
        private int _spawnedInEntry;
        private float _waveTimer;
        private float _entryTimer;

        public bool AllWavesSpawned { get; private set; }
        public int WaveIndex => _waveIndex;
        public LevelConfig CurrentLevel => _level;

        private void Awake()
        {
            if (_loop == null)
            {
                _loop = GetComponent<GameLoop>();
            }
        }

        public LevelConfig LoadLevel(string levelId)
        {
            TextAsset asset = Resources.Load<TextAsset>(LevelsResourceRoot + levelId);
            if (asset == null)
            {
                throw new InvalidOperationException("Missing level resource: Assets/Resources/Levels/" + levelId + ".json");
            }

            LevelConfig level = JsonUtility.FromJson<LevelConfig>(asset.text);
            if (level == null || level.waves == null || level.waves.Length == 0)
            {
                throw new InvalidOperationException("Invalid level config: " + levelId);
            }

            return level;
        }

        public void Begin(LevelConfig level, GameConfig config)
        {
            if (_loop == null)
            {
                _loop = GameLoop.Instance;
            }

            _level = level;
            _active = true;
            _waveIndex = 0;
            _spawnEntryIndex = 0;
            _spawnedInEntry = 0;
            _waveTimer = 0f;
            _entryTimer = 0f;
            AllWavesSpawned = false;
        }

        public void Tick(float dt)
        {
            if (!_active || _level == null || AllWavesSpawned)
            {
                return;
            }

            WaveConfig wave = _level.waves[_waveIndex];
            _waveTimer += dt;
            _entryTimer += dt;

            if (_waveTimer < wave.spawn_interval)
            {
                return;
            }

            EnemySpawn entry = wave.enemies[_spawnEntryIndex];
            if (_entryTimer >= entry.spawn_gap)
            {
                _entryTimer = 0f;
                _loop.SpawnEnemy(entry, wave.wave);
                _spawnedInEntry++;
                if (_spawnedInEntry >= entry.count)
                {
                    _spawnedInEntry = 0;
                    _spawnEntryIndex++;
                    if (_spawnEntryIndex >= wave.enemies.Length)
                    {
                        AdvanceWave();
                    }
                }
            }
        }

        private void AdvanceWave()
        {
            _waveIndex++;
            _spawnEntryIndex = 0;
            _spawnedInEntry = 0;
            _waveTimer = 0f;
            _entryTimer = 0f;
            if (_waveIndex >= _level.waves.Length)
            {
                AllWavesSpawned = true;
                _active = false;
                _loop.NotifyWavesExhausted();
            }
        }
    }
}
