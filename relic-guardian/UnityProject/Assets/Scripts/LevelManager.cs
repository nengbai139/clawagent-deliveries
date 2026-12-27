using System;
using System.Collections.Generic;
using UnityEngine;
#if UNITY_EDITOR
using UnityEditor;
#endif

namespace RelicGuardian
{
    public enum LevelState
    {
        Play,
        Win
    }

    /// <summary>
    /// 关卡管理：按场景根节点（Level1..Level5）切换关卡、构造平台/遗物/陷阱、
    /// 判定拾取 / 死亡重试 / 通关胜利。所有数值来自 GameConfig。
    /// </summary>
    public class LevelManager : MonoBehaviour
    {
        private const string GeneratedNodeName = "__Generated";
        private const string SpritesAssetDir = "Assets/Sprites/";
        private const string AudioAssetDir = "Assets/Audio/";
        private const float CameraDepth = -10f;
        private const float FallbackPixelsPerUnit = 16f;

        public static LevelManager Instance { get; private set; }

        private readonly List<Transform> _relicObjects = new List<Transform>();
        private readonly List<Rect> _hazardRects = new List<Rect>();
        private readonly Queue<string> _resultQueue = new Queue<string>();

        private GameConfigData _config;
        private LevelDefinition _level;
        private PlayerController _player;
        private Camera _camera;
        private int _currentIndex = -1;
        private int _retryCount;
        private float _levelStartedAt;
        private bool _jumpSfxBound;

        public LevelState State { get; private set; } = LevelState.Play;
        public int CurrentLevelIndex => _currentIndex;
        public string CurrentLevelId => _level == null ? string.Empty : _level.id;
        public string SceneName => CurrentLevelId;
        public string Version => _config == null ? string.Empty : _config.version;
        public int RetryCount => _retryCount;
        public int RelicsCollected => _level == null ? 0 : _level.relicTarget - _relicObjects.Count;
        public int RelicsRemaining => _relicObjects.Count;

        public event Action<string> LevelLoaded;
        public event Action<string> LevelRestarted;
        public event Action<int> RelicCollected;
        public event Action<string> PlayerDied;
        public event Action<string> LevelCleared;
        public event Action GameWon;

        private void Awake()
        {
            Instance = this;
        }

        private void OnDestroy()
        {
            if (Instance == this)
            {
                Instance = null;
            }
        }

        private void Start()
        {
            _config = GameConfig.Current;
            EnsureCamera();
            EnsurePlayer();
            LoadLevel(0);
        }

        private void Update()
        {
            if (_config == null || _level == null || _player == null || State != LevelState.Play)
            {
                return;
            }

            float elapsed = Time.time - _levelStartedAt;
            if (elapsed > _level.timeLimitSeconds)
            {
                HandleDeath();
                return;
            }

            CollectNearbyRelics();
            if (_relicObjects.Count == 0)
            {
                HandleLevelCleared();
                return;
            }

            if (PlayerTouchesHazard() || _player.transform.position.y < _config.gameplay.deathY)
            {
                HandleDeath();
            }
        }

        private void LateUpdate()
        {
            if (_camera == null || _player == null || _config == null)
            {
                return;
            }
            Vector3 target = new Vector3(
                _player.transform.position.x,
                _player.transform.position.y,
                _camera.transform.position.z);
            float lerp = _config.gameplay.cameraFollowLerp;
            _camera.transform.position = Vector3.Lerp(_camera.transform.position, target, lerp);
        }

        public void LoadLevel(int index)
        {
            if (_config == null)
            {
                _config = GameConfig.Current;
            }
            if (index < 0 || index >= _config.levels.Length)
            {
                return;
            }

            LevelDefinition level = _config.levels[index];
            if (level == null)
            {
                return;
            }

            _currentIndex = index;
            _level = level;
            _relicObjects.Clear();
            _hazardRects.Clear();
            _levelStartedAt = Time.time;
            State = LevelState.Play;

            DeactivateOtherLevelRoots(level.id);
            GameObject rootObject = GameObject.Find(level.id);
            if (rootObject == null)
            {
                rootObject = new GameObject(level.id);
            }
            rootObject.SetActive(true);

            BuildLevel(level, rootObject.transform);

            if (_player == null)
            {
                EnsurePlayer();
            }
            Vector2 spawn = new Vector2(level.startX, level.startY);
            _player.ResetForLevel(spawn);

            LevelLoaded?.Invoke(level.id);
        }

