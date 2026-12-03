"""复审轮次领域的纯函数与常量：片段指纹、附件指纹、稿次命名与动作词汇。

这里不依赖 store / FastAPI，供领域服务和示例种子共同使用，
保证「快照指纹」在写入种子数据与运行时比对时算法完全一致。
"""
from __future__ import annotations

import hashlib
import re
from typing import Any

# 复审流转使用的持久化集合（Store 的 modules 表中每个 key 对应一份行列表）。
COLLECTION_RETURNS = "review_return"
COLLECTION_DRAFTS = "review_draft"
COLLECTION_ROUNDS = "review_round"
COLLECTION_OPINIONS = "review_opinion"
COLLECTION_REWORK = "rework_task"
COLLECTION_MATERIALS = "review_material"

FLOW_COLLECTIONS = (
    COLLECTION_RETURNS,
    COLLECTION_DRAFTS,
    COLLECTION_ROUNDS,
    COLLECTION_OPINIONS,
    COLLECTION_REWORK,
    COLLECTION_MATERIALS,
)

# 退回单 / 轮次 / 返工事项的状态词。
RETURN_OPEN = "待补正"
RETURN_SUPPLEMENTED = "已补正"
RETURN_REVIEWING = "复审中"
RETURN_CLOSED = "已关闭"

DRAFT_SUBMITTED = "待复审"
DRAFT_RETURNED = "已退回"
DRAFT_SIGNED = "已签署"

ROUND_PENDING = "待复审"
ROUND_RETURNED = "已退回"
ROUND_SIGNED = "已签署"

REWORK_OPEN = "待处理"
REWORK_DONE = "已补正"

SIGNATURE_ORIGINAL = "原稿签署"
SIGNATURE_ROUND = "本轮复审签署"

CN_NUMERALS = {
    1: "第一稿",
    2: "第二稿",
    3: "第三稿",
    4: "第四稿",
    5: "第五稿",
}

# 中文动作分派词表：脚本化验收可以直接用业务语言调用 /api/review-flow/actions。
ACTION_VOCABULARY: dict[str, str] = {
    "退回稿件": "return",
    "退回": "return",
    "办理退回": "return",
    "补正提交": "supplement",
    "提交补件": "supplement",
    "提交第二稿": "supplement",
    "提交新稿": "supplement",
    "切换第二稿": "supplement",
    "登记迟到意见": "late_opinion",
    "补录第一轮意见": "late_opinion",
    "迟到意见": "late_opinion",
    "登记评审意见": "opinion",
    "评审意见登记": "opinion",
    "核对补件": "assess",
    "复审核对": "assess",
    "摘要复核判断": "assess",
    "判断摘要复核": "assess",
    "复审评估": "assess",
    "第二轮签署": "sign",
    "办理第二轮签署": "sign",
    "办理签署": "sign",
    "复审签署": "sign",
    "登记补件": "material",
    "补件登记": "material",
    "登记材料": "material",
    "回查退回": "trace",
    "退回回查": "trace",
}


def draft_label(seq: int) -> str:
    return CN_NUMERALS.get(seq, f"第{seq}稿")


def normalize_fragment(text: Any) -> str:
    """归一化被评片段：去全部空白，避免换行/空格差异造成误判。"""
    return re.sub(r"\s+", "", str(text or ""))


def fragment_hash(text: Any) -> str:
    """被评片段（如结论摘要）的 SHA-256 指纹；用于核实对应片段本次是否变过。"""
    return hashlib.sha256(normalize_fragment(text).encode("utf-8")).hexdigest()


def short_hash(digest: str, length: int = 12) -> str:
    return digest[:length]


def normalize_attachments(value: Any) -> list[str]:
    """把字符串（分隔符/换行）或列表归一化为去重后的附件名列表，保持出现顺序。"""
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        raw: list[str] = [str(item) for item in value]
    else:
        text = str(value)
        raw = re.split(r"[;；,，\n\r\t、|]+", text)
    items: list[str] = []
    for item in raw:
        name = item.strip()
        if name and name not in items:
            items.append(name)
    return items


def attachments_fingerprint(items: list[str]) -> str:
    """附件清单指纹：排序后哈希，清单内容一致即视为收到同一批材料。"""
    normalized = sorted(normalize_attachments(items))
    return hashlib.sha256("\n".join(normalized).encode("utf-8")).hexdigest()


def pick(payload: dict[str, Any], *names: str, default: Any = None) -> Any:
    """按多个候选键名取参数，兼容中文字段与英文别名。"""
    for name in names:
        if name in payload and payload[name] is not None and payload[name] != "":
            return payload[name]
    return default


def as_bool(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "是", "真", "迟到"}
