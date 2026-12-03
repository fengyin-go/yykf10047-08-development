<template>
  <section class="page rf-page" data-module="review-flow" data-testid="review-flow-page">
    <header class="page-head">
      <div>
        <h2>复审轮次 · 退回重提状态流转</h2>
        <p class="page-desc">
          追踪「退回 → 补件 → 新稿 → 轮次签署」全过程：退回编号可回查缺件原因，
          第一轮意见只签署原签稿，片段指纹核实摘要是否变更，每一轮签署独立留痕。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn primary" type="button" data-testid="rf-open-return" @click="openReturnModal">
          退回稿件
        </button>
        <button class="btn" type="button" data-testid="rf-open-opinion" @click="openOpinionModal(null)">
          登记评审意见
        </button>
        <button class="btn" type="button" data-testid="rf-refresh" @click="reload()">刷新</button>
      </div>
    </header>

    <div v-if="banner" class="rf-banner" :class="banner.ok ? 'rf-ok' : 'rf-bad'" role="status" data-testid="rf-banner">
      {{ banner.message }}
    </div>
    <p v-if="loadError" class="error-text" role="alert">{{ loadError }}</p>

    <div class="stat-row">
      <article class="stat-card"><span class="stat-label">退回单</span><strong class="stat-value">{{ stats.returns }}</strong></article>
      <article class="stat-card"><span class="stat-label">未关闭退回</span><strong class="stat-value">{{ stats.openReturns }}</strong></article>
      <article class="stat-card"><span class="stat-label">待处理返工</span><strong class="stat-value">{{ stats.pendingRework }}</strong></article>
      <article class="stat-card"><span class="stat-label">待签署轮次</span><strong class="stat-value">{{ stats.pendingRounds }}</strong></article>
      <article class="stat-card"><span class="stat-label">已签署轮次</span><strong class="stat-value">{{ stats.signedRounds }}</strong></article>
      <article class="stat-card"><span class="stat-label">意见/签署记录</span><strong class="stat-value">{{ stats.opinions }}</strong></article>
    </div>

    <div class="rf-tabs" role="tablist" aria-label="按结论案例筛选">
      <button
        type="button"
        class="rf-tab"
        :class="{ active: selectedCase === '__all__' }"
        @click="selectedCase = '__all__'"
      >
        全部案例
      </button>
      <button
        v-for="no in caseOptions"
        :key="no"
        type="button"
        class="rf-tab"
        :class="{ active: selectedCase === no }"
        :data-testid="`rf-tab-${no}`"
        @click="selectedCase = no"
      >
        {{ no }}
      </button>
    </div>

    <!-- 退回记录 -->
    <section class="rf-section">
      <h3>① 退回记录与补正入口</h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr><th>退回编号（首次退回可回查）</th><th>结论 / 稿次</th><th>原因代码</th><th>回填的退回意见</th><th>状态</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="ret in filtered.returns" :key="`r-${ret.id}`" :data-testid="`rf-return-row-${ret.id}`" :data-status="ret.status">
              <td><span class="mono">{{ ret.退回编号 }}</span></td>
              <td>{{ ret.结论编号 }} ／ {{ ret.稿次 }}（第{{ cn(ret.稿次序号) }}轮）</td>
              <td><span class="badge" :class="ret.原因代码 === '缺附件' ? 'badge-warn' : 'badge-info'">{{ ret.原因代码 }}</span></td>
              <td class="cell-long">{{ ret.退回意见 }}</td>
              <td><span class="badge badge-state">{{ ret.status }}</span></td>
              <td class="row-actions">
                <button class="link" type="button" :data-testid="`correction-entry-${ret.退回编号}`" @click="openSupplement(ret)">补正入口</button>
                <button class="link" type="button" :data-testid="`rf-trace-${ret.退回编号}`" @click="openTrace(ret.退回编号)">回查链路</button>
                <button class="link" type="button" :data-testid="`rf-material-${ret.退回编号}`" @click="openMaterial(ret)">登记补件</button>
              </td>
            </tr>
            <tr v-if="!filtered.returns.length"><td colspan="6" class="empty-state">暂无退回记录</td></tr>
          </tbody>
        </table>
      </div>
    </section>

    <!-- 稿次快照 -->
    <section class="rf-section">
      <h3>② 稿次快照（被评原稿 / 原签稿，含片段指纹）</h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr><th>稿次编号</th><th>结论</th><th>稿次</th><th>摘要指纹</th><th>附件</th><th>来源/补正自</th><th>状态</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="draft in filtered.drafts" :key="`d-${draft.id}`" :data-testid="`rf-draft-row-${draft.id}`">
              <td><span class="mono">{{ draft.稿次编号 }}</span></td>
              <td>{{ draft.结论编号 }}</td>
              <td>{{ draft.稿次 }}</td>
              <td><span class="mono fp" :title="draft.摘要指纹">{{ draft.摘要指纹短 }}</span></td>
              <td>{{ (draft.附件清单 ?? []).length }} 项</td>
              <td class="cell-long">{{ draft.补正自退回编号 || draft.触发退回编号 || '初始提交' }}</td>
              <td>{{ draft.status }}</td>
              <td class="row-actions">
                <button class="link" type="button" :data-testid="`draft-detail-${draft.id}`" @click="openDraft(draft.id)">回查原签稿</button>
                <button class="link" type="button" :data-testid="`opinion-draft-${draft.id}`" @click="openOpinionModal(draft)">登记意见/签署</button>
              </td>
            </tr>
            <tr v-if="!filtered.drafts.length"><td colspan="8" class="empty-state">暂无稿次快照</td></tr>
          </tbody>
        </table>
      </div>
    </section>

    <!-- 复审轮次 -->
    <section class="rf-section">
      <h3>③ 复审轮次：核对补件 → 摘要复核判断 → 本轮签署</h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr><th>轮次</th><th>结论</th><th>受审稿次</th><th>评审/复审员</th><th>签署状态</th><th>复审结论</th><th>同步清单</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="round in filtered.rounds" :key="`ro-${round.id}`" :data-testid="`rf-round-row-${round.id}`">
              <td>第{{ cn(round.轮次) }}轮</td>
              <td>{{ round.结论编号 }}</td>
              <td><span class="mono">{{ round.稿次编号 }}</span></td>
              <td>{{ round.评审员 }} / {{ round.复审员 }}</td>
              <td>
                <span class="badge" :class="round.签署状态 === '已签署' ? 'badge-ok' : 'badge-warn'">{{ round.签署状态 }}</span>
              </td>
              <td>{{ round.复审结论 ?? '—' }}</td>
              <td>{{ round.同步结论清单 ? '已同步结论待审清单' : '未同步' }}</td>
              <td class="row-actions">
                <button class="link" type="button" :data-testid="`assess-round-${round.id}`" @click="runAssess(round)">核对补件</button>
                <button
                  v-if="round.签署状态 !== '已签署'"
                  class="link rf-sign-link"
                  type="button"
                  :data-testid="`sign-round-${round.id}`"
                  @click="openSign(round)"
                >
                  办理第{{ cn(round.轮次) }}轮签署
                </button>
                <span v-else class="rf-signed-note">签署记录 #{{ round.签署意见id }}</span>
              </td>
            </tr>
            <tr v-if="!filtered.rounds.length"><td colspan="8" class="empty-state">暂无复审轮次</td></tr>
          </tbody>
        </table>
      </div>

      <div v-if="assessment" class="assessment-panel" data-testid="rf-assessment-panel">
        <h4>复审核对结论（{{ assessment.结论编号 }} · 第{{ cn(assessment.目标轮次) }}轮）</h4>
        <p class="assessment-verdict" data-testid="rf-assessment-verdict">{{ assessment.结论 }}</p>
        <div class="assessment-grid">
          <div>
            <h5>实际收到的材料</h5>
            <ul>
              <li v-for="name in assessment.附件核对?.实际收到材料 ?? []" :key="name">{{ name }}</li>
              <li v-if="!(assessment.附件核对?.实际收到材料 ?? []).length" class="muted">尚未收到任何附件</li>
            </ul>
            <p :class="assessment.附件核对?.缺件 ? 'rf-bad-text' : 'rf-ok-text'">
              附件核对：{{ assessment.附件核对?.结论 }}
            </p>
          </div>
          <div>
            <h5>摘要复核待办</h5>
            <p :class="assessment.摘要复核?.待办 ? 'rf-bad-text' : 'rf-ok-text'" data-testid="rf-abstract-todo">
              {{ assessment.摘要复核?.待办 ? '仍需重新复核摘要' : '无需重新读原摘要（原片段指纹一致）' }}
            </p>
            <p class="muted">{{ assessment.摘要复核?.原因 }}</p>
            <ul class="todo-list">
              <li v-for="todo in assessment.待办事项 ?? []" :key="todo">待办：{{ todo }}</li>
            </ul>
          </div>
        </div>
        <table v-if="(assessment.摘要复核?.片段比对 ?? []).length" class="data-table compare-table" data-testid="rf-fragment-compare">
          <thead>
            <tr><th>原意见</th><th>原签署轮次/原签稿</th><th>原指纹</th><th>本次指纹</th><th>片段是否变过</th><th>能否采用原意见</th></tr>
          </thead>
          <tbody>
            <tr v-for="cmp in assessment.摘要复核.片段比对" :key="cmp.意见编号" :data-testid="`rf-compare-${cmp.意见编号}`">
              <td><span class="mono">{{ cmp.意见编号 }}</span></td>
              <td>第{{ cn(cmp.原签署轮次) }}轮 ／ <span class="mono">{{ cmp.原签稿 }}</span></td>
              <td><span class="mono">{{ short(cmp.原签稿指纹) }}</span></td>
              <td><span class="mono">{{ short(cmp.本次指纹) }}</span></td>
              <td>
                <span class="badge" :class="cmp.片段未变 ? 'badge-ok' : 'badge-bad'">
                  {{ cmp.片段未变 ? '未变（一致）' : '已变更' }}
                </span>
              </td>
              <td>
                <span class="badge" :class="cmp.可采用原意见 ? 'badge-ok' : 'badge-bad'">
                  {{ cmp.可采用原意见 ? '可核实沿用' : '不得作为新摘要依据' }}
                </span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <!-- 意见与签署 -->
    <section class="rf-section">
      <h3>④ 评审意见 / 签署记录（第一轮意见不得计作第二轮签字）</h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr><th>记录编号</th><th>结论</th><th>归属轮次</th><th>绑定原签稿</th><th>签署类型</th><th>到达</th><th>签署人</th><th>意见内容</th></tr>
          </thead>
          <tbody>
            <tr v-for="op in filtered.opinions" :key="`o-${op.id}`" :data-testid="`rf-opinion-row-${op.id}`">
              <td><span class="mono">{{ op.意见编号 }}</span></td>
              <td>{{ op.结论编号 }}</td>
              <td>第{{ cn(op.签署轮次) }}轮</td>
              <td><span class="mono">{{ op.稿次编号 }}</span></td>
              <td><span class="badge" :class="op.签署类型 === '本轮复审签署' ? 'badge-info' : 'badge-state'">{{ op.签署类型 }}</span></td>
              <td>
                <span v-if="op.迟到" class="badge badge-warn" data-testid="rf-late-flag">迟到补录</span>
                <span v-else class="badge badge-ok">按时</span>
              </td>
              <td>{{ op.签署人 }}</td>
              <td class="cell-long">{{ op.意见内容 }}</td>
            </tr>
            <tr v-if="!filtered.opinions.length"><td colspan="8" class="empty-state">暂无意见或签署记录</td></tr>
          </tbody>
        </table>
      </div>
    </section>

    <!-- 返工事项 -->
    <section class="rf-section">
      <h3>⑤ 返工事项（同一稿次的同一次退回重复提交只保留一条）</h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr><th>返工编号</th><th>结论</th><th>对应退回编号</th><th>稿次</th><th>事项</th><th>状态</th><th>补正稿次</th><th>提交次数</th></tr>
          </thead>
          <tbody>
            <tr v-for="task in filtered.rework" :key="`w-${task.id}`" :data-testid="`rf-rework-row-${task.id}`">
              <td><span class="mono">{{ task.返工编号 }}</span></td>
              <td>{{ task.结论编号 }}</td>
              <td><span class="mono">{{ task.退回编号 }}</span></td>
              <td>{{ task.稿次 }}</td>
              <td class="cell-long">{{ task.事项 }}</td>
              <td><span class="badge" :class="task.status === '待处理' ? 'badge-bad' : 'badge-ok'">{{ task.status }}</span></td>
              <td><span class="mono">{{ task.补正稿次编号 ?? '—' }}</span></td>
              <td>{{ task.提交次数 ?? 0 }}</td>
            </tr>
            <tr v-if="!filtered.rework.length"><td colspan="8" class="empty-state">暂无返工事项</td></tr>
          </tbody>
        </table>
      </div>
    </section>

    <!-- 退回稿件弹窗 -->
    <div v-if="modal === 'return'" class="modal-backdrop" data-testid="rf-return-modal">
      <form class="modal" @submit.prevent="submitReturn">
        <h3>退回稿件（生成退回编号与返工事项）</h3>
        <label class="create-field"><span>结论编号 *</span><input v-model="returnForm.结论编号" data-testid="rf-return-conclusion" placeholder="如 A7" /></label>
        <div class="rf-form-row">
          <label class="create-field"><span>稿次序号</span><input v-model="returnForm.稿次序号" data-testid="rf-return-seq" /></label>
          <label class="create-field"><span>稿次名称</span><input v-model="returnForm.稿次" data-testid="rf-return-label" placeholder="第一稿" /></label>
        </div>
        <label class="create-field"><span>原因代码</span>
          <select v-model="returnForm.原因代码" data-testid="rf-return-reason">
            <option>缺附件</option><option>摘要依据不足</option><option>摘要问题</option><option>依据不足</option><option>复审退回</option>
          </select>
        </label>
        <label class="create-field"><span>缺件原因 / 退回详情</span><textarea v-model="returnForm.缺件原因" rows="3" data-testid="rf-return-detail"></textarea></label>
        <label class="create-field"><span>回填到结论页的退回意见</span><textarea v-model="returnForm.退回意见" rows="3" data-testid="rf-return-opinion"></textarea></label>
        <div class="rf-form-row">
          <label class="create-field"><span>负责人</span><input v-model="returnForm.负责人" data-testid="rf-return-owner" /></label>
          <label class="create-field"><span>评审员</span><input v-model="returnForm.评审员" data-testid="rf-return-reviewer" /></label>
        </div>
        <p v-if="formMessage" class="error-text" :class="{ 'success-text': formOk }" role="status">{{ formMessage }}</p>
        <div class="page-actions">
          <button class="btn" type="button" @click="modal = 'none'">取消</button>
          <button class="btn primary" type="submit" data-testid="rf-submit-return">确认退回</button>
        </div>
      </form>
    </div>

    <!-- 补正弹窗 -->
    <div v-if="modal === 'supplement'" class="modal-backdrop" data-testid="rf-supplement-modal">
      <form class="modal" @submit.prevent="submitSupplement">
        <h3>补正入口 — {{ activeReturn?.退回编号 }}（{{ activeReturn?.结论编号 }} {{ activeReturn?.稿次 }} → 下一稿）</h3>
        <p class="modal-hint">摘要保持原文即不触发摘要复核；修改摘要后，原意见因指纹不一致将不能作为新摘要依据。</p>
        <label class="create-field"><span>结论摘要（片段原文）</span><textarea v-model="supplementForm.结论摘要" rows="5" data-testid="rf-supplement-abstract"></textarea></label>
        <label class="create-field"><span>数据附件（每行一个文件名）</span><textarea v-model="supplementForm.附件文本" rows="4" data-testid="rf-supplement-attachments"></textarea></label>
        <div class="rf-form-row">
          <label class="create-field"><span>负责人</span><input v-model="supplementForm.负责人" data-testid="rf-supplement-owner" /></label>
          <label class="create-field"><span>稿次说明</span><input v-model="supplementForm.稿次说明" data-testid="rf-supplement-note" /></label>
        </div>
        <p v-if="formMessage" class="error-text" :class="{ 'success-text': formOk }" role="status" data-testid="rf-form-message">{{ formMessage }}</p>
        <div class="page-actions">
          <button class="btn" type="button" @click="modal = 'none'">取消</button>
          <button class="btn primary" type="submit" data-testid="rf-submit-supplement">提交补正与下一稿</button>
        </div>
      </form>
    </div>

    <!-- 意见弹窗 -->
    <div v-if="modal === 'opinion'" class="modal-backdrop" data-testid="rf-opinion-modal">
      <form class="modal" @submit.prevent="submitOpinion">
        <h3>登记评审意见（签署到被评原稿）</h3>
        <label class="create-field"><span>结论编号 *</span><input v-model="opinionForm.结论编号" data-testid="rf-opinion-conclusion" /></label>
        <label class="create-field"><span>被评稿次编号 *</span><input v-model="opinionForm.稿次编号" data-testid="rf-opinion-draft-code" placeholder="如 D-A7-1（第一稿原签稿）" /></label>
        <div class="rf-form-row">
          <label class="create-field"><span>签署人</span><input v-model="opinionForm.签署人" data-testid="rf-opinion-signer" /></label>
          <label class="create-field rf-check-field"><span>到达时机</span>
            <label><input type="checkbox" v-model="opinionLate" data-testid="rf-opinion-late" /> 标记为迟到（针对更早稿次）</label>
          </label>
        </div>
        <label class="create-field"><span>评审意见内容 *</span><textarea v-model="opinionForm.评审意见" rows="4" data-testid="rf-opinion-content"></textarea></label>
        <p class="modal-hint">提交后该意见只计入所绑稿次的轮次；若该稿是第一稿而第二稿已存在，系统自动判定迟到并提示不能算作第二轮签字。</p>
        <p v-if="formMessage" class="error-text" :class="{ 'success-text': formOk }" role="status">{{ formMessage }}</p>
        <div class="page-actions">
          <button class="btn" type="button" @click="modal = 'none'">取消</button>
          <button class="btn primary" type="submit" data-testid="rf-submit-opinion">记录为原稿签署</button>
        </div>
      </form>
    </div>

    <!-- 签署弹窗 -->
    <div v-if="modal === 'sign'" class="modal-backdrop" data-testid="rf-sign-modal">
      <form class="modal" @submit.prevent="submitSign">
        <h3>办理第{{ cn(activeRound?.轮次 ?? 1) }}轮签署 — {{ activeRound?.结论编号 }}（{{ activeRound?.稿次编号 }}）</h3>
        <label class="create-field"><span>签署人（复审员）</span><input v-model="signForm.签署人" data-testid="rf-sign-signer" /></label>
        <label class="create-field"><span>复审结论</span>
          <select v-model="signForm.复审结论" data-testid="rf-sign-decision">
            <option>通过</option><option>有条件通过</option><option>退回</option>
          </select>
        </label>
        <label class="create-field"><span>签署意见</span><textarea v-model="signForm.评审意见" rows="4" data-testid="rf-sign-opinion"></textarea></label>
        <p class="modal-hint">本轮签署独立生成签署记录并绑定当前稿次快照；签署后复审结果同步到实验结论待审清单。</p>
        <p v-if="formMessage" class="error-text" :class="{ 'success-text': formOk }" role="status">{{ formMessage }}</p>
        <div class="page-actions">
          <button class="btn" type="button" @click="modal = 'none'">取消</button>
          <button class="btn primary" type="submit" data-testid="rf-submit-sign">确认第{{ cn(activeRound?.轮次 ?? 1) }}轮签署</button>
        </div>
      </form>
    </div>

    <!-- 登记补件弹窗 -->
    <div v-if="modal === 'material'" class="modal-backdrop" data-testid="rf-material-modal">
      <form class="modal" @submit.prevent="submitMaterial">
        <h3>负责人再次登记补件材料</h3>
        <label class="create-field"><span>结论编号 *</span><input v-model="materialForm.结论编号" data-testid="rf-material-conclusion" /></label>
        <label class="create-field"><span>材料名称 *</span><input v-model="materialForm.材料名称" data-testid="rf-material-name" placeholder="如 A7-复核说明页.pdf" /></label>
        <label class="create-field"><span>材料类型</span><input v-model="materialForm.材料类型" data-testid="rf-material-type" placeholder="补件材料" /></label>
        <label class="create-field"><span>说明</span><textarea v-model="materialForm.说明" rows="3" data-testid="rf-material-note"></textarea></label>
        <label class="create-field"><span>登记人</span><input v-model="materialForm.登记人" data-testid="rf-material-owner" /></label>
        <p v-if="formMessage" class="error-text" :class="{ 'success-text': formOk }" role="status">{{ formMessage }}</p>
        <div class="page-actions">
          <button class="btn" type="button" @click="modal = 'none'">取消</button>
          <button class="btn primary" type="submit" data-testid="rf-submit-material">登记材料并刷新核对</button>
        </div>
      </form>
    </div>

    <!-- 原签稿详情弹窗 -->
    <div v-if="modal === 'draft' && draftDetail" class="modal-backdrop" data-testid="rf-draft-modal">
      <div class="modal rf-detail-modal">
        <h3>原签稿回查 — {{ draftDetail.draft.稿次编号 }}（{{ draftDetail.draft.稿次 }}）</h3>
        <dl class="rf-dl">
          <dt>结论编号</dt><dd>{{ draftDetail.draft.结论编号 }}</dd>
          <dt>提交人 / 日期</dt><dd>{{ draftDetail.draft.提交人 }} ／ {{ draftDetail.draft.提交日期 }}</dd>
          <dt>摘要指纹</dt><dd class="mono">{{ draftDetail.draft.摘要指纹 }}</dd>
          <dt>附件清单</dt><dd>{{ (draftDetail.draft.附件清单 ?? []).join('、') || '（无附件）' }}</dd>
          <dt>结论摘要（被评片段原文）</dt><dd class="rf-fragment">{{ draftDetail.draft.结论摘要 }}</dd>
        </dl>
        <h4>绑定到本快照的意见 / 签署</h4>
        <ul class="rf-opinion-list">
          <li v-for="op in draftDetail.opinions" :key="op.id">
            <span class="mono">{{ op.意见编号 }}</span> · 第{{ cn(op.签署轮次) }}轮 · {{ op.签署类型 }} · {{ op.签署人 }}：{{ op.意见内容 }}
          </li>
          <li v-if="!draftDetail.opinions.length" class="muted">本稿次尚无意见/签署记录</li>
        </ul>
        <div class="page-actions">
          <button class="btn primary" type="button" @click="modal = 'none'">关闭</button>
        </div>
      </div>
    </div>

    <!-- 链路回查弹窗 -->
    <div v-if="modal === 'trace' && trace" class="modal-backdrop" data-testid="rf-trace-modal">
      <div class="modal rf-trace-modal">
        <h3>退回链路回查 — {{ trace.退回编号 }}</h3>
        <p class="trace-reason" data-testid="rf-trace-reason">
          缺件原因（{{ trace.原因代码 }}）：{{ trace.缺件原因 }}
        </p>
        <p class="modal-hint">{{ trace.回查说明 }}</p>
        <h4>状态流转时间线</h4>
        <ol class="rf-timeline" data-testid="rf-trace-timeline">
          <li v-for="(event, idx) in trace.timeline" :key="idx">
            <span class="rf-timeline-date">{{ event.date }}</span>
            <span class="rf-timeline-event">{{ event.event }}</span>
          </li>
        </ol>
        <h4>各轮签署分别归属</h4>
        <table class="data-table">
          <thead><tr><th>记录</th><th>轮次</th><th>类型</th><th>绑定稿次</th><th>签署人</th></tr></thead>
          <tbody>
            <tr v-for="op in trace.意见与签署" :key="op.id">
              <td><span class="mono">{{ op.意见编号 }}</span></td>
              <td>第{{ cn(op.签署轮次) }}轮</td>
              <td>{{ op.签署类型 }}</td>
              <td><span class="mono">{{ op.稿次编号 }}</span></td>
              <td>{{ op.签署人 }}</td>
            </tr>
          </tbody>
        </table>
        <div class="page-actions">
          <RouterLink class="btn" :to="`/conclusion`">前往实验结论页</RouterLink>
          <button class="btn primary" type="button" @click="modal = 'none'">关闭</button>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'

