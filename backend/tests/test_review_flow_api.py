# -*- coding: utf-8 -*-
"""复审轮次 HTTP 接口验收：验证路由注册顺序、契约与中文动作分派。

需要 httpx（FastAPI TestClient 依赖）；环境缺 httpx 时整个模块跳过，
领域规则仍由 test_review_rounds.py 直接覆盖。
"""
from __future__ import annotations

import pytest

pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

client = TestClient(app)


def _create_conclusion(code: str, abstract: str, attachments: str = "") -> None:
    resp = client.post("/api/conclusion", json={"values": {
        "结论编号": code,
        "关联方案": f"{code} 方案",
        "结论摘要": abstract,
        "数据附件": attachments,
        "负责人": "HTTP负责人",
    }})
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True, body


class TestReviewFlowHttp:
    def test_router_not_shadowed_by_generic_dynamic_route(self):
        resp = client.get("/api/review-flow/overview")
        assert resp.status_code == 200
        data = resp.json()
        assert data["stats"]["returns"] >= 2  # 种子 A7/A8
        # 通用同行评审接口仍然可用（回归）
        assert client.get("/api/review").status_code == 200

    def test_seeded_a7_trace_via_first_return_no(self):
        resp = client.get("/api/review-flow/returns/RT-A7-001/trace")
        assert resp.status_code == 200
        trace = resp.json()
        assert trace["原因代码"] == "缺附件"
        assert "数据附件" in trace["缺件原因"]
        assert trace["来源稿次"]["稿次编号"] == "D-A7-1"

    def test_full_http_chain_unchanged_abstract(self):
        code = "HTTPA7"
        abstract = f"{code} 摘要：三组平行测定，回收率 97%，摘要全文保持不变。"
        _create_conclusion(code, abstract, attachments="")

        # 退回第一稿（缺附件）
        r = client.post("/api/review-flow/returns", json={
            "结论编号": code, "稿次": "第一稿", "稿次序号": 1,
            "原因代码": "缺附件", "缺件原因": "第一稿缺数据附件",
        })
        assert r.status_code == 200
        body = r.json()
        assert body["ok"] is True and body["duplicated"] is False
        return_no = body["return"]["退回编号"]
        assert return_no.startswith(f"RT-{code}-")
        assert body["correction_entry"]["path"].endswith(f"/returns/{return_no}/supplement")

        # 重复提交同一退回 -> 幂等，返工只有一条
        r2 = client.post("/api/review-flow/returns", json={
            "结论编号": code, "稿次序号": 1, "退回序号": 1, "原因代码": "缺附件",
        })
        assert r2.json()["duplicated"] is True
        reworks = client.get(f"/api/review-flow/rework?conclusion_no={code}").json()
        assert reworks["total"] == 1
        assert reworks["items"][0]["status"] == "待处理"

        # 结论页数据已回填
        concls = client.get("/api/conclusion", params={"keyword": code, "size": 200}).json()
        a7row = next(it for it in concls["items"] if it["结论编号"] == code)
        assert a7row["退回编号"] == return_no
        assert "缺附件" in a7row["退回意见"]

        # 仅加附件、摘要原样 -> 第二稿
        s = client.post(f"/api/review-flow/returns/{return_no}/supplement", json={
            "结论摘要": abstract,
            "数据附件": ["http-观测表.csv", "http-说明.pdf"],
            "负责人": "HTTP负责人",
        }).json()
        assert s["ok"] is True
        d2 = s["draft"]
        assert d2["稿次"] == "第二稿" and d2["摘要指纹"] == __import__("app.review_domain", fromlist=["fragment_hash"]).fragment_hash(abstract)
        round2_id = s["round"]["id"]

        # 重复补件回放
        s_dup = client.post(f"/api/review-flow/returns/{return_no}/supplement", json={
            "结论摘要": abstract, "数据附件": "http-观测表.csv；http-说明.pdf",
        }).json()
        assert s_dup["replayed"] is True

        # 迟到的第一轮摘要意见
        o = client.post("/api/review-flow/opinions", json={
            "结论编号": code, "稿次编号": f"D-{code}-1",
            "签署人": "陈评", "评审意见": "原摘要需补充时间点判定。",
        }).json()
        assert o["ok"] is True
        assert o["opinion"]["迟到"] is True
        assert o["opinion"]["签署轮次"] == 1

        # 核对补件
        a = client.post("/api/review-flow/rounds/assess", json={"结论编号": code, "轮次": 2}).json()
        assert a["ok"] is True
        assert a["摘要复核"]["待办"] is False
        assert a["摘要复核"]["片段比对"][0]["片段未变"] is True

        # 第二轮签署
        sign = client.post(f"/api/review-flow/rounds/{round2_id}/sign", json={
            "签署人": "周复", "复审结论": "通过", "评审意见": "核对通过",
        }).json()
        assert sign["ok"] is True
        assert sign["signature"]["签署轮次"] == 2
        assert sign["conclusion"]["status"] == "待确认"

        # 凭首次退回编号回查
        t = client.get(f"/api/review-flow/returns/{return_no}/trace").json()
        assert t["缺件原因"] == "第一稿缺数据附件"
        sig_rounds = sorted({o["签署轮次"] for o in t["意见与签署"]})
        assert sig_rounds == [1, 2]

        # 不存在的退回 -> 404
        assert client.get("/api/review-flow/returns/RT-NOPE-999/trace").status_code == 404

    def test_dispatch_changed_abstract_branch_over_http(self):
        code = "HTTPCHG"
        v1 = f"{code} 旧摘要：无公式。"
        _create_conclusion(code, v1, attachments="old.xlsx")
        r = client.post("/api/review-flow/actions", json={
            "action": "退回稿件", "结论编号": code, "原因代码": "摘要依据不足",
            "缺件原因": "摘要与附件均需更新",
        }).json()
        assert r["ok"]
        return_no = r["return"]["退回编号"]
        client.post("/api/review-flow/actions", json={
            "action": "登记评审意见", "结论编号": code, "稿次序号": 1,
            "签署人": "顾衡", "评审意见": "请补公式并换附件",
        })
        v2 = f"{code} 新摘要：回收率公式 测得/加入×100%，阈值 90-110%。"
        s = client.post("/api/review-flow/actions", json={
            "action": "提交新稿", "退回编号": return_no, "结论摘要": v2,
            "数据附件": ["new.xlsx", "new.png"],
        }).json()
        assert s["ok"]
        a = client.post("/api/review-flow/actions", json={"action": "核对补件", "结论编号": code, "轮次": 2}).json()
        assert a["摘要复核"]["待办"] is True
        assert a["摘要复核"]["片段比对"][0]["片段未变"] is False
        sign = client.post("/api/review-flow/actions", json={
            "action": "第二轮签署", "结论编号": code, "轮次": 2, "签署人": "顾衡",
        }).json()
        assert sign["ok"]
        t = client.post("/api/review-flow/actions", json={"action": "回查退回", "退回编号": return_no}).json()
        kinds = {(o["签署轮次"], o["签署类型"]) for o in t["意见与签署"]}
        assert (1, "原稿签署") in kinds and (2, "本轮复审签署") in kinds
