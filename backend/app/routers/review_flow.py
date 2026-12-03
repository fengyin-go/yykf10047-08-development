"""复审轮次接口：把 ReviewFlowService 的用例暴露为 HTTP 资源。

主前缀 /api/review-flow，同时挂载 /api/review-rounds 别名，
便于按「复审轮次 / review rounds」两种命名调用同一套领域服务。
路由在路由汇总中先于通用资源路由注册，避免 /api/{module}/{entry_id}
的整数路径校验抢先匹配两段式路径。
业务校验失败统一返回 200 + {ok: false, message}，与通用动作接口契约一致。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, HTTPException, Query

from app.services.review_flow import review_flow


def build_review_flow_router(prefix: str, *, tags: list[str] | None = None) -> APIRouter:
    router = APIRouter(prefix=prefix, tags=tags or ["复审轮次"])

    def _page(items: list[dict[str, Any]]) -> dict[str, Any]:
        return {"items": items, "total": len(items)}

    @router.get("")
    def flow_root(conclusion_no: str | None = Query(default=None)) -> dict[str, Any]:
        return review_flow.overview(conclusion_no)

    @router.get("/overview")
    def flow_overview(conclusion_no: str | None = Query(default=None)) -> dict[str, Any]:
        return review_flow.overview(conclusion_no)

    @router.get("/cases/{conclusion_no}")
    def flow_case(conclusion_no: str) -> dict[str, Any]:
        return review_flow.case_view(conclusion_no)

    @router.get("/returns")
    def list_returns(
        conclusion_no: str | None = Query(default=None),
        status: str | None = Query(default=None),
    ) -> dict[str, Any]:
        return _page(review_flow.list_returns(conclusion_no, status))

    @router.get("/returns/{return_no}/trace")
    def trace_return(return_no: str) -> dict[str, Any]:
        traced = review_flow.trace_return(return_no)
        if traced is None:
            raise HTTPException(status_code=404, detail=f"退回编号 {return_no} 不存在")
        return traced

    @router.get("/returns/{return_no}")
    def get_return(return_no: str) -> dict[str, Any]:
        traced = review_flow.trace_return(return_no)
        if traced is None:
            raise HTTPException(status_code=404, detail=f"退回编号 {return_no} 不存在")
        return traced["首次退回"]

    @router.post("/returns")
    def create_return(payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        return review_flow.create_return(payload)

    @router.post("/returns/{return_no}/supplement")
    def supplement_return(return_no: str, payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        return review_flow.supplement(return_no, payload)

    @router.get("/drafts/{draft_id}")
    def get_draft(draft_id: int) -> dict[str, Any]:
        detail = review_flow.draft_detail(draft_id)
        if detail is None:
            raise HTTPException(status_code=404, detail=f"稿次快照 {draft_id} 不存在")
        return detail

    @router.get("/drafts")
    def list_drafts(conclusion_no: str | None = Query(default=None)) -> dict[str, Any]:
        return _page(review_flow.list_drafts(conclusion_no))

    @router.get("/rounds")
    def list_rounds(conclusion_no: str | None = Query(default=None)) -> dict[str, Any]:
        return _page(review_flow.list_rounds(conclusion_no))

    @router.get("/rounds/{round_id}")
    def get_round(round_id: int) -> dict[str, Any]:
        row = next((r for r in review_flow.list_rounds() if r["id"] == round_id), None)
        if row is None:
            raise HTTPException(status_code=404, detail=f"复审轮次 {round_id} 不存在")
        return row

    @router.post("/rounds/assess")
    def assess_round(payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        return review_flow.assess(payload)

    @router.post("/rounds/{round_id}/sign")
    def sign_round(round_id: int, payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        return review_flow.sign_round(round_id, payload)

    @router.get("/opinions")
    def list_opinions(conclusion_no: str | None = Query(default=None)) -> dict[str, Any]:
        return _page(review_flow.list_opinions(conclusion_no))

    @router.post("/opinions")
    def record_opinion(payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        return review_flow.record_opinion(payload)

    @router.get("/rework")
    def list_rework(
        conclusion_no: str | None = Query(default=None),
        status: str | None = Query(default=None),
    ) -> dict[str, Any]:
        return _page(review_flow.list_rework(conclusion_no, status))

    @router.get("/materials")
    def list_materials(conclusion_no: str | None = Query(default=None)) -> dict[str, Any]:
        return _page(review_flow.list_materials(conclusion_no))

    @router.post("/supplements")
    def register_material(payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        return review_flow.register_material(payload)

    @router.post("/actions")
    def dispatch_action(payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        """中文动作统一分派：退回稿件 / 补正提交 / 登记迟到意见 / 核对补件 / 第二轮签署 / 登记补件。"""
        return review_flow.dispatch(payload)

    return router


# 主路由与兼容别名共用同一套用例。
router = build_review_flow_router("/api/review-flow")
alias_router = build_review_flow_router("/api/review-rounds", tags=["复审轮次-别名"])
