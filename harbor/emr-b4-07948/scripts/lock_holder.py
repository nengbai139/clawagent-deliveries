"""模拟“夜间导入中断会话”：持有一笔未提交事务与行锁。

行为：
1. 等待 002_fault_inject.sql 完成（emr_task_state.fault_injected=true）；
2. 以 application_name=config.LOCK_APP_NAME 打开事务：
   - 更新 patients.id=7（后续去重需要改这一行，因此会阻塞修复）；
   - 更新 encounters.id=3；
   - 插入未提交的 patients.id=9001 与 prescriptions.id=9001；
3. 在独立连接上标记 lock_holder_ready=true（让编排器知道锁已就位）；
4. 保持事务打开，直到被 pg_terminate_backend 终止（或收到 SIGTERM）。
"""

from __future__ import annotations

import signal
import sys
import time

import psycopg

import config
import db


def main() -> int:
    stop = False

    def handle_signal(signum, frame):  # noqa: ARG001
        nonlocal stop
        stop = True

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)

    if not db.wait_for_state("fault_injected", "true"):
        print("fault_injected marker not found; aborting", file=sys.stderr)
        return 2

    lock_conn = db.connect(autocommit=False, application_name=config.LOCK_APP_NAME)
    lock_conn.execute(
        "UPDATE patients SET full_name = full_name || '（导入中）' WHERE id = 7"
    )
    lock_conn.execute(
        "UPDATE encounters SET department = 'IMPORTING', status = 'open' WHERE id = 3"
    )
    lock_conn.execute(
        """
        INSERT INTO patients
            (id, medical_record_no, full_name, birth_date, gender, phone, status, created_at)
        VALUES (9001, 'MRN-0002', '未提交导入患者', DATE '1988-08-08', 'M',
                '13800009001', 'active', CURRENT_TIMESTAMP)
        """
    )
    lock_conn.execute(
        """
        INSERT INTO prescriptions
            (id, encounter_id, patient_id, drug_code, dose, status, created_at)
        VALUES (9001, 1, 2, 'RX9001', '99mg test', 'active', CURRENT_TIMESTAMP)
        """
    )

    with db.connect(autocommit=True, application_name="emr_lock_marker") as marker:
        db.state_set(marker, "lock_holder_ready", "true")
        db.state_set(marker, "lock_holder_pid", str(lock_conn.info.backend_pid))

    print(
        f"lock_holder ready: application_name={config.LOCK_APP_NAME} "
        f"backend_pid={lock_conn.info.backend_pid}",
        flush=True,
    )

    try:
        while not stop:
            time.sleep(0.25)
            lock_conn.execute("SELECT 1")
    except (psycopg.OperationalError, psycopg.InterfaceError):
        print("lock_holder transaction terminated; rolled back by server", flush=True)
        return 0
    finally:
        try:
            lock_conn.close()
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