import { reviewFlowApi, type FlowBundle, type FlowOverview, type FlowRow } from '@/api/review-flow'

const CN = ['一', '二', '三', '四', '五', '六']
function cn(value: unknown): string {
  const n = Number(value ?? 0)
  return CN[n - 1] ?? String(value ?? '')
}
function short(hash: unknown): string {
  return String(hash ?? '').slice(0, 12)
}

const route = useRoute()
const loading = ref(false)
const loadError = ref('')
const overview = ref<FlowOverview | null>(null)
const selectedCase = ref('__all__')
const banner = ref<{ ok: boolean; message: string } | null>(null)
const assessment = ref<FlowRow | null>(null)

const EMPTY_BUNDLE: FlowBundle = { returns: [], drafts: [], rounds: [], opinions: [], rework: [], materials: [] }

const modal = ref<'none' | 'return' | 'supplement' | 'opinion' | 'sign' | 'material' | 'draft' | 'trace'>('none')
const formMessage = ref('')
const formOk = ref(false)
const activeReturn = ref<FlowRow | null>(null)
const activeRound = ref<FlowRow | null>(null)
const trace = ref<FlowRow | null>(null)
const draftDetail = ref<FlowRow | null>(null)
const opinionLate = ref(false)

const returnForm = ref<Record<string, string>>({
  结论编号: 'A7', 稿次序号: '1', 稿次: '第一稿', 原因代码: '缺附件',
  缺件原因: '', 退回意见: '', 负责人: '', 评审员: '',
})
const supplementForm = ref<Record<string, string>>({
  结论摘要: '', 附件文本: '', 负责人: '', 稿次说明: '',
})
const opinionForm = ref<Record<string, string>>({
  结论编号: '', 稿次编号: '', 签署人: '', 评审意见: '',
})
const signForm = ref<Record<string, string>>({ 签署人: '', 复审结论: '通过', 评审意见: '' })
const materialForm = ref<Record<string, string>>({
  结论编号: '', 材料名称: '', 材料类型: '补件材料', 说明: '', 登记人: '',
})

