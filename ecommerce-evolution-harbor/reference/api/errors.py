"""参考解的领域错误类型；判分器按类型（继承链）判断，不依赖错误文案。"""

from __future__ import annotations


class ApiError(Exception):
    """所有领域错误的基类。"""


class ValidationError(ApiError):
    """入参不合法（空 ID、非正整数、负金额、非法时间戳等）。"""


class DuplicateOrderError(ApiError):
    """order_id 已存在。"""


class OrderNotFoundError(ApiError):
    """订单不存在。"""


class InvalidTransitionError(ApiError):
    """状态机不允许的迁移。"""


class InventoryNotFoundError(ApiError):
    """SKU 没有库存记录。"""


class InsufficientStockError(ApiError):
    """可用库存不足。"""


class ReservationConflictError(ApiError):
    """同一订单 + SKU 重复预占，或释放已释放的预占。"""


class InventoryInvariantError(ApiError):
    """库存不变量被破坏（可用量/预占量无法扣减）。"""
