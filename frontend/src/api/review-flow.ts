/** 复审轮次（退回重提）专用接口封装：退回单、稿次快照、意见签署、核对与轮次签署。 */
import { request } from './client'

export type FlowRow = Record<string, any>

export interface FlowResult {
  ok: boolean
  message: string
  [key: string]: any
}

export interface FlowBundle {
  returns: FlowRow[]
  drafts: FlowRow[]
  rounds: FlowRow[]
  opinions: FlowRow[]
  rework: FlowRow[]
  materials: FlowRow[]
}

export interface FlowOverview extends FlowBundle {
  stats?: Record<string, number>
  cases?: FlowRow[]
  case?: FlowRow
  assessment?: FlowRow | null
}

export interface FlowTrace extends FlowResult {
  退回编号: string
  首次退回: FlowRow
  缺件原因: string
  原因代码: string
  来源稿次: FlowRow | null
  来源轮次: FlowRow | null
  补正稿次: FlowRow[]
  轮次链: FlowRow[]
  意见与签署: FlowRow[]
  返工事项: FlowRow[]
  补件登记: FlowRow[]
  timeline: { date: string; event: string }[]
  回查说明: string
}

function query(params: Record<string, string | undefined>): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== '') search.set(key, value)
  }
  const text = search.toString()
  return text ? `?${text}` : ''
}

async function getJson<T>(path: string): Promise<T> {
  const response = await request(path)
  if (!response.ok) throw new Error(`复审轮次接口读取失败（${response.status}）`)
  return (await response.json()) as T
}

async function postJson<T>(path: string, body: Record<string, unknown> = {}): Promise<T> {
  const response = await request(path, { method: 'POST', body: JSON.stringify(body) })
  if (!response.ok) throw new Error(`复审轮次接口请求失败（${response.status}）`)
  return (await response.json()) as T
}

export const reviewFlowApi = {
  overview(conclusionNo?: string): Promise<FlowOverview> {
    return getJson<FlowOverview>(`/api/review-flow/overview${query({ conclusion_no: conclusionNo })}`)
  },
  trace(returnNo: string): Promise<FlowTrace> {
    return getJson<FlowTrace>(`/api/review-flow/returns/${encodeURIComponent(returnNo)}/trace`)
  },
  draftDetail(draftId: number): Promise<{ draft: FlowRow; opinions: FlowRow[]; round: FlowRow | null; 原签稿: FlowRow }> {
    return getJson(`/api/review-flow/drafts/${draftId}`)
  },
  createReturn(payload: Record<string, unknown>): Promise<FlowResult> {
    return postJson('/api/review-flow/returns', payload)
  },
  supplement(returnNo: string, payload: Record<string, unknown>): Promise<FlowResult> {
    return postJson(`/api/review-flow/returns/${encodeURIComponent(returnNo)}/supplement`, payload)
  },
  recordOpinion(payload: Record<string, unknown>): Promise<FlowResult> {
    return postJson('/api/review-flow/opinions', payload)
  },
  assess(payload: Record<string, unknown>): Promise<FlowResult> {
    return postJson('/api/review-flow/rounds/assess', payload)
  },
  signRound(roundId: number, payload: Record<string, unknown>): Promise<FlowResult> {
    return postJson(`/api/review-flow/rounds/${roundId}/sign`, payload)
  },
  registerMaterial(payload: Record<string, unknown>): Promise<FlowResult> {
    return postJson('/api/review-flow/supplements', payload)
  },
  dispatch(payload: Record<string, unknown>): Promise<FlowResult> {
    return postJson('/api/review-flow/actions', payload)
  },
}