const stats = computed(() => {
  const s = overview.value?.stats
  return {
    returns: s?.returns ?? overview.value?.returns?.length ?? 0,
    openReturns: s?.open_returns ?? 0,
    pendingRework: s?.pending_rework ?? 0,
    pendingRounds: s?.pending_rounds ?? 0,
    signedRounds: s?.signed_rounds ?? 0,
    opinions: s?.opinions ?? overview.value?.opinions?.length ?? 0,
  }
})

const caseOptions = computed(() => {
  const numbers = new Set<string>()
  for (const ret of overview.value?.returns ?? []) numbers.add(String(ret.结论编号))
  return [...numbers].sort()
})

const filtered = computed<FlowBundle>(() => {
  const data: FlowBundle = overview.value ?? EMPTY_BUNDLE
  if (selectedCase.value === '__all__') return data
  const no = selectedCase.value
  return {
    returns: data.returns.filter((r) => String(r.结论编号) === no),
    drafts: data.drafts.filter((d) => String(d.结论编号) === no),
    rounds: data.rounds.filter((r) => String(r.结论编号) === no),
    opinions: data.opinions.filter((o) => String(o.结论编号) === no),
    rework: data.rework.filter((t) => String(t.结论编号) === no),
    materials: data.materials.filter((m) => String(m.结论编号) === no),
  }
})

