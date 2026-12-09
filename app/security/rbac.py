"""RBAC（招聘专员 / 站长 / 运营 / 管理员 / 审计员）+ 城市 / 站点数据范围。

以 FastAPI 依赖项形式提供；越权（跨城市 / 跨站点）一律返回 404，不泄露资源是否存在。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.security.models import Candidate, Station

# 角色集合
ROLE_RECRUITER = "recruiter"          # 招聘专员：自己负责的站点
ROLE_STATION_MANAGER = "station_manager"  # 站长：单站点
ROLE_OPERATIONS = "operations"        # 运营：城市范围
ROLE_ADMIN = "admin"                  # 管理员：全量
ROLE_AUDITOR = "auditor"              # 审计员：只读 + 城市范围

ALL_ROLES = {
    ROLE_RECRUITER,
    ROLE_STATION_MANAGER,
    ROLE_OPERATIONS,
    ROLE_ADMIN,
    ROLE_AUDITOR,
}


@dataclass(frozen=True)
class Actor:
    """当前操作主体（依赖层产出）。

    `full_info_approved` / `export_approved` 表示「查看完整信息 / 导出」的
    审批是否已通过（审批由管理员 / 运营在工作台完成，这里只消费结果）。
    """

    role: str
    scope_city: str | None = None
    scope_station_ids: tuple[str, ...] = field(default_factory=tuple)
    actor_id: str | None = None
    full_info_approved: bool = False
    export_approved: bool = False

    def __post_init__(self) -> None:
        if self.role not in ALL_ROLES:
            raise ValueError(f"未知角色：{self.role}")

    def can_full_info(self) -> bool:
        """查看完整信息（detokenize / 明文）须审批或管理员。"""
        return self.role == ROLE_ADMIN or self.full_info_approved

    def can_export(self) -> bool:
        """导出须审批或管理员。"""
        return self.role == ROLE_ADMIN or self.export_approved


def get_actor(request: Request) -> Actor:
    """从请求态取当前主体（演示 / 测试注入用；生产接员工端 JWT 解析）。"""
    return request.app.state.current_actor or Actor(role=ROLE_ADMIN)


def _station_city(db: Session, station_id: str) -> str | None:
    station = db.execute(select(Station).where(Station.id == station_id)).scalar_one_or_none()
    if station is None:
        return None
    return station.city


def _scoped(actor: Actor, city: str | None, station_id: str | None) -> bool:
    """数据范围判定：admin 全量；否则必须城市匹配（有站点要求时站点也要匹配）。"""
    if actor.role == ROLE_ADMIN:
        return True
    if city is None:
        return False
    if actor.scope_city != city:
        return False
    if actor.scope_station_ids and station_id is not None:
        return station_id in actor.scope_station_ids
    return True


def require_roles(*roles: str) -> Callable:
    """要求当前主体属于给定角色之一。"""
    allowed = set(roles)

    def checker(actor: Actor = Depends(get_actor)) -> Actor:
        if actor.role not in allowed:
            raise HTTPException(status_code=403, detail={"code": "forbidden", "message": "无权访问"})
        return actor

    return checker


def get_db(request: Request):
    """数据库会话依赖（与接口层共用同一个 session_factory）。"""
    session: Session = request.app.state.session_factory()
    try:
        yield session
    finally:
        session.close()


def require_city_station(required_station_id: str) -> Callable:
    """站点级数据范围依赖：越权（跨城市 / 跨站点）返回 404。"""

    def checker(actor: Actor = Depends(get_actor), db: Session = Depends(get_db)) -> None:
        station = db.execute(
            select(Station).where(Station.id == required_station_id)
        ).scalar_one_or_none()
        if station is None:
            raise HTTPException(status_code=404, detail={"code": "STATION_NOT_FOUND", "message": "站点不存在"})
        if not _scoped(actor, station.city, station.id):
            # 不泄露资源是否存在：越权与不存在同码
            raise HTTPException(status_code=404, detail={"code": "STATION_NOT_FOUND", "message": "站点不存在"})

    return checker


def candidate_in_scope(actor: Actor, db: Session, candidate_id: str) -> Candidate | None:
    """返回在数据范围内的候选人；越权或不存在返回 None（不泄露存在性）。"""
    candidate = db.execute(
        select(Candidate).where(Candidate.id == candidate_id)
    ).scalar_one_or_none()
    if candidate is None:
        return None
    city = _station_city(db, candidate.station_id) if candidate.station_id else None
    if not _scoped(actor, city, candidate.station_id):
        return None
    return candidate


def require_candidate_scope(candidate_id: str) -> Callable:
    """候选人级数据范围依赖（工厂，供程序化调用）。"""

    def checker(actor: Actor = Depends(get_actor), db: Session = Depends(get_db)) -> None:
        if candidate_in_scope(actor, db, candidate_id) is None:
            raise HTTPException(status_code=404, detail={"code": "CANDIDATE_NOT_FOUND", "message": "候选人不存在"})

    return checker


def check_candidate_scope(
    candidate_id: str,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
) -> None:
    """候选人级数据范围依赖（FastAPI 依赖，candidate_id 取自路径参数）。"""
    if candidate_in_scope(actor, db, candidate_id) is None:
        raise HTTPException(status_code=404, detail={"code": "CANDIDATE_NOT_FOUND", "message": "候选人不存在"})


