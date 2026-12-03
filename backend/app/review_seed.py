"""复审轮次的仓内示例剧情种子。

A7：第一稿因「缺附件」被首次退回（RT-A7-001），返工事项待处理；
    第一稿快照已留存，第一轮针对原摘要的意见尚未送达（由验收流程迟到补录）。
A8：第一稿因「摘要依据不足且附件陈旧」被退回（RT-A8-001），
    且第一轮摘要意见已签署在原签稿上，用于演示换摘要+换附件后旧意见失效。

这些数据会在 Store 初始化时与其余 18 个模块一起写入 SQLite。
"""
from __future__ import annotations

from typing import Any

from app.review_domain import (
    attachments_fingerprint,
    fragment_hash,
    short_hash,
)

A7_CONCLUSION_NO = "A7"
A7_ABSTRACT_V1 = (
    "A7 结论摘要（第一稿）：本研究对 A7 项目三组平行样本开展 72 小时培养观测，"
    "OD600 均值由 0.12 升至 0.94，加标回收率 96.8%，批间相对偏差 2.1%，"
    "表明该批次实验结论可重复。"
)

A8_CONCLUSION_NO = "A8"
A8_ABSTRACT_V1 = (
    "A8 结论摘要（第一稿）：A8 方法学复核显示回收率约九成，结果总体可用，"
    "但未写明计算公式与判定阈值，附件为旧版记录模板。"
)


def _draft(
    *,
    row_id: int,
    code: str,
    conclusion_no: str,
    conclusion_row_id: int,
    seq: int,
    abstract: str,
    attachments: list[str],
    status: str,
    submitter: str,
    submitted_date: str,
    returned_by: str | None,
    corrected_for: str | None,
    note: str,
) -> dict[str, Any]:
    abstract_digest = fragment_hash(abstract)
    attach_digest = attachments_fingerprint(attachments)
    return {
        "id": row_id,
        "status": status,
        "pending": status not in ("已签署",),
        "abnormal": False,
        "稿次编号": code,
        "结论编号": conclusion_no,
        "结论行id": conclusion_row_id,
        "稿次": f"第{['一', '二', '三', '四', '五'][seq - 1]}稿",
        "稿次序号": seq,
        "片段字段": "结论摘要",
        "结论摘要": abstract,
        "摘要指纹": abstract_digest,
        "摘要指纹短": short_hash(abstract_digest),
        "数据附件": "；".join(attachments),
        "附件清单": list(attachments),
        "附件指纹": attach_digest,
        "内容指纹": fragment_hash(f"{abstract_digest}|{attach_digest}"),
        "提交人": submitter,
        "提交日期": submitted_date,
        "触发退回编号": returned_by,
        "补正自退回编号": corrected_for,
        "提交键": "",
        "快照不可变": True,
        "备注": note,
    }


