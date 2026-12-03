# -*- coding: utf-8 -*-
"""复审轮次（退回重提）验收测试。

覆盖任务书的每条业务规则：
- A7 第一稿因缺附件退回，结论页回填意见并给出补正入口；
- 未改摘要仅加附件时，第一轮意见迟到也只能签署原签稿，第二轮据指纹核验无需重读原摘要；
- 重复提交同一稿的同一次退回只留一条待处理返工记录；
- 换摘要及附件时旧意见不能成为新摘要审核依据，第二轮签署与首次退回可分别回查；
- 复审结果同步结论待审清单，负责人可再次登记补件并完成结论签收。
"""
from __future__ import annotations

import pytest

from app.review_domain import fragment_hash
from app.services import SERVICES
from app.services.review_flow import review_flow as rf


def _create_conclusion(code: str, abstract: str, attachments: str = "", owner: str = "负责人甲") -> int:
    svc = SERVICES["conclusion"]
    entry, missing = svc.create_entry({
        "结论编号": code,
        "关联方案": f"{code} 关联方案",
        "结论摘要": abstract,
        "数据附件": attachments,
        "负责人": owner,
        "附注": "",
    })
    assert entry is not None, missing
    return int(entry["id"])


class TestSeedA7Story:
    """仓内种子必须直接呈现「A7 第一稿已因缺附件退回」的起点状态。"""

    def test_a7_return_backfills_conclusion_with_opinion_and_entry(self):
        ret = rf._find_return(return_no="RT-A7-001")
        assert ret is not None
        assert ret["结论编号"] == "A7"
        assert ret["稿次"] == "第一稿"
        assert ret["原因代码"] == "缺附件"
        assert "附件" in ret["缺件原因"]

        conclusion = rf._find_conclusion_row("A7")
        assert conclusion is not None
        assert conclusion["退回编号"] == "RT-A7-001"
        assert "缺附件" in conclusion["退回意见"]
        assert "RT-A7-001" in conclusion["附注"]
        assert conclusion["补正状态"] == "待补正"

        rework = rf.list_rework("A7")
        assert len(rework) == 1
        assert rework[0]["返工编号"] == "RW-A7-001"
        assert rework[0]["status"] == "待处理"

        draft1 = next(d for d in rf.list_drafts("A7") if d["稿次序号"] == 1)
        assert draft1["稿次编号"] == "D-A7-1"
        assert draft1["附件清单"] == []  # 第一稿确实缺附件
        assert draft1["摘要指纹"] == fragment_hash(draft1["结论摘要"])

        # 补正入口在退回单上显式给出
        assert "/supplement" in ret["补正入口"]

    def test_a8_seed_has_signed_original_opinion_for_changed_branch(self):
        ret = rf._find_return(return_no="RT-A8-001")
        assert ret is not None and ret["原因代码"] == "摘要依据不足"
        opinion = next(o for o in rf.list_opinions("A8") if o["意见编号"] == "OP-A8-R1-001")
        draft1 = rf.draft_detail(opinion["稿次id"])["draft"]
        assert opinion["原签稿指纹"] == draft1["摘要指纹"]
        assert opinion["签署轮次"] == 1
        assert len(rf.list_drafts("A8")) == 1  # 第二稿尚未提交