function notify(result: FlowRow): boolean {
  formMessage.value = result.message ?? ''
  formOk.value = Boolean(result.ok)
  banner.value = { ok: Boolean(result.ok), message: result.message ?? '' }
  return Boolean(result.ok)
}

async function reload(initialReturn?: string) {
  loading.value = true
  loadError.value = ''
  try {
    overview.value = await reviewFlowApi.overview()
    if (initialReturn) await openTrace(initialReturn)
  } catch (err) {
    loadError.value = err instanceof Error ? err.message : '复审轮次数据读取失败'
  } finally {
    loading.value = false
  }
}

function openReturnModal() {
  formMessage.value = ''
  formOk.value = false
  returnForm.value = {
    结论编号: selectedCase.value !== '__all__' ? selectedCase.value : 'A7',
    稿次序号: '1', 稿次: '第一稿', 原因代码: '缺附件',
    缺件原因: '', 退回意见: '', 负责人: '', 评审员: '',
  }
  modal.value = 'return'
}

async function submitReturn() {
  const result = await reviewFlowApi.createReturn({ ...returnForm.value })
  if (notify(result)) {
    modal.value = 'none'
    await reload()
  }
}

function openSupplement(ret: FlowRow) {
  activeReturn.value = ret
  formMessage.value = ''
  formOk.value = false
  const sourceDraft = overview.value?.drafts?.find((d) => d.id === ret.稿次id)
  supplementForm.value = {
    结论摘要: String(sourceDraft?.结论摘要 ?? ''),
    附件文本: (sourceDraft?.附件清单 ?? []).join('\n'),
    负责人: String(ret.负责人 ?? ''),
    稿次说明: '',
  }
  modal.value = 'supplement'
}