        public void RestartLevel()
        {
            if (_level == null)
            {
                return;
            }
            _retryCount++;
            _resultQueue.Enqueue("retry");
            _levelStartedAt = Time.time;
            State = LevelState.Play;

            GameObject rootObject = GameObject.Find(_level.id);
            if (rootObject == null)
            {
                rootObject = new GameObject(_level.id);
            }
            rootObject.SetActive(true);
            _relicObjects.Clear();
            _hazardRects.Clear();
            BuildLevel(_level, rootObject.transform);
            if (_player != null)
            {
                _player.ResetForLevel(new Vector2(_level.startX, _level.startY));
            }

            LevelRestarted?.Invoke(_level.id);
        }

        /// <summary>轨迹采样使用：取出一次性的结果状态（fail / retry），队列空时返回 success。</summary>
        public string ConsumeResultStatus()
        {
            if (_resultQueue.Count > 0)
            {
                return _resultQueue.Dequeue();
            }
            return "success";
        }

        private void HandleDeath()
        {
            _resultQueue.Enqueue("fail");
            PlaySfx("hit.wav");
            PlayerDied?.Invoke(CurrentLevelId);
            RestartLevel();
        }

        private void HandleLevelCleared()
        {
            LevelCleared?.Invoke(CurrentLevelId);
            int nextIndex = _currentIndex + 1;
            if (nextIndex < _config.levels.Length)
            {
                LoadLevel(nextIndex);
                return;
            }
            State = LevelState.Win;
            GameWon?.Invoke();
        }

        private void CollectNearbyRelics()
        {
            Vector2 playerPosition = _player.transform.position;
            float pickupRadius = _config.gameplay.pickupRadius;
            for (int i = _relicObjects.Count - 1; i >= 0; i--)
            {
                Transform relic = _relicObjects[i];
                if (relic == null)
                {
                    _relicObjects.RemoveAt(i);
                    continue;
                }
                if (Vector2.Distance(playerPosition, relic.position) > pickupRadius)
                {
                    continue;
                }
                relic.gameObject.SetActive(false);
                _relicObjects.RemoveAt(i);
                PlaySfx("collect.wav");
                RelicCollected?.Invoke(RelicsCollected);
            }
        }

        private bool PlayerTouchesHazard()
        {
            BoxCollider2D body = _player.GetComponent<BoxCollider2D>();
            if (body == null)
            {
                return false;
            }
            Bounds bounds = body.bounds;
            foreach (Rect hazard in _hazardRects)
            {
                bool overlapsX = bounds.max.x > hazard.xMin && bounds.min.x < hazard.xMax;
                bool overlapsY = bounds.max.y > hazard.yMin && bounds.min.y < hazard.yMax;
                if (overlapsX && overlapsY)
                {
                    return true;
                }
            }
            return false;
        }

        private void DeactivateOtherLevelRoots(string activeId)
        {
            foreach (LevelDefinition definition in _config.levels)
            {
                if (definition == null || string.IsNullOrWhiteSpace(definition.id))
                {
                    continue;
                }
                GameObject existing = GameObject.Find(definition.id);
                if (existing == null)
                {
                    continue;
                }
                existing.SetActive(definition.id == activeId);
            }
        }

        private void BuildLevel(LevelDefinition level, Transform root)
        {
            Transform previous = root.Find(GeneratedNodeName);
            if (previous != null)
            {
                Destroy(previous.gameObject);
            }

            GameObject generated = new GameObject(GeneratedNodeName);
            generated.transform.SetParent(root, false);

            foreach (RectDef platform in level.platforms)
            {
                BuildPlatform(platform, generated.transform);
            }
            if (level.hazards != null)
            {
                foreach (RectDef hazard in level.hazards)
                {
                    BuildHazard(hazard, generated.transform);
                }
            }
            foreach (PointDef relic in level.relics)
            {
                BuildRelic(relic, generated.transform);
            }
        }

        private void BuildPlatform(RectDef rect, Transform parent)
        {
            GameObject platform = CreateSpriteObject("Platform", "tile_ground.png", rect.x, rect.y, parent);
            Vector2 unit = MeasureSprite(platform.GetComponent<SpriteRenderer>().sprite);
            platform.transform.localScale = new Vector3(rect.width / unit.x, rect.height / unit.y, 1f);
            BoxCollider2D collider = platform.AddComponent<BoxCollider2D>();
            collider.size = unit;
            collider.offset = Vector2.zero;
        }

