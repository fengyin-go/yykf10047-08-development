"""复审轮次领域服务：退回重提的状态流转、轮次签署归属与片段核验。

业务规则（与验收剧情一一对应）：

1. 每次退回生成唯一「退回编号」并回填实验结论的退回意见与补正入口；
   同一稿次的同一次退回重复提交，只复用同一条退回单与同一条待处理返工记录。
2. 每次补正提交形成新的稿次快照（摘要片段 + 附件清单 + 指纹），快照内容不可变；
   新稿次开启新一轮复审，轮次号与稿次序号一致。
3. 评审意见/签署必须绑定具体稿次快照（原签稿），其归属轮次永远是被评稿次的轮次：
   第一轮意见即使迟到，也只是对第一稿原签稿的签署，不能计作第二轮签字。
4. 复审核对按「实际收到的材料」与片段指纹判断：
   原意见绑定的指纹与当前稿次片段指纹一致，才可核实「对应片段本次没有变过」并沿用；
   指纹不一致则旧意见不能作为新摘要的审核依据，摘要复核重新成为待办。
5. 每一轮的签署是独立动作，生成该轮自己的签署记录；第二轮签署后把复审结果
   同步到实验结论待审清单（conclusion 模块置为待确认），负责人可据此登记补件/签收。
6. 凭首次退回编号可回查缺件原因以及全部稿次、意见、签署的分别归属。
"""
from __future__ import annotations

from datetime import date
from typing import Any

from app import review_domain as dom
from app.store import store


def _today() -> str:
    return date.today().isoformat()


