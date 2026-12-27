"""Database schema for the synthetic distributed-storage patch control plane."""

from __future__ import annotations

from sqlalchemy import Boolean, Column, Text

from db import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Text, primary_key=True)
    username = Column(Text, nullable=False, unique=True)
    role = Column(Text, nullable=False)
    scopes = Column(Text, nullable=False)
    allowed_nodes = Column(Text, nullable=False)
    active = Column(Boolean, nullable=False, default=True)
    api_key_hash = Column(Text, nullable=False, unique=True)


class StorageNode(Base):
    __tablename__ = "storage_nodes"

    node_key = Column(Text, primary_key=True)
    rack = Column(Text, nullable=False)
    status = Column(Text, nullable=False)
    agent_version = Column(Text, nullable=False)


class PatchRecord(Base):
    __tablename__ = "patch_records"

    id = Column(Text, primary_key=True)
    node_key = Column(Text, nullable=False, index=True)
    patch_version = Column(Text, nullable=False)
    package_name = Column(Text, nullable=False)
    checksum_sha256 = Column(Text, nullable=False)
    notes = Column(Text, nullable=True)
    requested_by = Column(Text, nullable=False)
    request_id = Column(Text, nullable=False, index=True)
    status = Column(Text, nullable=False)
    created_at = Column(Text, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Text, primary_key=True)
    request_id = Column(Text, nullable=False, index=True)
    user_id = Column(Text, nullable=False)
    action = Column(Text, nullable=False)
    result = Column(Text, nullable=False)
    detail = Column(Text, nullable=True)
    created_at = Column(Text, nullable=False)
