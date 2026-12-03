<template>
  <section class="review-card-wrap" data-testid="conclusion-review-card">
    <div class="review-card-head">
      <div>
        <h3>评审退回与补正入口（复审轮次）</h3>
        <p class="review-card-desc">
          退回意见已回填到对应实验结论；负责人可在此直接补传附件并提交下一稿，
          第一轮意见只对原签稿负责，第二轮须由复审员另行签署。
        </p>
      </div>
      <RouterLink class="btn ghost" to="/review-flow" data-testid="open-review-flow-console">
        进入复审轮次台
      </RouterLink>
    </div>

    <p v-if="loading" class="review-hint" role="status">正在读取退回与返工记录…</p>
    <p v-else-if="error" class="error-text" role="alert">{{ error }}</p>
    <p v-else-if="!activeReturns.length" class="review-hint">当前没有待补正的评审退回。</p>

    <article
      v-for="ret in activeReturns"
      :key="String(ret.id)"
      class="return-card"
      :data-testid="`conclusion-return-${ret.退回编号}`"
      :data-status="ret.status"
    >
      <div class="return-card-main">
        <div class="return-card-title">
          <span class="badge badge-code">{{ ret.退回编号 }}</span>
          <strong>{{ ret.结论编号 }} · {{ ret.稿次 }}</strong>
          <span class="badge" :class="ret.原因代码 === '缺附件' ? 'badge-warn' : 'badge-info'">{{ ret.原因代码 }}</span>
          <span class="badge badge-state">{{ ret.status }}</span>
        </div>
        <p class="return-opinion" data-testid="conclusion-return-opinion">{{ ret.退回意见 }}</p>
        <p class="return-reason">缺件原因：{{ ret.缺件原因 }}</p>
        <p class="return-meta">
          负责人：{{ ret.负责人 }} ｜ 退回日期：{{ ret.退回日期 }} ｜ 返工事项：{{ ret.返工编号 }}
          <RouterLink :to="`/review-flow?return=${encodeURIComponent(ret.退回编号)}`" class="link">
            凭退回编号回查链路
          </RouterLink>
        </p>
      </div>
      <div class="return-card-actions">
        <button
          class="btn primary"
          type="button"
          :data-testid="`correction-entry-${ret.退回编号}`"
          @click="openCorrection(ret)"
        >
          补正入口：登记补件并提交下一稿
        </button>
      </div>
    </article>

    <div v-if="showCorrection" class="modal-backdrop" data-testid="correction-modal">
      <form class="modal correction-modal" @submit.prevent="submitCorrection">
        <h3>补正提交 — {{ current?.退回编号 }}（{{ current?.结论编号 }} {{ current?.稿次 }} → 下一稿）</h3>
        <p class="modal-hint">
          摘要未修改时保持原文本即可，系统会用片段指纹核实「对应片段本次没有变过」；
          若重写摘要，请直接填写新摘要，旧意见将不能作为新摘要的审核依据。
        </p>
        <label class="create-field">
          <span>结论摘要（保持原文则不触发摘要复核）</span>
          <textarea
            v-model="form.abstract"
            rows="5"
            data-testid="correction-abstract"
            placeholder="填写本稿结论摘要；仅加附件时请保留原摘要文本"
          ></textarea>
        </label>
        <label class="create-field">
          <span>数据附件（每行一个文件名，至少一项）</span>
          <textarea
            v-model="form.attachmentsText"
            rows="4"
            data-testid="correction-attachments"
            placeholder="例如：&#10;A7-原始观测表.csv&#10;A7-数据说明.pdf"
          ></textarea>
        </label>
        <label class="create-field">
          <span>负责人 / 提交人</span>
          <input v-model="form.owner" data-testid="correction-owner" />
        </label>
        <label class="create-field">
          <span>稿次说明（可选）</span>
          <input v-model="form.note" data-testid="correction-note" placeholder="如：仅补传附件，摘要未改动" />
        </label>
        <p v-if="message" class="error-text" :class="{ 'success-text': messageOk }" role="status" data-testid="correction-message">
          {{ message }}
        </p>
        <div class="page-actions">
          <button class="btn" type="button" @click="closeCorrection">取消</button>
          <button class="btn primary" type="submit" data-testid="correction-submit" :disabled="submitting">
            {{ submitting ? '提交中…' : '确认补正并提交下一稿' }}
          </button>
        </div>
      </form>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { reviewFlowApi, type FlowRow } from '@/api/review-flow'

const emit = defineEmits<{ updated: [] }>()

const loading = ref(true)
const error = ref('')
const returns = ref<FlowRow[]>([])
const drafts = ref<FlowRow[]>([])