def build_review_flow_seed() -> dict[str, list[dict[str, Any]]]:
    a7_draft1 = _draft(
        row_id=1,
        code="D-A7-1",
        conclusion_no=A7_CONCLUSION_NO,
        conclusion_row_id=4,
        seq=1,
        abstract=A7_ABSTRACT_V1,
        attachments=[],
        status="已退回",
        submitter="林岚",
        submitted_date="2026-11-28",
        returned_by="RT-A7-001",
        corrected_for=None,
        note="A7 第一稿原稿快照：数据附件为空，是第一轮签署（含迟到摘要意见）绑定的原签稿。",
    )
    a8_draft1 = _draft(
        row_id=2,
        code="D-A8-1",
        conclusion_no=A8_CONCLUSION_NO,
        conclusion_row_id=5,
        seq=1,
        abstract=A8_ABSTRACT_V1,
        attachments=["A8-原始记录-旧版.xlsx", "A8-校验曲线-旧版.png"],
        status="已退回",
        submitter="沈知行",
        submitted_date="2026-11-30",
        returned_by="RT-A8-001",
        corrected_for=None,
        note="A8 第一稿原稿快照：摘要与旧版附件均被退回，第一轮意见已签署在本快照上。",
    )

    returns = [
        {
            "id": 1,
            "status": "待补正",
            "pending": True,
            "abnormal": True,
            "退回编号": "RT-A7-001",
            "结论编号": A7_CONCLUSION_NO,
            "结论id": 4,
            "稿次id": 1,
            "稿次编号": "D-A7-1",
            "稿次": "第一稿",
            "稿次序号": 1,
            "退回轮次": 1,
            "退回序号": 1,
            "原因代码": "缺附件",
            "缺件原因": (
                "第一稿提交时「数据附件」为空：缺少原始观测表与数据文件，"
                "复审员无法核对结论所依据的数据。"
            ),
            "退回意见": (
                "A7 第一稿因缺附件退回：请负责人在结论页通过补正入口补传全部数据附件；"
                "摘要未修改时可沿用原摘要文本。补正后提交第二稿，"
                "退回编号 RT-A7-001 全程可回查缺件原因。"
            ),
            "补正入口": "POST /api/review-flow/returns/RT-A7-001/supplement",
            "附件要求": ["原始观测表", "数据文件"],
            "负责人": "林岚",
            "退回日期": "2026-12-01",
            "返工编号": "RW-A7-001",
            "去重键": "A7|D-A7-1|R1",
            "备注": "首次退回；第二轮仍凭本编号回查缺件原因。",
        },
        {
            "id": 2,
            "status": "待补正",
            "pending": True,
            "abnormal": True,
            "退回编号": "RT-A8-001",
            "结论编号": A8_CONCLUSION_NO,
            "结论id": 5,
            "稿次id": 2,
            "稿次编号": "D-A8-1",
            "稿次": "第一稿",
            "稿次序号": 1,
            "退回轮次": 1,
            "退回序号": 1,
            "原因代码": "摘要依据不足",
            "缺件原因": (
                "第一稿摘要未写明回收率计算公式与判定阈值，"
                "所附数据文件为旧版模板，需同时更换摘要与附件。"
            ),
            "退回意见": (
                "A8 第一稿退回：摘要需补充方法学依据，附件需替换为 11 月版原始记录；"
                "原摘要意见仅对第一稿快照有效，换摘要后不得作为第二稿审核依据。"
            ),
            "补正入口": "POST /api/review-flow/returns/RT-A8-001/supplement",
            "附件要求": ["11月版原始记录", "新版校验曲线"],
            "负责人": "沈知行",
            "退回日期": "2026-12-02",
            "返工编号": "RW-A8-001",
            "去重键": "A8|D-A8-1|R1",
            "备注": "换摘要+换附件分支的首次退回。",
        },
    ]

    rounds = [
        {
            "id": 1,
            "status": "已退回",
            "pending": True,
            "abnormal": True,
            "轮次": 1,
            "结论编号": A7_CONCLUSION_NO,
            "稿次id": 1,
            "稿次编号": "D-A7-1",
            "对应退回编号": "RT-A7-001",
            "产出退回编号": "RT-A7-001",
            "评审员": "陈评",
            "复审员": "周复",
            "发起日期": "2026-11-29",
            "签署状态": "未签署",
            "签署意见id": None,
            "复审结论": None,
            "同步结论清单": False,
            "最近核对": None,
            "备注": "第一轮因缺附件作出退回；针对原摘要的意见在第二稿提交后才迟到，须补录为第一稿签署，不能计作第二轮签字。",
        },
        {
            "id": 2,
            "status": "已退回",
            "pending": True,
            "abnormal": True,
            "轮次": 1,
            "结论编号": A8_CONCLUSION_NO,
            "稿次id": 2,
            "稿次编号": "D-A8-1",
            "对应退回编号": "RT-A8-001",
            "产出退回编号": "RT-A8-001",
            "评审员": "顾衡",
            "复审员": "顾衡",
            "发起日期": "2026-12-01",
            "签署状态": "已签署",
            "签署意见id": 1,
            "复审结论": "退回",
            "签署人": "顾衡",
            "签署日期": "2026-12-02",
            "同步结论清单": False,
            "最近核对": None,
            "备注": "A8 第一轮摘要意见已正常签署在 D-A8-1 原签稿上。",
        },
    ]

    opinions = [
        {
            "id": 1,
            "status": "已签署",
            "pending": False,
            "abnormal": False,
            "意见编号": "OP-A8-R1-001",
            "结论编号": A8_CONCLUSION_NO,
            "签署轮次": 1,
            "登记时最新轮次": 1,
            "迟到": False,
            "稿次id": 2,
            "稿次编号": "D-A8-1",
            "原签稿指纹": a8_draft1["摘要指纹"],
            "片段字段": "结论摘要",
            "意见类型": "摘要复核",
            "签署类型": "原稿签署",
            "意见内容": (
                "A8 第一稿摘要的方法学描述缺少回收率计算公式与判定阈值，"
                "请补充后再议；附件需替换为 11 月版原始记录与新版校验曲线。"
            ),
            "签署人": "顾衡",
            "签署日期": "2026-12-02",
            "绑定说明": "对被评原稿 D-A8-1（第一稿）的签署，仅对该快照片段负责。",
            "备注": "换摘要后本意见不得成为新摘要的审核依据。",
        },
    ]

    rework = [
        {
            "id": 1,
            "status": "待处理",
            "pending": True,
            "abnormal": True,
            "返工编号": "RW-A7-001",
            "结论编号": A7_CONCLUSION_NO,
            "退回编号": "RT-A7-001",
            "稿次id": 1,
            "稿次": "第一稿",
            "稿次序号": 1,
            "原因代码": "缺附件",
            "事项": "补传 A7 第一稿缺失的数据附件（原始观测表、数据文件），经补正入口提交第二稿。",
            "去重键": "A7|D-A7-1|R1",
            "创建日期": "2026-12-01",
            "提交次数": 0,
            "补正稿次编号": None,
            "最近提交日期": None,
        },
        {
            "id": 2,
            "status": "待处理",
            "pending": True,
            "abnormal": True,
            "返工编号": "RW-A8-001",
            "结论编号": A8_CONCLUSION_NO,
            "退回编号": "RT-A8-001",
            "稿次id": 2,
            "稿次": "第一稿",
            "稿次序号": 1,
            "原因代码": "摘要依据不足",
            "事项": "重写 A8 摘要方法学段落并更换 11 月版附件，经补正入口提交第二稿。",
            "去重键": "A8|D-A8-1|R1",
            "创建日期": "2026-12-02",
            "提交次数": 0,
            "补正稿次编号": None,
            "最近提交日期": None,
        },
    ]

    materials: list[dict[str, Any]] = []

    return {
        "review_return": returns,
        "review_draft": [a7_draft1, a8_draft1],
        "review_round": rounds,
        "review_opinion": opinions,
        "rework_task": rework,
        "review_material": materials,
    }