class ReviewFlowService:
    """复审轮次用例服务；路由层只做参数透传，所有流转规则集中在此。"""

    # ------------------------------------------------------------------ 查询
    def list_returns(self, conclusion_no: str | None = None, status: str | None = None) -> list[dict[str, Any]]:
        rows = list(store.rows(dom.COLLECTION_RETURNS))
        if conclusion_no:
            rows = [r for r in rows if str(r.get("结论编号")) == str(conclusion_no)]
        if status:
            rows = [r for r in rows if r.get("status") == status]
        return rows

    def list_drafts(self, conclusion_no: str | None = None) -> list[dict[str, Any]]:
        rows = list(store.rows(dom.COLLECTION_DRAFTS))
        if conclusion_no:
            rows = [r for r in rows if str(r.get("结论编号")) == str(conclusion_no)]
        return sorted(rows, key=lambda r: (str(r.get("结论编号")), int(r.get("稿次序号", 0))))

    def list_rounds(self, conclusion_no: str | None = None) -> list[dict[str, Any]]:
        rows = list(store.rows(dom.COLLECTION_ROUNDS))
        if conclusion_no:
            rows = [r for r in rows if str(r.get("结论编号")) == str(conclusion_no)]
        return sorted(rows, key=lambda r: (str(r.get("结论编号")), int(r.get("轮次", 0))))

    def list_opinions(self, conclusion_no: str | None = None) -> list[dict[str, Any]]:
        rows = list(store.rows(dom.COLLECTION_OPINIONS))
        if conclusion_no:
            rows = [r for r in rows if str(r.get("结论编号")) == str(conclusion_no)]
        return rows

    def list_rework(self, conclusion_no: str | None = None, status: str | None = None) -> list[dict[str, Any]]:
        rows = list(store.rows(dom.COLLECTION_REWORK))
        if conclusion_no:
            rows = [r for r in rows if str(r.get("结论编号")) == str(conclusion_no)]
        if status:
            rows = [r for r in rows if r.get("status") == status]
        return rows

    def list_materials(self, conclusion_no: str | None = None) -> list[dict[str, Any]]:
        rows = list(store.rows(dom.COLLECTION_MATERIALS))
        if conclusion_no:
            rows = [r for r in rows if str(r.get("结论编号")) == str(conclusion_no)]
        return rows

    def bundle(self, conclusion_no: str | None = None) -> dict[str, Any]:
        return {
            "returns": self.list_returns(conclusion_no),
            "drafts": self.list_drafts(conclusion_no),
            "rounds": self.list_rounds(conclusion_no),
            "opinions": self.list_opinions(conclusion_no),
            "rework": self.list_rework(conclusion_no),
            "materials": self.list_materials(conclusion_no),
        }

    def overview(self, conclusion_no: str | None = None) -> dict[str, Any]:
        data = self.bundle(conclusion_no)
        if conclusion_no:
            latest_round = self._latest_round(conclusion_no)
            assessment = self._compute_assessment(latest_round) if latest_round else None
            data["assessment"] = assessment
            data["case"] = self.case_view(conclusion_no)
        else:
            cases = []
            for no in sorted({r.get("结论编号") for r in data["returns"]}):
                cases.append(self.case_view(str(no)))
            data["cases"] = cases
            data["stats"] = {
                "returns": len(data["returns"]),
                "open_returns": sum(1 for r in data["returns"] if r.get("status") != dom.RETURN_CLOSED),
                "pending_rework": sum(1 for r in data["rework"] if r.get("status") == dom.REWORK_OPEN),
                "pending_rounds": sum(1 for r in data["rounds"] if r.get("签署状态") != "已签署"),
                "signed_rounds": sum(1 for r in data["rounds"] if r.get("签署状态") == "已签署"),
                "opinions": len(data["opinions"]),
            }
        return data

    def case_view(self, conclusion_no: str) -> dict[str, Any]:
        data = self.bundle(conclusion_no)
        conclusion = self._find_conclusion_row(conclusion_no)
        latest_round = self._latest_round(conclusion_no)
        return {
            "结论编号": conclusion_no,
            "结论行": conclusion,
            "open_return": next((r for r in data["returns"] if r.get("status") != dom.RETURN_CLOSED), None),
            "latest_round": latest_round,
            "latest_assessment": self._compute_assessment(latest_round) if latest_round else None,
            **data,
        }

    def draft_detail(self, draft_id: int) -> dict[str, Any] | None:
        draft = store.find(dom.COLLECTION_DRAFTS, draft_id)
        if draft is None:
            return None
        opinions = [o for o in store.rows(dom.COLLECTION_OPINIONS) if o.get("稿次id") == draft["id"]]
        round_row = next((r for r in store.rows(dom.COLLECTION_ROUNDS) if r.get("稿次id") == draft["id"]), None)
        return {"draft": draft, "opinions": opinions, "round": round_row, "原签稿": draft}

    def trace_return(self, return_no: str) -> dict[str, Any] | None:
        ret = self._find_return(return_no=return_no)
        if ret is None:
            return None
        drafts = store.rows(dom.COLLECTION_DRAFTS)
        rounds = store.rows(dom.COLLECTION_ROUNDS)
        opinions = store.rows(dom.COLLECTION_OPINIONS)
        rework = store.rows(dom.COLLECTION_REWORK)
        materials = store.rows(dom.COLLECTION_MATERIALS)

        source_draft = next((d for d in drafts if d["id"] == ret.get("稿次id")), None)
        source_round = next((r for r in rounds if r.get("稿次id") == ret.get("稿次id")), None)
        correction_drafts = [d for d in drafts if d.get("补正自退回编号") == return_no]
        involved_draft_ids = {ret.get("稿次id"), *(d["id"] for d in correction_drafts)}
        chain_rounds = [r for r in rounds if r.get("稿次id") in involved_draft_ids]
        chain_opinions = [o for o in opinions if o.get("稿次id") in involved_draft_ids]
        chain_rework = [t for t in rework if t.get("退回编号") == return_no]
        chain_materials = [m for m in materials if m.get("退回编号") == return_no or m.get("结论编号") == ret.get("结论编号")]

        timeline: list[dict[str, Any]] = []
        if source_draft:
            timeline.append({"date": str(source_draft.get("提交日期", "")), "phase": 0,
                            "event": f"提交{source_draft.get('稿次')}（{source_draft['稿次编号']}）原稿快照留档"})
        timeline.append({"date": str(ret.get("退回日期", "")), "phase": 1,
                         "event": f"首次退回 {return_no}：{ret.get('原因代码')}——{ret.get('缺件原因', '')}"})
        for op in sorted(chain_opinions, key=lambda o: (int(o.get("签署轮次", 0)), str(o.get("签署日期", "")))):
            timeline.append({
                "date": str(op.get("签署日期", "")), "phase": 2 if op.get("签署类型") == dom.SIGNATURE_ORIGINAL else 4,
                "event": f"第{op.get('签署轮次')}轮{op.get('签署类型', '意见')} {op.get('意见编号')}（签署人 {op.get('签署人')}）绑定 {op.get('稿次编号')}",
            })
        for d in correction_drafts:
            timeline.append({"date": str(d.get("提交日期", "")), "phase": 3,
                             "event": f"补正提交{d.get('稿次')}（{d['稿次编号']}），附件 {len(d.get('附件清单', []))} 项，指纹 {d.get('摘要指纹短')}"})
        for r in chain_rounds:
            if r.get("签署状态") == "已签署" and r.get("签署日期"):
                verdict = r.get("复审结论") or "原稿签署"
                timeline.append({"date": str(r.get("签署日期")), "phase": 4,
                                  "event": f"第{r.get('轮次')}轮签署完成（{verdict}，{r.get('签署人')}）"})
        timeline.sort(key=lambda e: (str(e.get("date", "")), int(e.get("phase", 9))))
        for event in timeline:
            event.pop("phase", None)

        return {
            "ok": True,
            "退回编号": return_no,
            "首次退回": ret,
            "缺件原因": ret.get("缺件原因"),
            "原因代码": ret.get("原因代码"),
            "来源稿次": source_draft,
            "来源轮次": source_round,
            "补正稿次": correction_drafts,
            "轮次链": sorted(chain_rounds, key=lambda r: int(r.get("轮次", 0))),
            "意见与签署": chain_opinions,
            "返工事项": chain_rework,
            "补件登记": chain_materials,
            "timeline": timeline,
            "回查说明": (
                f"凭首次退回编号 {return_no} 可查到缺件原因「{ret.get('原因代码')}」；"
                f"第一轮签署仅绑定 {ret.get('稿次编号')} 原签稿，"
                "后续轮次签署各自独立留痕，可分别回查。"
            ),
        }

    # ------------------------------------------------------------------ 退回
    def create_return(self, payload: dict[str, Any]) -> dict[str, Any]:
        conclusion_no = dom.pick(payload, "结论编号", "conclusion_no", "conclusionNo", "结论")
        conclusion = self._conclusion_from_payload(payload)
        if not conclusion_no and conclusion is not None:
            conclusion_no = str(conclusion.get("结论编号"))
        if not conclusion_no:
            return {"ok": False, "message": "退回缺少结论编号（如 A7）"}
        if conclusion is None:
            return {"ok": False, "message": f"未找到实验结论「{conclusion_no}」，请先在实验结论模块登记"}

        seq = self._int(dom.pick(payload, "稿次序号", "draft_seq"), default=1)
        label = dom.pick(payload, "稿次", "draft_label") or dom.draft_label(seq)
        return_seq = self._int(dom.pick(payload, "退回序号", "return_seq"), default=1)
        explicit_code = dom.pick(payload, "退回编号", "return_no", "returnNo")

        returns = store.rows(dom.COLLECTION_RETURNS)
        # 幂等：同一稿次的同一次退回（自然键或显式退回编号）重复提交，只复用原退回单。
        existing = self._find_return(
            return_no=explicit_code,
            natural=(str(conclusion_no), seq, return_seq),
        )
        if existing is not None:
            rework, _ = self._ensure_rework(existing)
            self._backfill_conclusion_return(str(conclusion_no), existing)
            return {
                "ok": True,
                "duplicated": True,
                "message": f"同一稿次的同一次退回「{existing['退回编号']}」已存在，重复提交未新增退回单；返工事项仅保留一条（{rework['返工编号']}）",
                "return": existing,
                "rework": rework,
            }

        draft = self._resolve_draft(str(conclusion_no), seq=seq, label=label, payload=payload)
        if draft is None:
            # 结论已登记但还没有稿次快照：以当前结论内容留档第一稿快照。
            draft = self._snapshot_from_conclusion(conclusion, seq=seq, label=label, submitter=dom.pick(payload, "负责人", "提交人", "owner"))

        code = explicit_code or self._next_return_code(str(conclusion_no))
        if any(r.get("退回编号") == code for r in returns):
            code = self._next_return_code(str(conclusion_no))
        reason_code = dom.pick(payload, "原因代码", "退回原因", "reason_code", "reason") or "缺附件"
        detail = dom.pick(payload, "缺件原因", "原因详情", "detail", "reason_detail") or self._default_reason_detail(reason_code, label)
        opinion = dom.pick(payload, "退回意见", "评审意见", "意见", "opinion") or (
            f"{conclusion_no} {label}因「{reason_code}」退回：{detail} "
            f"请通过结论页补正入口补正后提交下一稿；退回编号 {code} 可随时回查原因。"
        )
        owner = dom.pick(payload, "负责人", "owner") or conclusion.get("负责人") or "负责人"
        return_date = dom.pick(payload, "退回日期", "return_date") or _today()
        rework_code = f"RW-{conclusion_no}-{len([r for r in returns if str(r.get('结论编号')) == str(conclusion_no)]) + 1:03d}"
        dedup_key = f"{conclusion_no}|{draft['稿次编号']}|R{return_seq}"

        ret = {
            "status": dom.RETURN_OPEN,
            "pending": True,
            "abnormal": True,
            "退回编号": code,
            "结论编号": str(conclusion_no),
            "结论id": conclusion.get("id"),
            "稿次id": draft["id"],
            "稿次编号": draft["稿次编号"],
            "稿次": label,
            "稿次序号": seq,
            "退回轮次": seq,
            "退回序号": return_seq,
            "原因代码": reason_code,
            "缺件原因": detail,
            "退回意见": opinion,
            "补正入口": f"POST /api/review-flow/returns/{code}/supplement",
            "附件要求": dom.normalize_attachments(dom.pick(payload, "附件要求", "required_attachments")),
            "负责人": str(owner),
            "退回日期": str(return_date),
            "返工编号": rework_code,
            "去重键": dedup_key,
            "备注": dom.pick(payload, "备注", "remark") or "",
        }
        with store.edit(dom.COLLECTION_RETURNS):
            rows = store.rows(dom.COLLECTION_RETURNS)
            ret["id"] = self._next_id(rows)
            rows.append(ret)

        round_row = self._ensure_round_for_draft(draft, ret, reviewer=dom.pick(payload, "评审员", "reviewer"))
        rework, created = self._ensure_rework(ret)
        self._backfill_conclusion_return(str(conclusion_no), ret)

        return {
            "ok": True,
            "duplicated": False,
            "rework_created": created,
            "message": f"已退回 {conclusion_no} {label}，退回编号 {code}；缺件意见已回填结论页并开放补正入口，返工事项 {rework['返工编号']} 已登记",
            "return": ret,
            "draft": draft,
            "round": round_row,
            "rework": rework,
            "correction_entry": {
                "method": "POST",
                "path": f"/api/review-flow/returns/{code}/supplement",
                "测试入口": f"button[data-testid='correction-entry-{code}']",
            },
        }

    # ------------------------------------------------------------------ 补正 / 新稿
    def supplement(self, return_no: str | None, payload: dict[str, Any]) -> dict[str, Any]:
        ret = self._find_return(return_no=return_no) if return_no else None
        if ret is None:
            conclusion_no = dom.pick(payload, "结论编号", "conclusion_no", "结论")
            ret = self._find_open_return(str(conclusion_no)) if conclusion_no else None
        if ret is None:
            return {"ok": False, "message": f"找不到退回单「{return_no}」，无法办理补正"}
        if ret.get("status") == dom.RETURN_CLOSED:
            return {"ok": False, "message": f"退回单 {ret['退回编号']} 已关闭，不能再提交补正"}

        conclusion_no = str(ret["结论编号"])
        conclusion = self._find_conclusion_row(conclusion_no)

        abstract = dom.pick(payload, "结论摘要", "摘要", "abstract")
        if not abstract and conclusion is not None:
            abstract = conclusion.get("结论摘要")
        if not dom.normalize_fragment(abstract):
            return {"ok": False, "message": "补正稿缺少结论摘要内容"}
        attachments = dom.normalize_attachments(dom.pick(payload, "数据附件", "附件", "附件清单", "attachments"))
        if ret.get("原因代码") == "缺附件" and not attachments:
            return {"ok": False, "message": "该退回原因为「缺附件」，补正必须实际登记至少一个数据附件"}

        abstract_digest = dom.fragment_hash(abstract)
        attach_digest = dom.attachments_fingerprint(attachments)

        # 重复提交同一退回的同一稿内容：回放已生成的补正稿，不新增稿次/轮次/返工。
        correction_drafts = [
            d for d in store.rows(dom.COLLECTION_DRAFTS)
            if d.get("补正自退回编号") == ret["退回编号"]
        ]
        replay = next(
            (d for d in correction_drafts if d.get("摘要指纹") == abstract_digest and d.get("附件指纹") == attach_digest),
            None,
        )
        idem_key = dom.pick(payload, "幂等键", "idempotency_key", "submit_key")
        if replay is None and idem_key:
            replay = next((d for d in correction_drafts if d.get("提交键") == str(idem_key)), None)
        if replay is not None:
            round_row = next((r for r in store.rows(dom.COLLECTION_ROUNDS) if r.get("稿次id") == replay["id"]), None)
            rework = next((t for t in store.rows(dom.COLLECTION_REWORK) if t.get("退回编号") == ret["退回编号"]), None)
            return {
                "ok": True,
                "replayed": True,
                "message": f"同一退回 {ret['退回编号']} 的重复提交已去重：沿用 {replay['稿次编号']}（{replay['稿次']}），未重复生成复审轮次与返工记录",
                "return": ret,
                "draft": replay,
                "round": round_row,
                "rework": rework,
            }

        all_drafts = store.rows(dom.COLLECTION_DRAFTS)
        seq = max((int(d.get("稿次序号", 0)) for d in all_drafts if str(d.get("结论编号")) == conclusion_no), default=0) + 1
        label = dom.pick(payload, "稿次", "draft_label") or dom.draft_label(seq)
        submitter = dom.pick(payload, "负责人", "提交人", "owner") or (conclusion or {}).get("负责人") or ret.get("负责人") or "负责人"
        submit_key = str(idem_key) if idem_key else dom.fragment_hash(f"{conclusion_no}|{ret['退回编号']}|{seq}|{abstract_digest}|{attach_digest}")

        draft = self._build_draft_row(
            code=f"D-{conclusion_no}-{seq}",
            conclusion_no=conclusion_no,
            conclusion_row_id=(conclusion or {}).get("id"),
            seq=seq,
            label=label,
            abstract=str(abstract),
            attachments=attachments,
            status=dom.DRAFT_SUBMITTED,
            submitter=str(submitter),
            submitted_date=str(dom.pick(payload, "提交日期", "submit_date") or _today()),
            returned_by=None,
            corrected_for=ret["退回编号"],
            note=str(dom.pick(payload, "稿次说明", "备注", "note") or f"针对 {ret['退回编号']} 的补正稿快照"),
            submit_key=submit_key,
        )
        with store.edit(dom.COLLECTION_DRAFTS):
            rows = store.rows(dom.COLLECTION_DRAFTS)
            draft["id"] = self._next_id(rows)
            rows.append(draft)

        round_row = self._ensure_round_for_draft(
            draft,
            ret,
            reviewer=dom.pick(payload, "评审员", "复审员", "reviewer"),
            is_correction=True,
        )

        # 返工事项始终与退回单一一对应：只更新同一条，不新增；退回单进入已补正。
        with store.edit(dom.COLLECTION_REWORK):
            tasks = store.rows(dom.COLLECTION_REWORK)
            task = next((t for t in tasks if t.get("退回编号") == ret["退回编号"]), None)
            if task is not None:
                task["status"] = dom.REWORK_DONE
                task["pending"] = False
                task["abnormal"] = False
                task["提交次数"] = int(task.get("提交次数", 0)) + 1
                task["补正稿次编号"] = draft["稿次编号"]
                task["最近提交日期"] = draft["提交日期"]
        with store.edit(dom.COLLECTION_RETURNS):
            returns = store.rows(dom.COLLECTION_RETURNS)
            active_return = next((r for r in returns if r["id"] == ret["id"]), None)
            if active_return is not None and active_return["status"] == dom.RETURN_OPEN:
                active_return["status"] = dom.RETURN_SUPPLEMENTED
                active_return["pending"] = True
                active_return["补正稿次编号"] = draft["稿次编号"]

        self._sync_conclusion_content(conclusion_no, abstract=str(abstract), attachments=attachments,
                                     owner=str(submitter), draft=draft, return_no=ret["退回编号"])

        return {
            "ok": True,
            "replayed": False,
            "message": f"补件已登记并切换到 {label}（{draft['稿次编号']}）：附件 {len(attachments)} 项；已开启第 {seq} 轮复审，原退回 {ret['退回编号']} 仍可回查",
            "return": ret,
            "draft": draft,
            "round": round_row,
            "rework": next((t for t in store.rows(dom.COLLECTION_REWORK) if t.get("退回编号") == ret["退回编号"]), None),
        }

    # ------------------------------------------------------------------ 意见 / 迟到签署
    def record_opinion(self, payload: dict[str, Any], *, force_late: bool = False) -> dict[str, Any]:
        draft = self._resolve_opinion_draft(payload)
        if draft is None:
            return {"ok": False, "message": "登记意见需要指定被评稿次（稿次id/稿次编号，或结论编号+稿次/轮次/退回编号）"}
        content = dom.pick(payload, "评审意见", "意见内容", "意见", "opinion", "comment")
        if not dom.normalize_fragment(content):
            return {"ok": False, "message": "评审意见内容不能为空"}

        conclusion_no = str(draft["结论编号"])
        target_round_seq = int(draft.get("稿次序号", 1))
        latest_seq = max((int(r.get("轮次", 0)) for r in store.rows(dom.COLLECTION_ROUNDS)
                          if str(r.get("结论编号")) == conclusion_no), default=target_round_seq)
        arrive_late = force_late or dom.as_bool(dom.pick(payload, "迟到", "arrived_late", "late"), default=False) \
            or target_round_seq < latest_seq
        signer = dom.pick(payload, "签署人", "评审员", "评审人", "reviewer", "signer") or "评审员"
        fragment_field = dom.pick(payload, "片段字段", "fragment_field") or draft.get("片段字段") or "结论摘要"

        round_row = next((r for r in store.rows(dom.COLLECTION_ROUNDS) if r.get("稿次id") == draft["id"]), None)
        if round_row is None:
            ret = self._find_return(return_no=draft.get("触发退回编号")) if draft.get("触发退回编号") else None
            round_row = self._ensure_round_for_draft(draft, ret, reviewer=signer)

        opinion_seq = len([o for o in store.rows(dom.COLLECTION_OPINIONS)
                           if str(o.get("结论编号")) == conclusion_no and int(o.get("签署轮次", 0)) == target_round_seq]) + 1
        opinion = {
            "status": "已签署",
            "pending": False,
            "abnormal": False,
            "意见编号": f"OP-{conclusion_no}-R{target_round_seq}-{opinion_seq:03d}",
            "结论编号": conclusion_no,
            "签署轮次": target_round_seq,
            "登记时最新轮次": latest_seq,
            "迟到": bool(arrive_late),
            "稿次id": draft["id"],
            "稿次编号": draft["稿次编号"],
            "原签稿指纹": draft["摘要指纹"],
            "片段字段": fragment_field,
            "意见类型": dom.pick(payload, "意见类型", "opinion_type") or "摘要复核",
            "签署类型": dom.SIGNATURE_ORIGINAL,
            "意见内容": str(content),
            "签署人": str(signer),
            "签署日期": str(dom.pick(payload, "签署日期", "signed_date") or _today()),
            "绑定说明": f"对被评原稿 {draft['稿次编号']}（{draft['稿次']}）的签署，仅对该快照「{fragment_field}」片段负责。",
            "备注": str(dom.pick(payload, "备注", "remark") or ""),
        }
        with store.edit(dom.COLLECTION_OPINIONS):
            rows = store.rows(dom.COLLECTION_OPINIONS)
            opinion["id"] = self._next_id(rows)
            rows.append(opinion)

        # 关键归属：只把被评稿次所属轮次记为已签署，绝不触碰后续轮次。
        with store.edit(dom.COLLECTION_ROUNDS):
            rounds = store.rows(dom.COLLECTION_ROUNDS)
            target = next((r for r in rounds if r["id"] == round_row["id"]), None)
            if target is not None:
                target["签署状态"] = "已签署"
                target["签署意见id"] = opinion["id"]
                target["签署人"] = opinion["签署人"]
                target["签署日期"] = opinion["签署日期"]
                if target.get("status") == dom.ROUND_PENDING:
                    target["status"] = dom.ROUND_SIGNED
                    target["pending"] = False

        updated_round = next(r for r in store.rows(dom.COLLECTION_ROUNDS) if r["id"] == round_row["id"])
        later_label = dom.draft_label(latest_seq) if latest_seq != target_round_seq else draft["稿次"]
        message = (
            f"意见已记录为对原签稿 {draft['稿次编号']}（{draft['稿次']}）的签署"
            f"{'（迟到补录）' if arrive_late else ''}，归属第 {target_round_seq} 轮；"
            f"该签署不能计作第 {latest_seq} 轮（{later_label}）的签字，第二轮须另行签署。"
        )
        return {"ok": True, "message": message, "opinion": opinion, "round": updated_round,
                "attribution": {"签署轮次": target_round_seq, "登记时最新轮次": latest_seq,
                                "迟到": bool(arrive_late), "原签稿": draft["稿次编号"]}}

    # ------------------------------------------------------------------ 复审核对
    def assess(self, payload: dict[str, Any]) -> dict[str, Any]:
        round_row = self._resolve_round(payload)
        if round_row is None:
            return {"ok": False, "message": "复审核对需要指定结论编号（或轮次id）"}
        assessment = self._compute_assessment(round_row, payload)
        with store.edit(dom.COLLECTION_ROUNDS):
            rounds = store.rows(dom.COLLECTION_ROUNDS)
            target = next((r for r in rounds if r["id"] == round_row["id"]), None)
            if target is not None:
                target["最近核对"] = {
                    "日期": _today(),
                    "摘要复核待办": assessment["摘要复核"]["待办"],
                    "附件缺件": assessment["附件核对"]["缺件"],
                    "可采用原意见数": len(assessment["摘要复核"]["可采用原意见"]),
                    "结论": assessment["结论"],
                }
        return assessment

    def _compute_assessment(self, round_row: dict[str, Any], payload: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = payload or {}
        conclusion_no = str(round_row["结论编号"])
        draft = store.find(dom.COLLECTION_DRAFTS, int(round_row["稿次id"]))
        if draft is None:
            return {"ok": False, "message": f"轮次 {round_row.get('轮次')} 缺少稿次快照"}

        field = dom.pick(payload, "片段字段", "fragment_field") or draft.get("片段字段") or "结论摘要"
        receipts = [m for m in store.rows(dom.COLLECTION_MATERIALS)
                    if str(m.get("结论编号")) == conclusion_no]
        receipt_names = dom.normalize_attachments([m.get("材料名称") for m in receipts])
        received = list(dict.fromkeys([*draft.get("附件清单", []), *receipt_names]))

        origin_return = self._find_return(return_no=round_row.get("对应退回编号") or round_row.get("产出退回编号"))
        required: list[str] = []
        if origin_return and origin_return.get("原因代码") == "缺附件":
            required = dom.normalize_attachments(origin_return.get("附件要求")) or ["数据附件"]
        attachment_missing = not received or (bool(required) and not any(
            any(req in name or name in req for name in received) for req in required
        ))
        attachment_check = {
            "应补材料": required,
            "实际收到材料": received,
            "补件登记记录": [{"材料编号": m.get("材料编号"), "材料名称": m.get("材料名称"), "登记人": m.get("登记人")} for m in receipts],
            "缺件": bool(attachment_missing),
            "结论": "附件已收到，可进入内容核对" if not attachment_missing else "实际收到材料不足，仍需补传附件",
        }

        current_digest = draft["摘要指纹"]
        comparisons: list[dict[str, Any]] = []
        for op in store.rows(dom.COLLECTION_OPINIONS):
            if str(op.get("结论编号")) != conclusion_no:
                continue
            if op.get("片段字段", "结论摘要") != field:
                continue
            if int(op.get("签署轮次", 0)) >= int(round_row.get("轮次", 1)):
                continue  # 只拿此前轮次的意见来核验沿用
            unchanged = op.get("原签稿指纹") == current_digest
            comparisons.append({
                "意见编号": op.get("意见编号"),
                "原签署轮次": op.get("签署轮次"),
                "原签稿": op.get("稿次编号"),
                "原签稿指纹": op.get("原签稿指纹"),
                "本次稿次": draft["稿次编号"],
                "本次指纹": current_digest,
                "片段字段": field,
                "片段未变": bool(unchanged),
                "可采用原意见": bool(unchanged),
                "意见摘要": str(op.get("意见内容", ""))[:80],
                "核验说明": (
                    f"指纹一致（{dom.short_hash(current_digest)}）：{field} 对应片段本次没有变过，该原意见可核实沿用"
                    if unchanged else
                    f"指纹不一致（原 {dom.short_hash(str(op.get('原签稿指纹', '')))} → 现 {dom.short_hash(current_digest)}）：{field} 片段已变更，旧意见不能作为本次审核依据"
                ),
            })
        adoptable = [c for c in comparisons if c["可采用原意见"]]
        abstract_needed = not adoptable

        if not comparisons:
            abstract_reason = f"此前没有针对「{field}」的签署意见，第 {round_row.get('轮次')} 轮需正常复核摘要。"
        elif abstract_needed:
            changed = [c for c in comparisons if not c["片段未变"]]
            abstract_reason = (
                f"有 {len(changed)} 条原意见绑定的「{field}」片段与当前 {draft['稿次编号']} 指纹不一致，"
                "对应片段本次发生过变化，旧意见不能成为新摘要的审核依据，必须重新读/复核新摘要。"
            )
        else:
            abstract_reason = (
                f"原意见绑定的「{field}」片段与当前 {draft['稿次编号']} 指纹完全一致，"
                f"已核实对应片段本次没有变过，可采用 {len(adoptable)} 条原意见，第二轮无需重新读原摘要。"
            )

        todos: list[str] = []
        if attachment_missing:
            todos.append("补传缺失附件（" + "、".join(required or ["数据附件"]) + "）")
        if abstract_needed:
            todos.append(f"重新复核{field}")
        if round_row.get("签署状态") != "已签署":
            todos.append(f"办理第 {round_row.get('轮次')} 轮签署（本轮签字不能由第一轮签署替代）")
        else:
            todos.append("本轮已签署")

        if abstract_needed and not attachment_missing:
            verdict = f"第 {round_row.get('轮次')} 轮复审核对：附件已按实际收到材料核验；{abstract_reason}待办：{'；'.join(todos)}。"
        elif not abstract_needed and not attachment_missing:
            verdict = (
                f"第 {round_row.get('轮次')} 轮复审核对：仅需核对补传的 {len(received)} 项附件；"
                f"{abstract_reason}复审员无需重新读原摘要，但仍须独立办理第二轮签署。待办：{'；'.join(todos)}。"
            )
        else:
            verdict = f"第 {round_row.get('轮次')} 轮复审核对：{attachment_check['结论']}；{abstract_reason}待办：{'；'.join(todos)}。"

        return {
            "ok": True,
            "结论编号": conclusion_no,
            "目标轮次": round_row.get("轮次"),
            "目标稿次": {"id": draft["id"], "稿次编号": draft["稿次编号"], "稿次": draft["稿次"], "摘要指纹": current_digest},
            "实际收到材料": attachment_check,
            "附件核对": attachment_check,
            "摘要复核": {
                "待办": bool(abstract_needed),
                "是否需要重新读原摘要": bool(abstract_needed),
                "原因": abstract_reason,
                "片段比对": comparisons,
                "可采用原意见": adoptable,
            },
            "待办事项": todos,
            "签署状态": round_row.get("签署状态"),
            "结论": verdict,
        }

    # ------------------------------------------------------------------ 轮次签署
    def sign_round(self, round_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        round_row = store.find(dom.COLLECTION_ROUNDS, int(round_id))
        if round_row is None:
            return {"ok": False, "message": f"复审轮次 {round_id} 不存在"}
        if round_row.get("签署状态") == "已签署" and not dom.as_bool(dom.pick(payload, "允许重签", "force"), default=False):
            return {"ok": False, "message": f"第 {round_row.get('轮次')} 轮已完成签署；每轮签署独立留痕，不能用旧签署替代或重复签字"}

        draft = store.find(dom.COLLECTION_DRAFTS, int(round_row["稿次id"]))
        if draft is None:
            return {"ok": False, "message": f"轮次 {round_row['id']} 对应的稿次快照缺失"}
        decision = str(dom.pick(payload, "复审结论", "签署结论", "result", "decision") or "通过")
        signer = str(dom.pick(payload, "签署人", "复审员", "评审员", "reviewer", "signer")
                     or round_row.get("复审员") or round_row.get("评审员") or "复审员")
        opinion_text = str(dom.pick(payload, "评审意见", "签署意见", "意见内容", "opinion", "comment")
                           or f"第 {round_row.get('轮次')} 轮复审签署：{decision}。")
        today = str(dom.pick(payload, "签署日期", "signed_date") or _today())
        conclusion_no = str(round_row["结论编号"])

        signature = {
            "status": "已签署",
            "pending": False,
            "abnormal": "退回" in decision,
            "意见编号": f"OP-{conclusion_no}-R{round_row['轮次']}-S{self._sign_seq(conclusion_no, int(round_row['轮次'])):03d}",
            "结论编号": conclusion_no,
            "签署轮次": int(round_row["轮次"]),
            "登记时最新轮次": int(round_row["轮次"]),
            "迟到": False,
            "稿次id": draft["id"],
            "稿次编号": draft["稿次编号"],
            "原签稿指纹": draft["摘要指纹"],
            "片段字段": draft.get("片段字段") or "结论摘要",
            "意见类型": "复审签署",
            "签署类型": dom.SIGNATURE_ROUND,
            "意见内容": opinion_text,
            "签署人": signer,
            "签署日期": today,
            "绑定说明": f"对第 {round_row['轮次']} 轮稿次 {draft['稿次编号']}（{draft['稿次']}）的本轮独立签署。",
            "复审结论": decision,
            "备注": str(dom.pick(payload, "备注", "remark") or ""),
        }
        with store.edit(dom.COLLECTION_OPINIONS):
            rows = store.rows(dom.COLLECTION_OPINIONS)
            signature["id"] = self._next_id(rows)
            rows.append(signature)

        with store.edit(dom.COLLECTION_ROUNDS):
            rounds = store.rows(dom.COLLECTION_ROUNDS)
            target = next((r for r in rounds if r["id"] == round_row["id"]), None)
            target["status"] = dom.ROUND_SIGNED
            target["pending"] = False
            target["abnormal"] = "退回" in decision
            target["签署状态"] = "已签署"
            target["签署意见id"] = signature["id"]
            target["复审结论"] = decision
            target["签署人"] = signer
            target["签署日期"] = today
            target["同步结论清单"] = True
            target["同步日期"] = today

        new_return = None
        conclusion_row = None
        if "退回" in decision:
            new_return = self.create_return({
                "结论编号": conclusion_no,
                "稿次id": draft["id"],
                "稿次": draft["稿次"],
                "稿次序号": draft["稿次序号"],
                "退回序号": int(round_row["轮次"]) + 1,
                "原因代码": dom.pick(payload, "原因代码", "reason_code") or "复审退回",
                "缺件原因": opinion_text,
                "退回意见": f"第 {round_row['轮次']} 轮复审结论为退回：{opinion_text}",
                "评审员": signer,
                "负责人": dom.pick(payload, "负责人", "owner"),
            })
        else:
            # 本轮签署通过：关闭它所响应的首次/上一次退回单（记录仍可凭编号回查）。
            origin_code = round_row.get("对应退回编号")
            if origin_code:
                with store.edit(dom.COLLECTION_RETURNS):
                    returns = store.rows(dom.COLLECTION_RETURNS)
                    origin = next((r for r in returns if r.get("退回编号") == origin_code), None)
                    if origin is not None and origin["status"] != dom.RETURN_CLOSED:
                        origin["status"] = dom.RETURN_CLOSED
                        origin["pending"] = False
                        origin["关闭轮次"] = int(round_row["轮次"])
                        origin["关闭日期"] = today
            conclusion_row = self._sync_conclusion_signed(conclusion_no, round_row, decision, opinion_text, signer, today)

        return {
            "ok": True,
            "message": (
                f"第 {round_row['轮次']} 轮签署已完成（{decision}，签署人 {signer}），"
                f"签署记录 {signature['意见编号']} 独立绑定 {draft['稿次编号']}；"
                + ("复审退回已生成新的退回单与返工事项。" if new_return and new_return.get("ok")
                   else f"复审结果已同步到实验结论「{conclusion_no}」待审清单（状态：待确认），负责人可办理结论签收或再次登记补件。")
            ),
            "signature": signature,
            "round": {**round_row, "status": dom.ROUND_SIGNED, "签署状态": "已签署"},
            "conclusion": conclusion_row,
            "new_return": new_return,
        }

    # ------------------------------------------------------------------ 补件登记
    def register_material(self, payload: dict[str, Any]) -> dict[str, Any]:
        conclusion_no = dom.pick(payload, "结论编号", "conclusion_no", "结论")
        if not conclusion_no:
            return {"ok": False, "message": "登记补件缺少结论编号"}
        round_row = self._resolve_round(payload) or self._latest_round(str(conclusion_no))
        names = dom.normalize_attachments(dom.pick(payload, "材料名称", "材料", "附件", "附件清单", "materials"))
        name = dom.pick(payload, "材料名称", "material_name") or (names[0] if names else None)
        if not name:
            return {"ok": False, "message": "登记补件缺少材料名称"}
        existing = store.rows(dom.COLLECTION_MATERIALS)
        seq = len([m for m in existing if str(m.get("结论编号")) == str(conclusion_no)]) + 1
        material = {
            "status": "已登记",
            "pending": False,
            "abnormal": False,
            "材料编号": f"MAT-{conclusion_no}-{seq:03d}",
            "结论编号": str(conclusion_no),
            "轮次": round_row.get("轮次") if round_row else dom.pick(payload, "轮次", default=None),
            "退回编号": (round_row or {}).get("对应退回编号") or dom.pick(payload, "退回编号", "return_no"),
            "材料名称": str(name),
            "材料类型": str(dom.pick(payload, "材料类型", "material_type") or "补件材料"),
            "说明": str(dom.pick(payload, "说明", "备注", "remark") or ""),
            "登记人": str(dom.pick(payload, "登记人", "负责人", "owner") or (round_row or {}).get("复审员") or "负责人"),
            "登记日期": str(dom.pick(payload, "登记日期", "register_date") or _today()),
        }
        with store.edit(dom.COLLECTION_MATERIALS):
            rows = store.rows(dom.COLLECTION_MATERIALS)
            material["id"] = self._next_id(rows)
            rows.append(material)

        assessment = self._compute_assessment(round_row) if round_row else None
        return {"ok": True, "message": f"补件材料「{name}」已登记（{material['材料编号']}），复审核对已按实际收到材料刷新",
                "material": material, "assessment": assessment}

    # ------------------------------------------------------------------ 动作分派
    def dispatch(self, payload: dict[str, Any]) -> dict[str, Any]:
        action = str(dom.pick(payload, "action", "动作") or "").strip()
        kind = dom.ACTION_VOCABULARY.get(action)
        if kind is None:
            return {"ok": False, "message": f"动作「{action}」不属于复审轮次可执行范围；可选：{'、'.join(sorted(set(dom.ACTION_VOCABULARY)))}"}
        body = {k: v for k, v in payload.items() if k not in ("action", "动作")}
        if kind == "return":
            return self.create_return(body)
        if kind == "supplement":
            return self.supplement(dom.pick(body, "退回编号", "return_no"), body)
        if kind == "late_opinion":
            return self.record_opinion(body, force_late=True)
        if kind == "opinion":
            return self.record_opinion(body)
        if kind == "assess":
            return self.assess(body)
        if kind == "sign":
            round_id = dom.pick(body, "轮次id", "round_id", "roundId")
            if round_id is None:
                latest = self._resolve_round(body) or (self._latest_round(str(dom.pick(body, "结论编号", "conclusion_no") or "")) if dom.pick(body, "结论编号") else None)
                round_id = latest["id"] if latest else None
            if round_id is None:
                return {"ok": False, "message": "签署缺少轮次id或结论编号"}
            return self.sign_round(int(round_id), body)
        if kind == "material":
            return self.register_material(body)
        if kind == "trace":
            code = dom.pick(body, "退回编号", "return_no")
            traced = self.trace_return(str(code)) if code else None
            return traced or {"ok": False, "message": "回查缺少退回编号"}
        return {"ok": False, "message": f"未实现的动作：{action}"}

    # ------------------------------------------------------------------ 内部工具
    def _next_id(self, rows: list[dict[str, Any]]) -> int:
        return max((int(r.get("id", 0)) for r in rows), default=0) + 1

    def _int(self, value: Any, default: int = 0) -> int:
        try:
            return int(str(value).strip())
        except (TypeError, ValueError):
            return default

    def _find_conclusion_row(self, conclusion_no: str) -> dict[str, Any] | None:
        return next((r for r in store.rows("conclusion") if str(r.get("结论编号")) == str(conclusion_no)), None)

    def _conclusion_from_payload(self, payload: dict[str, Any]) -> dict[str, Any] | None:
        cid = dom.pick(payload, "结论id", "结论ID", "conclusion_id", "conclusionId")
        if cid is not None:
            try:
                cid_int = int(cid)
            except (TypeError, ValueError):
                cid_int = None
            if cid_int is not None:
                row = store.find("conclusion", cid_int)
                if row is not None:
                    return row
        no = dom.pick(payload, "结论编号", "conclusion_no", "conclusionNo", "结论")
        if no:
            return self._find_conclusion_row(str(no))
        return None

    def _find_return(self, *, return_no: Any = None, natural: tuple[str, int, int] | None = None) -> dict[str, Any] | None:
        rows = store.rows(dom.COLLECTION_RETURNS)
        if return_no:
            found = next((r for r in rows if r.get("退回编号") == str(return_no)), None)
            if found:
                return found
        if natural:
            no, seq, ret_seq = natural
            return next(
                (r for r in rows
                 if str(r.get("结论编号")) == str(no)
                 and int(r.get("稿次序号", 0)) == seq
                 and int(r.get("退回序号", 1)) == ret_seq),
                None,
            )
        return None

    def _find_open_return(self, conclusion_no: str) -> dict[str, Any] | None:
        opens = [r for r in store.rows(dom.COLLECTION_RETURNS)
                 if str(r.get("结论编号")) == str(conclusion_no) and r.get("status") != dom.RETURN_CLOSED]
        return max(opens, key=lambda r: int(r.get("id", 0)), default=None)

    def _latest_round(self, conclusion_no: str) -> dict[str, Any] | None:
        rounds = self.list_rounds(conclusion_no)
        return max(rounds, key=lambda r: int(r.get("轮次", 0)), default=None)

    def _resolve_round(self, payload: dict[str, Any]) -> dict[str, Any] | None:
        rid = dom.pick(payload, "轮次id", "round_id", "roundId")
        if rid is not None:
            return store.find(dom.COLLECTION_ROUNDS, self._int(rid))
        no = dom.pick(payload, "结论编号", "conclusion_no", "结论")
        seq = dom.pick(payload, "轮次", "round_no", "round")
        if no and seq is not None:
            return next((r for r in store.rows(dom.COLLECTION_ROUNDS)
                         if str(r.get("结论编号")) == str(no) and int(r.get("轮次", 0)) == self._int(seq)), None)
        if no:
            return self._latest_round(str(no))
        return None

    def _resolve_draft(self, conclusion_no: str, *, seq: int, label: str, payload: dict[str, Any]) -> dict[str, Any] | None:
        did = dom.pick(payload, "稿次id", "draft_id", "draftId")
        if did is not None:
            row = store.find(dom.COLLECTION_DRAFTS, self._int(did))
            if row and str(row.get("结论编号")) == conclusion_no:
                return row
        code = dom.pick(payload, "稿次编号", "draft_no", "draftCode")
        if code:
            row = next((d for d in store.rows(dom.COLLECTION_DRAFTS) if d.get("稿次编号") == str(code)), None)
            if row:
                return row
        drafts = [d for d in store.rows(dom.COLLECTION_DRAFTS) if str(d.get("结论编号")) == conclusion_no]
        return next((d for d in drafts if int(d.get("稿次序号", 0)) == seq), None)

    def _resolve_opinion_draft(self, payload: dict[str, Any]) -> dict[str, Any] | None:
        did = dom.pick(payload, "稿次id", "draft_id", "draftId")
        if did is not None:
            return store.find(dom.COLLECTION_DRAFTS, self._int(did))
        code = dom.pick(payload, "稿次编号", "draft_no", "draftCode")
        if code:
            return next((d for d in store.rows(dom.COLLECTION_DRAFTS) if d.get("稿次编号") == str(code)), None)
        return_no = dom.pick(payload, "退回编号", "return_no")
        if return_no:
            ret = self._find_return(return_no=return_no)
            if ret:
                return store.find(dom.COLLECTION_DRAFTS, int(ret["稿次id"]))
        no = dom.pick(payload, "结论编号", "conclusion_no", "结论")
        seq = dom.pick(payload, "稿次序号", "draft_seq") or dom.pick(payload, "轮次", "round_no", "round")
        label = dom.pick(payload, "稿次", "draft_label")
        if no:
            drafts = [d for d in store.rows(dom.COLLECTION_DRAFTS) if str(d.get("结论编号")) == str(no)]
            if seq is not None:
                return next((d for d in drafts if int(d.get("稿次序号", 0)) == self._int(seq)), None)
            if label:
                return next((d for d in drafts if d.get("稿次") == str(label)), None)
            return min(drafts, key=lambda d: int(d.get("稿次序号", 0)), default=None)
        return None

    def _build_draft_row(self, *, code: str, conclusion_no: str, conclusion_row_id: Any, seq: int, label: str,
                         abstract: str, attachments: list[str], status: str, submitter: str, submitted_date: str,
                         returned_by: str | None, corrected_for: str | None, note: str, submit_key: str) -> dict[str, Any]:
        abstract_digest = dom.fragment_hash(abstract)
        attach_digest = dom.attachments_fingerprint(attachments)
        return {
            "status": status,
            "pending": status == dom.DRAFT_SUBMITTED,
            "abnormal": False,
            "稿次编号": code,
            "结论编号": conclusion_no,
            "结论行id": conclusion_row_id,
            "稿次": label,
            "稿次序号": seq,
            "片段字段": "结论摘要",
            "结论摘要": abstract,
            "摘要指纹": abstract_digest,
            "摘要指纹短": dom.short_hash(abstract_digest),
            "数据附件": "；".join(attachments),
            "附件清单": attachments,
            "附件指纹": attach_digest,
            "内容指纹": dom.fragment_hash(f"{abstract_digest}|{attach_digest}"),
            "提交人": submitter,
            "提交日期": submitted_date,
            "触发退回编号": returned_by,
            "补正自退回编号": corrected_for,
            "提交键": submit_key,
            "快照不可变": True,
            "备注": note,
        }

    def _snapshot_from_conclusion(self, conclusion: dict[str, Any], *, seq: int, label: str, submitter: Any) -> dict[str, Any]:
        draft = self._build_draft_row(
            code=f"D-{conclusion.get('结论编号')}-{seq}",
            conclusion_no=str(conclusion.get("结论编号")),
            conclusion_row_id=conclusion.get("id"),
            seq=seq,
            label=label,
            abstract=str(conclusion.get("结论摘要") or ""),
            attachments=dom.normalize_attachments(conclusion.get("数据附件")),
            status=dom.DRAFT_RETURNED,
            submitter=str(submitter or conclusion.get("负责人") or "负责人"),
            submitted_date=_today(),
            returned_by=None,
            corrected_for=None,
            note="退回时以结论当前内容留存的稿次快照（原签稿）。",
            submit_key="",
        )
        with store.edit(dom.COLLECTION_DRAFTS):
            rows = store.rows(dom.COLLECTION_DRAFTS)
            draft["id"] = self._next_id(rows)
            rows.append(draft)
        return draft

    def _ensure_round_for_draft(self, draft: dict[str, Any], ret: dict[str, Any] | None, *,
                                reviewer: Any = None, is_correction: bool = False) -> dict[str, Any]:
        rounds = store.rows(dom.COLLECTION_ROUNDS)
        existing = next((r for r in rounds if r.get("稿次id") == draft["id"]), None)
        if existing is not None:
            return existing
        seq = int(draft.get("稿次序号", 1))
        round_row = {
            "status": dom.ROUND_PENDING if is_correction else dom.ROUND_RETURNED,
            "pending": is_correction,
            "abnormal": not is_correction,
            "轮次": seq,
            "结论编号": draft["结论编号"],
            "稿次id": draft["id"],
            "稿次编号": draft["稿次编号"],
            "对应退回编号": (ret or {}).get("退回编号") or draft.get("补正自退回编号") or draft.get("触发退回编号"),
            "产出退回编号": None if is_correction else (ret or {}).get("退回编号"),
            "评审员": str(reviewer or "评审员"),
            "复审员": str(reviewer or "复审员"),
            "发起日期": _today(),
            "签署状态": "未签署",
            "签署意见id": None,
            "复审结论": None,
            "同步结论清单": False,
            "最近核对": None,
            "备注": "补正新稿开启的复审轮次" if is_correction else "退回第一稿对应的评审轮次",
        }
        if is_correction:
            round_row["复审员"] = str(reviewer or "复审员")
        with store.edit(dom.COLLECTION_ROUNDS):
            rows = store.rows(dom.COLLECTION_ROUNDS)
            round_row["id"] = self._next_id(rows)
            rows.append(round_row)
        return round_row

    def _ensure_rework(self, ret: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        with store.edit(dom.COLLECTION_REWORK):
            tasks = store.rows(dom.COLLECTION_REWORK)
            task = next((t for t in tasks if t.get("退回编号") == ret["退回编号"]), None)
            if task is not None:
                return task, False
            task = {
                "status": dom.REWORK_OPEN,
                "pending": True,
                "abnormal": True,
                "返工编号": ret.get("返工编号") or f"RW-{ret['结论编号']}-{ret.get('id', 0)}",
                "结论编号": ret["结论编号"],
                "退回编号": ret["退回编号"],
                "稿次id": ret.get("稿次id"),
                "稿次": ret.get("稿次"),
                "稿次序号": ret.get("稿次序号"),
                "原因代码": ret.get("原因代码"),
                "事项": f"针对 {ret['退回编号']}（{ret.get('原因代码')}）完成补正并提交下一稿：{ret.get('缺件原因', '')}",
                "去重键": ret.get("去重键") or ret["退回编号"],
                "创建日期": ret.get("退回日期") or _today(),
                "提交次数": 0,
                "补正稿次编号": None,
                "最近提交日期": None,
            }
            task["id"] = self._next_id(tasks)
            tasks.append(task)
            return task, True

    def _next_return_code(self, conclusion_no: str) -> str:
        suffixes = []
        for r in store.rows(dom.COLLECTION_RETURNS):
            code = str(r.get("退回编号", ""))
            prefix = f"RT-{conclusion_no}-"
            if code.startswith(prefix):
                try:
                    suffixes.append(int(code[len(prefix):]))
                except ValueError:
                    pass
        return f"RT-{conclusion_no}-{(max(suffixes, default=0) + 1):03d}"

    def _sign_seq(self, conclusion_no: str, round_seq: int) -> int:
        return len([o for o in store.rows(dom.COLLECTION_OPINIONS)
                    if str(o.get("结论编号")) == conclusion_no and int(o.get("签署轮次", 0)) == round_seq
                    and o.get("签署类型") == dom.SIGNATURE_ROUND]) + 1

    def _default_reason_detail(self, reason_code: str, label: str) -> str:
        defaults = {
            "缺附件": f"{label}未随稿提交必需的数据附件，无法核对实验依据。",
            "摘要问题": f"{label}结论摘要表述不完整，需补充关键方法与数据。",
            "依据不足": f"{label}结论所依据的材料不充分，需补正后重新复审。",
        }
        return defaults.get(reason_code, f"{label}评审未通过：{reason_code}，请按意见补正。")

    def _backfill_conclusion_return(self, conclusion_no: str, ret: dict[str, Any]) -> None:
        marker = f"【退回 {ret['退回编号']}·{ret.get('原因代码')}】{ret.get('退回意见', '')}"
        with store.edit("conclusion"):
            rows = store.rows("conclusion")
            row = next((r for r in rows if str(r.get("结论编号")) == str(conclusion_no)), None)
            if row is None:
                row = {"id": self._next_id(rows), "status": "草稿", "pending": True, "abnormal": True,
                       "结论编号": conclusion_no, "关联方案": "", "结论摘要": "", "数据附件": "", "负责人": ret.get("负责人", "")}
                rows.append(row)
            row["status"] = "草稿"
            row["pending"] = True
            row["abnormal"] = True
            row["退回编号"] = ret["退回编号"]
            row["退回意见"] = ret.get("退回意见")
            row["补正状态"] = dom.RETURN_OPEN
            note = str(row.get("附注") or "")
            if ret["退回编号"] not in note:
                row["附注"] = (note + " " + marker).strip()

    def _sync_conclusion_content(self, conclusion_no: str, *, abstract: str, attachments: list[str],
                                 owner: str, draft: dict[str, Any], return_no: str) -> None:
        marker = f"【补正 {draft['稿次编号']}】已提交{draft['稿次']}，附件 {len(attachments)} 项；对应退回 {return_no}"
        with store.edit("conclusion"):
            rows = store.rows("conclusion")
            row = next((r for r in rows if str(r.get("结论编号")) == str(conclusion_no)), None)
            if row is None:
                return
            row["结论摘要"] = abstract
            row["数据附件"] = "；".join(attachments)
            if owner:
                row["负责人"] = owner
            row["补正状态"] = dom.RETURN_SUPPLEMENTED
            note = str(row.get("附注") or "")
            if draft["稿次编号"] not in note:
                row["附注"] = (note + " " + marker).strip()

    def _sync_conclusion_signed(self, conclusion_no: str, round_row: dict[str, Any], decision: str,
                                opinion_text: str, signer: str, today: str) -> dict[str, Any] | None:
        marker = f"[复审第{round_row.get('轮次')}轮已签署·{decision}] {opinion_text}（签署人 {signer}，{today}）"
        with store.edit("conclusion"):
            rows = store.rows("conclusion")
            row = next((r for r in rows if str(r.get("结论编号")) == str(conclusion_no)), None)
            if row is None:
                return None
            row["status"] = "待确认"
            row["pending"] = True
            row["abnormal"] = False
            row["最新复审轮次"] = round_row.get("轮次")
            row["复审状态"] = f"第{round_row.get('轮次')}轮已签署（{decision}）"
            row["签收入口"] = "POST /api/conclusion/{id}/actions action=结论审核"
            note = str(row.get("附注") or "")
            if f"复审第{round_row.get('轮次')}轮已签署" not in note:
                row["附注"] = (note + " " + marker).strip()
            return dict(row)


review_flow = ReviewFlowService()