const showCorrection = ref(false)
const submitting = ref(false)
const current = ref<FlowRow | null>(null)
const message = ref('')
const messageOk = ref(false)
const form = ref({ abstract: '', attachmentsText: '', owner: '', note: '' })

const activeReturns = computed(() =>
  returns.value.filter((item) => item.status !== '已关闭')
    .sort((a, b) => String(b.退回编号).localeCompare(String(a.退回编号))),
)

async function reload() {
  loading.value = true
  error.value = ''
  try {
    const overview = await reviewFlowApi.overview()
    returns.value = overview.returns ?? []
    drafts.value = overview.drafts ?? []
  } catch (err) {
    error.value = err instanceof Error ? err.message : '退回记录读取失败'
  } finally {
    loading.value = false
  }
}

function openCorrection(ret: FlowRow) {
  current.value = ret
  message.value = ''
  messageOk.value = false
  const sourceDraft = drafts.value.find((d) => d.id === ret.稿次id)
  form.value = {
    abstract: String(sourceDraft?.结论摘要 ?? ''),
    attachmentsText: (sourceDraft?.附件清单 ?? []).join('\n'),
    owner: String(ret.负责人 ?? ''),
    note: '',
  }
  showCorrection.value = true
}

function closeCorrection() {
  showCorrection.value = false
  current.value = null
}

async function submitCorrection() {
  if (!current.value) return
  submitting.value = true
  message.value = ''
  try {
    const attachments = form.value.attachmentsText
      .split(/[\n;；,，、|]+/)
      .map((name) => name.trim())
      .filter(Boolean)
    const result = await reviewFlowApi.supplement(String(current.value.退回编号), {
      结论摘要: form.value.abstract,
      数据附件: attachments,
      负责人: form.value.owner,
      稿次说明: form.value.note,
    })
    message.value = result.message
    messageOk.value = result.ok
    if (!result.ok) return
    showCorrection.value = false
    await reload()
    emit('updated')
  } catch (err) {
    message.value = err instanceof Error ? err.message : '补正提交失败'
    messageOk.value = false
  } finally {
    submitting.value = false
  }
}

onMounted(reload)
</script>

<style scoped>
.review-card-wrap {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 16px 18px;
  margin: 14px 0 18px;
}
.review-card-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
  flex-wrap: wrap;
}
.review-card-head h3 {
  margin: 0 0 4px;
  font-size: 17px;
}
.review-card-desc {
  margin: 0;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.6;
  max-width: 760px;
}
.review-hint {
  color: var(--muted);
  font-size: 13px;
}
.return-card {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  border: 1px solid var(--border);
  border-left: 4px solid #b42318;
  border-radius: 8px;
  padding: 12px 14px;
  margin-top: 12px;
  background: #fcfdfc;
  flex-wrap: wrap;
}
.return-card[data-status='已补正'] {
  border-left-color: #ab6e29;
}
.return-card[data-status='已关闭'] {
  border-left-color: #22c55e;
  opacity: 0.85;
}
.return-card-main {
  min-width: 0;
  flex: 1 1 420px;
}
.return-card-title {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  font-size: 14px;
}
.return-opinion {
  margin: 8px 0 4px;
  font-size: 13px;
  line-height: 1.7;
}
.return-reason {
  margin: 0 0 6px;
  font-size: 12.5px;
  color: #7a4a12;
}
.return-meta {
  margin: 0;
  font-size: 12px;
  color: var(--muted);
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
  align-items: center;
}
.return-card-actions {
  display: flex;
  align-items: center;
  flex: 0 0 auto;
}
.badge {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 12px;
  border: 1px solid var(--border);
  background: #f1f5f9;
  color: #334155;
  white-space: nowrap;
}
.badge-code {
  font-family: 'IBM Plex Mono', monospace;
  background: #173c32;
  color: #eaf5ee;
  border-color: #173c32;
}
.badge-warn {
  background: #fef3c7;
  border-color: #f0d48a;
  color: #8a5a00;
}
.badge-info {
  background: #e0edff;
  border-color: #b9d4fb;
  color: #1d4ed8;
}
.badge-state {
  background: #e6ede7;
  color: #344e40;
}
.correction-modal {
  width: min(680px, 100%);
}
.modal-hint {
  font-size: 12.5px;
  color: var(--muted);
  line-height: 1.6;
  margin: 0 0 12px;
}
.create-field textarea {
  width: 100%;
  box-sizing: border-box;
  border: 1px solid #9eafa4;
  border-radius: 6px;
  padding: 8px;
  font: inherit;
  resize: vertical;
}
.success-text {
  color: #15803d;
}
</style>