# 需要追加到通用「实验结论」模块的 A7 / A8 结论行，
# 让结论页直接看到退回回填意见与补正入口的数据来源。
FLOW_CONCLUSION_ROWS: list[dict[str, Any]] = [
    {
        "id": 4,
        "status": "草稿",
        "pending": True,
        "abnormal": True,
        "结论编号": A7_CONCLUSION_NO,
        "关联方案": "A7 三组平行样本培养观测方案",
        "结论摘要": A7_ABSTRACT_V1,
        "数据附件": "",
        "负责人": "林岚",
        "退回编号": "RT-A7-001",
        "退回意见": "A7 第一稿因缺附件退回：请补传全部数据附件后提交第二稿。",
        "补正状态": "待补正",
        "附注": "【退回 RT-A7-001·缺附件】A7 第一稿因缺附件退回，已开放补正入口；凭退回编号可回查缺件原因。",
    },
    {
        "id": 5,
        "status": "草稿",
        "pending": True,
        "abnormal": True,
        "结论编号": A8_CONCLUSION_NO,
        "关联方案": "A8 检测方法学复核方案",
        "结论摘要": A8_ABSTRACT_V1,
        "数据附件": "A8-原始记录-旧版.xlsx；A8-校验曲线-旧版.png",
        "负责人": "沈知行",
        "退回编号": "RT-A8-001",
        "退回意见": "A8 第一稿摘要依据不足且附件陈旧，请更换摘要与附件后提交第二稿。",
        "补正状态": "待补正",
        "附注": "【退回 RT-A8-001·摘要依据不足】A8 第一稿退回，需同时更换摘要与附件。",
    },
]