class TestA7UnchangedAbstractChain:
    """主验收剧情：摘要不变、只加附件 + 第一轮摘要意见迟到。"""

    def test_duplicate_return_leaves_single_rework(self):
        before_returns = len(rf.list_returns("A7"))
        before_rework = len(rf.list_rework("A7"))

        dup = rf.create_return({
            "结论编号": "A7", "稿次序号": 1, "退回序号": 1, "原因代码": "缺附件",
        })
        assert dup["ok"] is True
        assert dup["duplicated"] is True
        assert dup["return"]["退回编号"] == "RT-A7-001"

        assert len(rf.list_returns("A7")) == before_returns == 1
        assert len(rf.list_rework("A7")) == before_rework == 1
        assert rf.list_rework("A7", status="待处理") == rf.list_rework("A7")

    def test_full_chain_late_opinion_carryover_and_independent_round2_sign(self):
        d1 = next(d for d in rf.list_drafts("A7") if d["稿次序号"] == 1)
        abstract_v1 = d1["结论摘要"]

        # 负责人加附件、未改摘要，提交第二稿
        sup = rf.supplement("RT-A7-001", {
            "结论摘要": abstract_v1,
            "数据附件": ["A7-原始观测表.csv", "A7-数据说明.pdf"],
            "负责人": "林岚",
        })
        assert sup["ok"] is True
        d2 = sup["draft"]
        assert d2["稿次"] == "第二稿" and d2["稿次序号"] == 2
        assert d2["补正自退回编号"] == "RT-A7-001"
        assert d2["摘要指纹"] == d1["摘要指纹"]  # 片段本次没有变过
        assert len(d2["附件清单"]) == 2

        # 重复提交同一退回的同内容补正 -> 回放，不新增稿次/返工
        sup_dup = rf.supplement("RT-A7-001", {"结论摘要": abstract_v1, "数据附件": "A7-原始观测表.csv；A7-数据说明.pdf"})
        assert sup_dup["ok"] is True and sup_dup["replayed"] is True
        assert len(rf.list_drafts("A7")) == 2
        assert len(rf.list_rework("A7")) == 1
        task = rf.list_rework("A7")[0]
        assert task["补正稿次编号"] == "D-A7-2"

        # 针对原摘要的第一轮意见此时迟到
        op = rf.record_opinion({
            "结论编号": "A7", "稿次编号": "D-A7-1",
            "签署人": "陈评",
            "评审意见": "A7 原摘要指标清楚，但请补充 72h 时间点的判定说明。",
        })
        assert op["ok"] is True
        late_op = op["opinion"]
        assert late_op["迟到"] is True
        assert late_op["签署轮次"] == 1
        assert late_op["稿次编号"] == "D-A7-1"
        assert late_op["签署类型"] == "原稿签署"
        assert late_op["原签稿指纹"] == d1["摘要指纹"]

        rounds = rf.list_rounds("A7")
        r1 = next(r for r in rounds if r["轮次"] == 1)
        r2 = next(r for r in rounds if r["轮次"] == 2)
        assert r1["签署状态"] == "已签署" and r1["签署意见id"] == late_op["id"]
        assert r2["签署状态"] == "未签署"  # 第一轮签署不能算第二轮签字

        # 复审员核对补件：按实际材料 + 指纹判断摘要复核是否待办
        asm = rf.assess({"结论编号": "A7", "轮次": 2})
        assert asm["ok"] is True
        assert asm["附件核对"]["缺件"] is False
        assert asm["附件核对"]["实际收到材料"] == ["A7-原始观测表.csv", "A7-数据说明.pdf"]
        assert asm["摘要复核"]["待办"] is False
        assert asm["摘要复核"]["是否需要重新读原摘要"] is False
        compare = asm["摘要复核"]["片段比对"][0]
        assert compare["意见编号"] == "OP-A7-R1-001"
        assert compare["片段未变"] is True
        assert compare["可采用原意见"] is True
        assert any("办理第 2 轮签署" in todo for todo in asm["待办事项"])

        # 复审员办理第二轮签署（独立记录）
        sign = rf.sign_round(r2["id"], {
            "签署人": "周复", "复审结论": "通过",
            "评审意见": "补件齐全；摘要片段与第一轮原签稿指纹一致，沿用原意见，第二轮签署通过。",
        })
        assert sign["ok"] is True
        sig = sign["signature"]
        assert sig["签署轮次"] == 2
        assert sig["签署类型"] == "本轮复审签署"
        assert sig["稿次编号"] == "D-A7-2"
        assert sig["id"] != late_op["id"]
        assert sig["原签稿指纹"] == d2["摘要指纹"]

        # 重复签署被拒绝
        sign_again = rf.sign_round(r2["id"], {"签署人": "周复"})
        assert sign_again["ok"] is False

        # 复审结果同步到结论待审清单 -> 通用结论审核可完成签收
        conclusion = rf._find_conclusion_row("A7")
        assert conclusion["status"] == "待确认"
        assert conclusion["最新复审轮次"] == 2
        assert "复审第2轮已签署" in conclusion["附注"]
        confirmed, msg = SERVICES["conclusion"].run_action(int(conclusion["id"]), "结论审核")
        assert confirmed is not None and confirmed["status"] == "已确认", msg

        # 负责人在待审清单上再次登记补件（材料回执进入实际收到材料）
        mat = rf.register_material({"结论编号": "A7", "材料名称": "A7-复核说明页.pdf", "登记人": "林岚"})
        assert mat["ok"] is True
        assert mat["assessment"]["附件核对"]["实际收到材料"].count("A7-复核说明页.pdf") == 1

        # 凭首次退回编号回查缺件原因与全部签署归属
        trace = rf.trace_return("RT-A7-001")
        assert trace is not None
        assert trace["原因代码"] == "缺附件"
        assert "数据附件" in trace["缺件原因"]
        chain = {(o["意见编号"], o["签署轮次"], o["签署类型"]) for o in trace["意见与签署"]}
        assert ("OP-A7-R1-001", 1, "原稿签署") in chain
        assert any(round_no == 2 and kind == "本轮复审签署" for _, round_no, kind in chain)
        assert len(trace["返工事项"]) == 1
        # 原签稿可回查，且迟到意见挂在原签稿上
        original = rf.draft_detail(d1["id"])
        assert any(o["id"] == late_op["id"] for o in original["opinions"])


