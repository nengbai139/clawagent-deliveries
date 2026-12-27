using System;
using UnityEngine;

namespace RelicGuardian
{
    /// <summary>
    /// 玩家角色：水平移动、跳跃、落地检测。
    /// 所有数值来自 GameConfig（Assets/Resources/game_config.json），代码中不写死玩法参数。
    /// </summary>
    [RequireComponent(typeof(Rigidbody2D))]
    [RequireComponent(typeof(BoxCollider2D))]
    public class PlayerController : MonoBehaviour
    {
        private const float FootProbeSkin = 0.02f;
        private const float FootProbeWidthRatio = 0.8f;

        private Rigidbody2D _body;
        private BoxCollider2D _collider;
        private PlayerSettings _settings;

        private float _horizontalInput;
        private bool _jumpRequested;

        public bool IsGrounded { get; private set; }
        public string LastInputKey { get; private set; } = "Idle";

        public event Action Jumped;

        private void Awake()
        {
            _body = GetComponent<Rigidbody2D>();
            _collider = GetComponent<BoxCollider2D>();
            _settings = GameConfig.Current.player;
            _body.freezeRotation = true;
        }

        private void OnEnable()
        {
            _jumpRequested = false;
            _horizontalInput = 0f;
            LastInputKey = "Idle";
        }

        private void Update()
        {
            if (_settings == null || _body == null)
            {
                return;
            }

            float rawHorizontal = Input.GetAxisRaw("Horizontal");
            _horizontalInput = Mathf.Clamp(rawHorizontal, -1f, 1f);

            bool jumpPressed = Input.GetButtonDown("Jump");
            if (jumpPressed && IsGrounded)
            {
                _jumpRequested = true;
            }

            LastInputKey = ResolveInputKey(jumpPressed, _horizontalInput);
        }

        private void FixedUpdate()
        {
            if (_settings == null || _body == null)
            {
                return;
            }

            IsGrounded = CheckGrounded();

            Vector2 velocity = _body.velocity;
            velocity.x = _horizontalInput * _settings.moveSpeed;

            if (_jumpRequested)
            {
                _jumpRequested = false;
                if (IsGrounded)
                {
                    velocity.y = _settings.jumpForce;
                    Jumped?.Invoke();
                }
            }

            if (velocity.y < -_settings.maxFallSpeed)
            {
                velocity.y = -_settings.maxFallSpeed;
            }

            _body.velocity = velocity;
        }

        private bool CheckGrounded()
        {
            float halfWidth = _collider.bounds.extents.x * FootProbeWidthRatio;
            Vector2 origin = new Vector2(_collider.bounds.center.x, _collider.bounds.min.y + FootProbeSkin);
            Vector2 size = new Vector2(halfWidth * 2f, FootProbeSkin);
            RaycastHit2D[] hits = Physics2D.BoxCastAll(
                origin,
                size,
                0f,
                Vector2.down,
                _settings.groundCheckDistance);
            foreach (RaycastHit2D hit in hits)
            {
                if (hit.collider == null || hit.collider.isTrigger)
                {
                    continue;
                }
                if (hit.collider.gameObject == gameObject)
                {
                    continue;
                }
                return true;
            }
            return false;
        }

        private static string ResolveInputKey(bool jumpPressed, float horizontal)
        {
            if (jumpPressed)
            {
                return "Jump";
            }
            if (horizontal > 0f)
            {
                return "MoveRight";
            }
            if (horizontal < 0f)
            {
                return "MoveLeft";
            }
            return "Idle";
        }

        /// <summary>关卡切换/重试时把玩家放回出生点并清空速度。</summary>
        public void ResetForLevel(Vector2 spawnPosition)
        {
            if (_body == null)
            {
                _body = GetComponent<Rigidbody2D>();
            }
            _body.velocity = Vector2.zero;
            _body.position = spawnPosition;
            transform.position = new Vector3(spawnPosition.x, spawnPosition.y, transform.position.z);
            _horizontalInput = 0f;
            _jumpRequested = false;
            LastInputKey = "Idle";
            IsGrounded = false;
        }
    }
}