async function submitSupplement() {
  if (!activeReturn.value) return
  const attachments = supplementForm.value.附件文本
    .split(/[\n;；,，、|]+/)
    .map((name) => name.trim())
    .filter(Boolean)
  const result = await reviewFlowApi.supplement(String(activeReturn.value.退回编号), {
    结论摘要: supplementForm.value.结论摘要,
    数据附件: attachments,
    负责人: supplementForm.value.负责人,
    稿次说明: supplementForm.value.稿次说明,
  })
  if (notify(result)) {
    modal.value = 'none'
    assessment.value = null
    await reload()
  }
}

function openOpinionModal(draft: FlowRow | null) {
  formMessage.value = ''
  formOk.value = false
  opinionLate.value = false
  opinionForm.value = draft
    ? { 结论编号: String(draft.结论编号), 稿次编号: String(draft.稿次编号), 签署人: '', 评审意见: '' }
    : { 结论编号: selectedCase.value !== '__all__' ? selectedCase.value : '', 稿次编号: '', 签署人: '', 评审意见: '' }
  modal.value = 'opinion'
}

async function submitOpinion() {
  const result = await reviewFlowApi.recordOpinion({ ...opinionForm.value, 迟到: opinionLate.value })
  if (notify(result)) {
    modal.value = 'none'
    await reload()
  }
}