class TestChangedAbstractBranch:
    """另一次：换摘要且换附件，旧意见不能成为新摘要审核依据。"""

    def test_changed_fragment_invalidates_old_opinion_but_round2_trace_separate(self):
        code = "CHG1"
        abstract_v1 = "CHG1 摘要第一版：初步回收率约九成，缺少公式。"
        cid = _create_conclusion(code, abstract_v1, attachments="CHG1-旧数据.xlsx")

        ret = rf.create_return({
            "结论编号": code, "稿次序号": 1, "原因代码": "摘要依据不足",
            "缺件原因": "摘要缺少计算公式，附件为旧版。",
            "评审员": "顾衡",
        })
        assert ret["ok"]
        return_no = ret["return"]["退回编号"]
        assert return_no.startswith(f"RT-{code}-")

        op = rf.record_opinion({
            "结论编号": code, "稿次序号": 1, "签署人": "顾衡",
            "评审意见": "请补充回收率公式与判定阈值，并更换新版附件。",
        })
        assert op["ok"] and op["opinion"]["签署轮次"] == 1

        new_abstract = "CHG1 摘要第二版（修订）：回收率=(测得量/加入量)×100%，判定区间 90%~110%，三组均合格。"
        sup = rf.supplement(return_no, {
            "结论摘要": new_abstract,
            "数据附件": ["CHG1-新数据-11月.xlsx", "CHG1-新曲线.png"],
            "负责人": "沈知行",
        })
        assert sup["ok"]
        d2 = sup["draft"]
        assert d2["摘要指纹"] != fragment_hash(abstract_v1)

        asm = rf.assess({"结论编号": code, "轮次": 2})
        assert asm["摘要复核"]["待办"] is True
        assert asm["摘要复核"]["是否需要重新读原摘要"] is True
        assert len(asm["摘要复核"]["可采用原意见"]) == 0
        cmp = asm["摘要复核"]["片段比对"][0]
        assert cmp["片段未变"] is False and cmp["可采用原意见"] is False

        sign = rf.sign_round(sup["round"]["id"], {"签署人": "顾衡", "复审结论": "通过"})
        assert sign["ok"]
        assert sign["signature"]["签署轮次"] == 2

        # 第二轮签署与首次退回分别回查
        trace = rf.trace_return(return_no)
        assert trace["首次退回"]["退回编号"] == return_no
        assert trace["来源稿次"]["稿次编号"] == f"D-{code}-1"
        rounds = {r["轮次"]: r for r in trace["轮次链"]}
        assert rounds[1]["签署状态"] == "已签署" and rounds[2]["签署状态"] == "已签署"
        opinions = {(o["签署轮次"], o["签署类型"]) for o in trace["意见与签署"]}
        assert (1, "原稿签署") in opinions and (2, "本轮复审签署") in opinions

        # 结论同步到待审清单且可签收
        conclusion = rf._find_conclusion_row(code)
        assert conclusion["status"] == "待确认"
        confirmed, _ = SERVICES["conclusion"].run_action(cid, "结论审核")
        assert confirmed["status"] == "已确认"


