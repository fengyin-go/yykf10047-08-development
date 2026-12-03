"""业务路由汇总：复审轮次路由（含别名）先于通用资源路由注册，避免动态路径抢先匹配。

ROUTERS 是可直接 include_router 的 APIRouter 列表。
"""
from __future__ import annotations

from fastapi import APIRouter

from app.routers import resource
from app.routers.review_flow import alias_router, router as review_flow_router

ROUTERS: list[APIRouter] = [review_flow_router, alias_router, resource.router]