async function runAssess(round: FlowRow) {
  try {
    assessment.value = await reviewFlowApi.assess({ 结论编号: round.结论编号, 轮次: round.轮次 })
    banner.value = { ok: true, message: assessment.value.结论 ?? '核对完成' }
  } catch (err) {
    banner.value = { ok: false, message: err instanceof Error ? err.message : '核对失败' }
  }
}

function openSign(round: FlowRow) {
  activeRound.value = round
  formMessage.value = ''
  formOk.value = false
  signForm.value = {
    签署人: String(round.复审员 ?? round.评审员 ?? '复审员'),
    复审结论: '通过',
    评审意见: '',
  }
  modal.value = 'sign'
}

async function submitSign() {
  if (!activeRound.value) return
  const result = await reviewFlowApi.signRound(Number(activeRound.value.id), { ...signForm.value })
  if (notify(result)) {
    modal.value = 'none'
    assessment.value = null
    await reload()
  }
}

function openMaterial(ret: FlowRow) {
  formMessage.value = ''
  formOk.value = false
  materialForm.value = {
    结论编号: String(ret.结论编号), 材料名称: '', 材料类型: '补件材料',
    说明: '', 登记人: String(ret.负责人 ?? ''),
  }
  modal.value = 'material'
}

async function submitMaterial() {
  const result = await reviewFlowApi.registerMaterial({ ...materialForm.value })
  if (notify(result)) {
    modal.value = 'none'
    await reload()
  }
}