class TestDedupAndDispatchRules:
    def test_rework_uniqueness_per_return(self):
        ret = rf._find_return(return_no="RT-A8-001")
        t1, created1 = rf._ensure_rework(ret)
        t2, created2 = rf._ensure_rework(ret)
        assert created1 is False and created2 is False
        assert t1["id"] == t2["id"]
        assert len(rf.list_rework("A8")) == 1

    def test_missing_conclusion_rejected(self):
        res = rf.create_return({"结论编号": "NOT-EXIST-A7"})
        assert res["ok"] is False
        assert "未找到" in res["message"]

    def test_missing_attachment_blocked_for_missing_attachment_return(self):
        res = rf.supplement("RT-A7-001", {"结论摘要": "whatever"})
        # A7 已在主剧情测试中补过件且回放；这里用 A8 退回单验证缺附件校验语义：
        # A8 原因不是缺附件，应允许；改用新建缺附件退回验证拦截。
        code = "DEDUP1"
        _create_conclusion(code, "DEDUP1 摘要", attachments="")
        r = rf.create_return({"结论编号": code, "原因代码": "缺附件", "缺件原因": "无附件"})
        assert r["ok"]
        blocked = rf.supplement(r["return"]["退回编号"], {"结论摘要": "DEDUP1 摘要"})
        assert blocked["ok"] is False
        assert "附件" in blocked["message"]
        ok = rf.supplement(r["return"]["退回编号"], {"数据附件": ["d.csv"]})
        assert ok["ok"] is True

    def test_chinese_action_dispatch(self):
        code = "DISP1"
        _create_conclusion(code, "DISP1 摘要内容", attachments="old.xlsx")
        r = rf.dispatch({"action": "退回稿件", "结论编号": code, "原因代码": "缺附件", "缺件原因": "缺数据附件"})
        assert r["ok"]
        return_no = r["return"]["退回编号"]
        s = rf.dispatch({"action": "提交第二稿", "退回编号": return_no, "数据附件": ["new.csv"], "结论摘要": "DISP1 摘要内容"})
        assert s["ok"] and s["draft"]["稿次"] == "第二稿"
        o = rf.dispatch({"action": "登记迟到意见", "结论编号": code, "稿次序号": 1, "评审意见": "原摘要需补充说明"})
        assert o["ok"] and o["opinion"]["迟到"] is True
        a = rf.dispatch({"action": "核对补件", "结论编号": code, "轮次": 2})
        assert a["ok"] and "结论" in a
        sign = rf.dispatch({"action": "第二轮签署", "结论编号": code, "轮次": 2, "签署人": "复审员"})
        assert sign["ok"]
        t = rf.dispatch({"action": "回查退回", "退回编号": return_no})
        assert t["ok"] and t["退回编号"] == return_no
        bad = rf.dispatch({"action": "不存在的动作"})
        assert bad["ok"] is False


def test_fragment_hash_normalizes_whitespace():
    assert fragment_hash("A 摘要\n文本") == fragment_hash("A摘要文本")
    assert fragment_hash("不同文本") != fragment_hash("A摘要文本")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