        private void BuildHazard(RectDef rect, Transform parent)
        {
            GameObject hazard = CreateSpriteObject("Hazard", "hazard.png", rect.x, rect.y, parent);
            Vector2 unit = MeasureSprite(hazard.GetComponent<SpriteRenderer>().sprite);
            hazard.transform.localScale = new Vector3(rect.width / unit.x, rect.height / unit.y, 1f);
            _hazardRects.Add(new Rect(
                rect.x - rect.width * 0.5f,
                rect.y - rect.height * 0.5f,
                rect.width,
                rect.height));
        }

        private void BuildRelic(PointDef point, Transform parent)
        {
            GameObject relic = CreateSpriteObject("Relic", "relic.png", point.x, point.y, parent);
            relic.GetComponent<SpriteRenderer>().sortingOrder = 1;
            _relicObjects.Add(relic.transform);
        }

        private static GameObject CreateSpriteObject(string name, string spriteFile, float x, float y, Transform parent)
        {
            GameObject item = new GameObject(name);
            item.transform.SetParent(parent, false);
            item.transform.position = new Vector3(x, y, 0f);
            SpriteRenderer renderer = item.AddComponent<SpriteRenderer>();
            renderer.sprite = LoadSprite(spriteFile);
            return item;
        }

        private void EnsureCamera()
        {
            Camera existing = Camera.main;
            if (existing != null)
            {
                _camera = existing;
            }
            else
            {
                GameObject cameraObject = new GameObject("Main Camera");
                cameraObject.tag = "MainCamera";
                _camera = cameraObject.AddComponent<Camera>();
                if (FindObjectOfType<AudioListener>() == null)
                {
                    cameraObject.AddComponent<AudioListener>();
                }
            }
            _camera.orthographic = true;
            _camera.orthographicSize = _config.gameplay.cameraOrthographicSize;
            _camera.transform.position = new Vector3(0f, 0f, CameraDepth);
        }

        private void EnsurePlayer()
        {
            PlayerController existing = FindObjectOfType<PlayerController>();
            if (existing != null)
            {
                _player = existing;
            }
            else
            {
                GameObject playerObject = new GameObject("Player");
                SpriteRenderer renderer = playerObject.AddComponent<SpriteRenderer>();
                renderer.sprite = LoadSprite("player.png");
                renderer.sortingOrder = 2;
                playerObject.AddComponent<Rigidbody2D>();
                playerObject.AddComponent<BoxCollider2D>();
                _player = playerObject.AddComponent<PlayerController>();
            }
            if (!_jumpSfxBound && _player != null)
            {
                _player.Jumped += HandlePlayerJumped;
                _jumpSfxBound = true;
            }
        }

        private void HandlePlayerJumped()
        {
            PlaySfx("jump.wav");
        }

        private static Vector2 MeasureSprite(Sprite sprite)
        {
            if (sprite == null)
            {
                return Vector2.one;
            }
            Vector3 size = sprite.bounds.size;
            if (size.x <= 0f || size.y <= 0f)
            {
                return Vector2.one;
            }
            return new Vector2(size.x, size.y);
        }

        private static Sprite LoadSprite(string fileName)
        {
#if UNITY_EDITOR
            Sprite asset = AssetDatabase.LoadAssetAtPath<Sprite>(SpritesAssetDir + fileName);
            if (asset != null)
            {
                return asset;
            }
#endif
            return CreateFallbackSprite(fileName);
        }

        private static Sprite CreateFallbackSprite(string fileName)
        {
            Color color;
            switch (fileName)
            {
                case "player.png":
                    color = new Color(0.13f, 0.42f, 0.45f, 1f);
                    break;
                case "tile_ground.png":
                    color = new Color(0.44f, 0.66f, 0.41f, 1f);
                    break;
                case "relic.png":
                    color = new Color(0.25f, 0.63f, 0.86f, 1f);
                    break;
                case "hazard.png":
                    color = new Color(0.75f, 0.23f, 0.23f, 1f);
                    break;
                default:
                    color = Color.gray;
                    break;
            }
            Texture2D texture = new Texture2D(1, 1);
            texture.SetPixel(0, 0, color);
            texture.Apply();
            return Sprite.Create(
                texture,
                new Rect(0f, 0f, texture.width, texture.height),
                new Vector2(0.5f, 0.5f),
                FallbackPixelsPerUnit);
        }

        private void PlaySfx(string fileName)
        {
#if UNITY_EDITOR
            AudioClip clip = AssetDatabase.LoadAssetAtPath<AudioClip>(AudioAssetDir + fileName);
            if (clip == null)
            {
                return;
            }
            Vector3 position = _player != null ? _player.transform.position : Vector3.zero;
            AudioSource.PlayClipAtPoint(clip, position);
#endif
        }
    }
}