async function openTrace(returnNo: string) {
  try {
    trace.value = await reviewFlowApi.trace(returnNo)
    modal.value = 'trace'
  } catch (err) {
    banner.value = { ok: false, message: err instanceof Error ? err.message : '链路回查失败' }
  }
}

async function openDraft(draftId: number) {
  try {
    draftDetail.value = await reviewFlowApi.draftDetail(draftId)
    modal.value = 'draft'
  } catch (err) {
    banner.value = { ok: false, message: err instanceof Error ? err.message : '原签稿读取失败' }
  }
}

onMounted(() => {
  const initial = typeof route.query.return === 'string' ? route.query.return : undefined
  void reload(initial)
})
</script>

<style scoped>
.rf-section {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 14px 16px;
  margin: 14px 0;
}
.rf-section h3 {
  margin: 0 0 10px;
  font-size: 16px;
}
.rf-section h4 {
  margin: 14px 0 8px;
  font-size: 14px;
}
.mono {
  font-family: 'IBM Plex Mono', ui-monospace, monospace;
  font-size: 12px;
}
.fp {
  color: var(--muted);
}
.cell-long {
  min-width: 220px;
  max-width: 380px;
  line-height: 1.6;
  font-size: 12.5px;
}
.rf-tabs {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin: 6px 0 4px;
}
.rf-tab {
  border: 1px solid var(--border);
  background: #fff;
  border-radius: 999px;
  padding: 6px 14px;
  cursor: pointer;
  font-size: 13px;
  min-height: 36px;
}
.rf-tab.active {
  background: #173c32;
  border-color: #173c32;
  color: #f2f7f3;
  font-weight: 700;
}
.rf-banner {
  border-radius: 8px;
  padding: 10px 14px;
  margin: 10px 0;
  font-size: 13px;
  line-height: 1.6;
  border: 1px solid;
  white-space: pre-wrap;
}
.rf-ok {
  background: #ecfdf3;
  border-color: #abefc6;
  color: #067647;
}
.rf-bad {
  background: #fef3f2;
  border-color: #fecdca;
  color: #b42318;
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
.badge-ok {
  background: #ecfdf3;
  border-color: #abefc6;
  color: #067647;
}
.badge-bad {
  background: #fef3f2;
  border-color: #fecdca;
  color: #b42318;
}
.rf-sign-link {
  font-weight: 700;
}
.rf-signed-note {
  font-size: 12px;
  color: var(--muted);
}
.assessment-panel {
  margin-top: 14px;
  border: 1px solid #b9d4fb;
  background: #f8fbff;
  border-radius: 10px;
  padding: 12px 14px;
}
.assessment-verdict {
  font-size: 13.5px;
  line-height: 1.8;
  margin: 0 0 10px;
}
.assessment-grid {
  display: grid;
  grid-template-columns: 1fr 1.4fr;
  gap: 16px;
}
.assessment-grid h5 {
  margin: 0 0 6px;
  font-size: 13px;
}
.assessment-grid ul {
  margin: 0;
  padding-left: 18px;
  font-size: 13px;
  line-height: 1.8;
}
.todo-list {
  list-style: none;
  padding-left: 0 !important;
}
.rf-ok-text { color: #067647; font-size: 13px; }
.rf-bad-text { color: #b42318; font-size: 13px; font-weight: 600; }
.muted { color: var(--muted); }
.compare-table {
  margin-top: 10px;
}
.rf-form-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}
.rf-check-field label {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  color: #1f2937;
  padding-top: 18px;
}
.create-field select,
.create-field textarea {
  font: inherit;
  width: 100%;
  border: 1px solid #9eafa4;
  border-radius: 6px;
  padding: 8px;
  background: #fff;
}
.success-text { color: #15803d; }
.modal-hint {
  font-size: 12.5px;
  color: var(--muted);
  line-height: 1.7;
  margin: 0 0 12px;
}
.rf-detail-modal,
.rf-trace-modal {
  width: min(860px, 100%);
}
.rf-dl {
  display: grid;
  grid-template-columns: 110px 1fr;
  gap: 6px 12px;
  font-size: 13px;
  margin: 8px 0;
}
.rf-dl dt { color: var(--muted); }
.rf-dl dd { margin: 0; line-height: 1.7; word-break: break-all; }
.rf-fragment {
  background: #f6f8f5;
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 8px 10px;
}
.rf-opinion-list {
  padding-left: 18px;
  font-size: 13px;
  line-height: 1.8;
}
.trace-reason {
  background: #fef3c7;
  border: 1px solid #f0d48a;
  border-radius: 8px;
  padding: 10px 12px;
  font-size: 13px;
  line-height: 1.7;
}
.rf-timeline {
  list-style: none;
  margin: 0 0 12px;
  padding: 0;
  border-left: 3px solid #cfdbd5;
}
.rf-timeline li {
  display: grid;
  grid-template-columns: 96px 1fr;
  gap: 10px;
  padding: 6px 0 6px 14px;
  position: relative;
  font-size: 13px;
  line-height: 1.6;
}
.rf-timeline li::before {
  content: '';
  position: absolute;
  left: -7px;
  top: 14px;
  width: 11px;
  height: 11px;
  border-radius: 50%;
  background: #175849;
  border: 2px solid #fff;
}
.rf-timeline-date {
  font-family: 'IBM Plex Mono', monospace;
  color: var(--muted);
  font-size: 12px;
}
@media (max-width: 720px) {
  .assessment-grid,
  .rf-form-row {
    grid-template-columns: 1fr;
  }
  .rf-dl {
    grid-template-columns: 84px 1fr;
  }
}
</style>
