# 实验记录协作台

实验室人员协同管理实验方案、试剂配制批次和观测记录，按项目归属核对实验结论。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 实验项目 | `project` | 实验项目 | 项目名称、立项日期、研究目标 |
| 实验方案 | `protocol` | 实验方案 | 方案编号、方案版本、适用范围 |
| 试剂配制 | `reagent` | 试剂配制 | 试剂名称、配制日期、批次编号 |
| 样本登记 | `sample` | 样本 | 样本编号、样本类型、采集日期 |
| 观测记录 | `observation` | 观测记录 | 观测时间、观测指标、测量数值 |
| 仪器校准 | `instrument` | 仪器校准 | 仪器名称、校准日期、校准结果 |
| 实验结论 | `conclusion` | 实验结论 | 结论编号、关联方案、结论摘要 |
| 偏差记录 | `deviation` | 偏差记录 | 偏差描述、发现时间、影响评估 |
| 温控日志 | `temperature` | 温控日志 | 记录时间、设定温度、实际温度 |
| 耗材领用 | `consumable` | 耗材领用 | 耗材名称、领用数量、领用日期 |
| 标本制作 | `specimen` | 标本制作 | 标本编号、来源样本、制作方法 |
| 培养监测 | `culture` | 培养监测 | 培养基批号、接种日期、生长状态 |
| 灭菌记录 | `sterilization` | 灭菌记录 | 灭菌方法、灭菌温度、持续时间 |
| 溶液标定 | `solution` | 溶液标定 | 溶液名称、标定日期、标定浓度 |
| 检测方法 | `method` | 检测方法 | 方法编号、方法来源、适用范围 |
| 方法验证 | `validation` | 方法验证 | 验证方法、验证参数、回收率值 |
| 废液处理 | `waste` | 废液处理 | 废液类型、产生日期、处理方式 |
| 安全巡检 | `safety` | 安全巡检 | 巡检日期、巡检区域、隐患描述 |
| 标准物质 | `reference` | 标准物质 | 物质名称、证书编号、定值日期 |
| 同行评审 | `review` | 同行评审 | 评审编号、评审意见、评审日期 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 复审轮次（退回重提状态流转）

同行评审新增独立的复审轮次域（`app/services/review_flow.py` + `app/review_domain.py` +
`app/routers/review_flow.py`），追踪「退回 → 补件 → 新稿 → 轮次签署」，
并与实验结论模块联动。前端入口：左侧导航「复审轮次」(`/review-flow`)，
实验结论页 (`/conclusion`) 顶部内嵌「评审退回与补正入口」卡片。

### 领域规则

- **退回编号**：每次退回生成全局唯一编号（如 `RT-A7-001`），并生成唯一返工事项
  （如 `RW-A7-001`）。同一稿次的同一次退回重复提交，复用原退回单与同一条待处理返工记录。
- **稿次快照**：每次补正提交形成不可变快照（第一稿 `D-A7-1`、第二稿 `D-A7-2`…），
  保存结论摘要原文、附件清单与 SHA-256 片段指纹；新稿次开启新一轮复审，轮次号与稿次序号一致。
- **意见归属**：评审意见/签署必须绑定具体稿次快照（原签稿）。第一轮意见即使在第二稿提交后
  才迟到，也只记录为对第一稿原签稿的签署（`签署轮次=1`），不能计作第二轮签字；
  第二轮签署是独立动作，生成 `本轮复审签署` 记录。
- **片段核验**：复审核对按实际收到的材料判断摘要复核是否待办；原意见指纹与当前稿次摘要指纹
  一致才返回 `片段未变 / 可采用原意见`（无需重读原摘要）；指纹不一致则旧意见失效，
  必须重新复核新摘要。
- **结果同步**：第二轮签署（通过）后把实验结论置回 `待确认`（结论待审清单）并回填轮次结果，
  负责人可在结论页办理原有「结论审核」签收，也可通过「登记补件」再次登记材料。
- **回查**：`GET /api/review-flow/returns/{退回编号}/trace` 可凭首次退回编号查到缺件原因、
  来源稿次、各轮意见/签署归属、返工事项与时间线。

### 主要接口（前缀 `/api/review-flow`，别名 `/api/review-rounds`）

| 方法与路径 | 用途 |
| --- | --- |
| `GET /overview?结论编号=A7` | 汇总退回/稿次/轮次/意见/返工/材料与统计 |
| `POST /returns` | 退回稿件（中文/英文字段均可，自然键幂等） |
| `POST /returns/{退回编号}/supplement` | 补正入口：登记附件/摘要并提交下一稿（同内容重复提交回放） |
| `POST /opinions` | 登记评审意见/原稿签署（迟到意见自动判定归属） |
| `POST /rounds/assess` | 复审核对：材料核验 + 片段指纹比对 + 摘要复核待办 |
| `POST /rounds/{轮次id}/sign` | 办理本轮独立签署并同步结论待审清单 |
| `POST /supplements` | 负责人再次登记补件材料 |
| `POST /actions` | 中文动作分派（`退回稿件`/`补正提交`/`登记迟到意见`/`核对补件`/`第二轮签署`/`登记补件`/`回查退回`） |
| `GET /returns/{编号}/trace`、`GET /drafts/{id}` | 退回链路回查、原签稿回查 |

种子剧情：`A7` 第一稿因缺附件被首次退回（摘要未改、仅加附件分支）；
`A8` 第一稿已留有第一轮摘要签署，用于演示换摘要+换附件后旧意见失效。
验收测试见 `backend/tests/test_review_rounds.py`（领域规则）与
`backend/tests/test_review_flow_api.py`（HTTP 契约）。

```bash
cd backend && .venv/bin/python -m pytest tests/ -q
cd frontend && npm run build
```

