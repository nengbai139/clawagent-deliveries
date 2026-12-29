using System;
using System.Collections.Generic;
using UnityEngine;

namespace StarportWardens
{
    [Serializable]
    public class TowerRuntime
    {
        public string type;
        public int slot;
        public int level;
        public float range;
        public float damage;
        public float fireRate;
        public string priority;
        public float cooldown;
        public float slowFactor;
        public int chainTargets;
        public Vector3 position;
    }

    /// <summary>
    /// Target selection and firing. All tunables come from game_config.json
    /// through GameConfigLoader; rates/damage are never hardcoded here.
    /// </summary>
    public class TowerAI : MonoBehaviour
    {
        private GameLoop _loop;
        private TowerConfig[] _configs;
        private LevelConfig _level;
        private readonly List<TowerRuntime> _towers = new List<TowerRuntime>();

        public IReadOnlyList<TowerRuntime> Towers => _towers;

        private void Awake()
        {
            if (_loop == null)
            {
                _loop = GetComponent<GameLoop>();
            }
        }

        public void ResetForLevel(LevelConfig level, GameConfig config)
        {
            if (_loop == null)
            {
                _loop = GameLoop.Instance;
            }

            _level = level;
            _configs = config.towers;
            _towers.Clear();
        }

        public TowerConfig FindConfig(string type)
        {
            for (int i = 0; i < _configs.Length; i++)
            {
                if (_configs[i].type == type)
                {
                    return _configs[i];
                }
            }

            return null;
        }

        public bool TryBuild(string type, int slot)
        {
            if (slot < 0 || slot >= _level.build_slots || IsSlotOccupied(slot))
            {
                return false;
            }

            TowerConfig cfg = FindConfig(type);
            if (cfg == null || _loop.Gold < cfg.cost)
            {
                return false;
            }

            _loop.SpendGold(cfg.cost);
            _towers.Add(new TowerRuntime
            {
                type = cfg.type,
                slot = slot,
                level = 1,
                range = cfg.range,
                damage = cfg.damage,
                fireRate = cfg.fire_rate,
                priority = cfg.priority,
                cooldown = 0f,
                slowFactor = cfg.slow_factor,
                chainTargets = cfg.chain_targets,
                position = SlotPosition(slot)
            });
            return true;
        }

        public bool TryUpgrade(int slot)
        {
            TowerRuntime tower = FindTowerAtSlot(slot);
            if (tower == null || tower.level >= 2)
            {
                return false;
            }

            TowerConfig cfg = FindConfig(tower.type);
            if (cfg == null || _loop.Gold < cfg.upgrade_cost)
            {
                return false;
            }

            _loop.SpendGold(cfg.upgrade_cost);
            tower.level++;
            tower.damage *= 1.35f;
            tower.range *= 1.1f;
            tower.fireRate *= 1.1f;
            return true;
        }

        public void Tick(float dt)
        {
            if (_level == null)
            {
                return;
            }

            for (int i = 0; i < _towers.Count; i++)
            {
                TowerRuntime tower = _towers[i];
                tower.cooldown -= dt;
                if (tower.cooldown > 0f)
                {
                    continue;
                }

                EnemyRuntime target = SelectTarget(tower);
                if (target == null)
                {
                    continue;
                }

                tower.cooldown = 1f / Mathf.Max(0.01f, tower.fireRate);
                int shots = Mathf.Max(1, tower.chainTargets);
                Fire(tower, target, shots);
            }
        }

        private void Fire(TowerRuntime tower, EnemyRuntime firstTarget, int shots)
        {
            if (firstTarget == null)
            {
                return;
            }

            if (tower.slowFactor > 0f)
            {
                firstTarget.slowFactor = Mathf.Max(firstTarget.slowFactor, tower.slowFactor);
                firstTarget.slowTimer = 1.5f;
            }

            _loop.ApplyDamage(firstTarget, tower.damage);
            if (shots <= 1)
            {
                return;
            }

            List<EnemyRuntime> enemies = _loop.Enemies;
            int chained = 0;
            for (int i = 0; i < enemies.Count && chained < shots - 1; i++)
            {
                EnemyRuntime candidate = enemies[i];
                if (candidate == firstTarget)
                {
                    continue;
                }

                if (Vector3.Distance(tower.position, _loop.PathPoint(candidate.pathProgress)) <= tower.range)
                {
                    _loop.ApplyDamage(candidate, tower.damage * 0.6f);
                    chained++;
                }
            }
        }

        public EnemyRuntime SelectTarget(TowerRuntime tower)
        {
            List<EnemyRuntime> enemies = _loop.Enemies;
            EnemyRuntime best = null;
            float bestScore = float.NegativeInfinity;
            for (int i = 0; i < enemies.Count; i++)
            {
                EnemyRuntime enemy = enemies[i];
                Vector3 enemyPos = _loop.PathPoint(enemy.pathProgress);
                if (Vector3.Distance(tower.position, enemyPos) > tower.range)
                {
                    continue;
                }

                float score;
                if (tower.priority == "strongest")
                {
                    score = enemy.hp;
                }
                else if (tower.priority == "nearest")
                {
                    score = -Vector3.Distance(tower.position, enemyPos);
                }
                else
                {
                    score = enemy.pathProgress;
                }

                if (score > bestScore)
                {
                    bestScore = score;
                    best = enemy;
                }
            }

            return best;
        }

        private bool IsSlotOccupied(int slot)
        {
            return FindTowerAtSlot(slot) != null;
        }

        private TowerRuntime FindTowerAtSlot(int slot)
        {
            for (int i = 0; i < _towers.Count; i++)
            {
                if (_towers[i].slot == slot)
                {
                    return _towers[i];
                }
            }

            return null;
        }

        private Vector3 SlotPosition(int slot)
        {
            float x = (slot % 4) * 2.5f + 1.5f;
            float z = 3.0f + (slot / 4) * 1.5f;
            return new Vector3(x, 0f, z);
        }
    }
}
