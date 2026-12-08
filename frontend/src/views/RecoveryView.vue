<template>
  <section class="recovery-page" data-testid="recovery-center" data-module="recovery">
    <header class="page-head">
      <div>
        <h2 data-testid="recovery-heading">恢复办理中心</h2>
        <p class="page-desc">
          凭值班员已领用的新登记凭据，核对旧版受理端与新版恢复端的完整收据；
          哪一端先齐备就先恢复可用的办理段，另一端上线后继续领取并核对移交。
          恢复过程只传递凭据，不会把登记正文再次提交。
        </p>
      </div>
      <RouterLink class="btn" data-testid="recovery-back-source" to="/source">返回信息源管理</RouterLink>
    </header>

    <form class="credential-bar" @submit.prevent="loadCredential">
      <label class="credential-field">
        <span>已领用的登记凭据</span>
        <input
          v-model="credentialInput"
          data-testid="recovery-credential-input"
          placeholder="例如 RC-20261208-SOURCE-001"
          autocomplete="off"
        />
      </label>
      <button class="btn primary" data-testid="recovery-load" type="submit" :disabled="loading">
        {{ loading ? '核对中…' : '核对凭据' }}
      </button>
      <button class="btn ghost" data-testid="recovery-demo" type="button" @click="loadDemo">载入演示凭据</button>
      <button class="btn ghost" data-testid="recovery-refresh" type="button" :disabled="loading" @click="loadCase">
        刷新两端状态
      </button>
    </form>

    <p v-if="formError" class="error-text recovery-form-error" data-testid="recovery-form-error" role="alert">{{ formError }}</p>

    <template v-if="current">
      <div class="case-summary" data-testid="recovery-case" :data-credential="current.credential" :data-status="current.status">
        <div class="summary-item">
          <span class="summary-label">凭据</span>
          <strong data-testid="recovery-credential">{{ current.credential }}</strong>
        </div>
        <div class="summary-item">
          <span class="summary-label">目标模块</span>
          <strong data-testid="recovery-target-name">{{ current.module_name }}</strong>
          <code data-testid="recovery-target-path">{{ current.target_path }}</code>
        </div>
        <div class="summary-item">
          <span class="summary-label">恢复状态</span>
          <strong :data-status="current.status" data-testid="recovery-status">{{ statusText[current.status] ?? current.status }}</strong>
        </div>
        <div class="summary-item">
          <span class="summary-label">登记正文指纹</span>
          <code data-testid="recovery-body-hash">{{ current.body_sha256.slice(0, 16) }}…</code>
        </div>
      </div>

      <div class="end-grid">
        <article
          v-for="end in endList"
          :key="end.key"
          class="end-card"
          :data-testid="`end-${end.key}`"
          :data-online="String(end.online)"
          :data-claimed="String(end.claimed)"
        >
          <header class="end-head">
            <h3 :data-testid="`end-${end.key}-name`">{{ end.name }}</h3>
            <span
              class="online-badge"
              :class="end.online ? 'online' : 'offline'"
              :data-testid="`end-${end.key}-online`"
            >
              {{ end.online ? '已上线' : '未上线' }}
            </span>
          </header>
          <dl class="end-facts">
            <div><dt>接手通知</dt><dd :data-testid="`end-${end.key}-notification`">{{ end.notification_delivered ? '已送达' : '可能迟到/未送达' }}</dd></div>
            <div>
              <dt>完整收据</dt>
              <dd :data-testid="`end-${end.key}-receipt`">
                <template v-if="end.receipt && end.receipt.complete">
                  {{ end.receipt.receipt_no }}（{{ end.receipt.issued_at }}）
                </template>
                <template v-else>暂无完整收据</template>
              </dd>
            </div>
            <div><dt>领取状态</dt><dd :data-testid="`end-${end.key}-claimed`">{{ end.claimed ? `已领取（${end.claimed_at}）` : '未领取' }}</dd></div>
            <div><dt>原来源移交</dt><dd :data-testid="`end-${end.key}-handover`">{{ end.handed_over ? '已移交' : '未移交' }}</dd></div>
            <div>
              <dt>旧凭据交回</dt>
              <dd :data-testid="`end-${end.key}-credential-return`">
                {{ end.credential_returned ? '已交回' : end.credential_return_required ? '需要交回' : '无需交回' }}
              </dd>
            </div>
          </dl>
          <div class="end-actions">
            <button
              class="btn primary"
              :data-testid="`claim-${end.key}`"
              type="button"
              :disabled="loading || end.claimed || !end.online || !end.receipt || !end.receipt.complete"
              @click="claimEnd(end.key)"
            >
              {{ end.claimed ? '已从该端领取' : `从${end.name}领取` }}
            </button>
            <button
              v-if="end.credential_return_required && !end.credential_returned"
              class="btn ghost"
              :data-testid="`return-credential-${end.key}`"
              type="button"
              :disabled="loading"
              @click="submitReturnCredential(end.key)"
            >
              交回旧凭据
            </button>
          </div>
        </article>
      </div>

      <div class="reconcile-bar">
        <button class="btn primary large" data-testid="recovery-reconcile" type="button" :disabled="loading" @click="reconcile">
          一次核对两端并恢复办理
        </button>
        <RouterLink
          v-if="current.ready"
          class="btn primary large"
          data-testid="recovery-continue"
          :to="current.target_path"
        >
          进入{{ current.module_name }}继续办理 →
        </RouterLink>
        <span v-if="reconcileMessage" class="reconcile-message" data-testid="recovery-reconcile-message" role="status">
          {{ reconcileMessage }}
        </span>
      </div>

      <section class="audit-panel" data-testid="recovery-facts">
        <h3>交接核对（可核对项）</h3>
        <ul class="facts-list">
          <li>
            原来源是否已经移交：
            <strong data-testid="handover-status" :data-state="handoverDone ? 'done' : 'pending'">
              {{ current.handover_done ? '已移交（两端领取完成）' : '尚未完成移交' }}
            </strong>
          </li>
          <li>
            哪方需要交回旧凭据：
            <strong data-testid="credential-return-status">
              {{ credentialReturnParty || '当前没有需要交回的旧凭据' }}
            </strong>
          </li>
          <li>
            浏览器是否又传了一次登记正文：
            <strong
              data-testid="body-replay-count"
              :data-state="current.browser_body_replays > 0 ? 'replayed' : 'not-replayed'"
            >
              {{ current.browser_body_replays > 0 ? `检测到 ${current.browser_body_replays} 次正文重放尝试（已被台账拒绝使用）` : '没有：恢复请求只携带凭据，登记正文未再上传' }}
            </strong>
          </li>
          <li>
            恢复出的业务记录：
            <strong data-testid="restored-entry">
              {{ current.restored_entry ? `#${current.restored_entry.id} ${String(current.restored_entry['源名称'] ?? '')}` : '尚未领取到收据' }}
            </strong>
          </li>
        </ul>

        <h3>恢复调用审计</h3>
        <div class="audit-table-wrap">
          <table class="audit-table" data-testid="recovery-audit">
            <thead>
              <tr><th>时间</th><th>方法</th><th>路径</th><th>端</th><th>含登记正文</th><th>说明</th></tr>
            </thead>
            <tbody>
              <tr v-for="(item, idx) in current.audit" :key="idx">
                <td>{{ item.at }}</td>
                <td>{{ item.method }}</td>
                <td class="audit-path">{{ item.path }}</td>
                <td>{{ item.end ?? '—' }}</td>
                <td :data-testid="`audit-body-${idx}`">{{ item.has_registration_body ? '是' : '否' }}</td>
                <td>{{ item.note }}</td>
              </tr>
              <tr v-if="!current.audit.length">
                <td colspan="6" class="empty-state">暂无恢复调用记录</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'

import {
  claimFromEnd,
  fetchDemoCredential,
  fetchRecoveryCase,
  reconcileRecovery,
  returnCredential as returnCredentialApi,
  type RecoveryCase,
  type RecoveryEndKey,
} from '@/api/recovery'

const route = useRoute()

const credentialInput = ref('')
const current = ref<RecoveryCase | null>(null)
const loading = ref(false)
const formError = ref('')
const reconcileMessage = ref('')
let pollTimer: number | null = null
let pollRemaining = 0

const statusText: Record<string, string> = {
  waiting: '等待收据',
  receipt_ready: '已有一端收据',
  recovered: '已恢复一段办理',
  reconciled: '两端已核对',
}

const endList = computed(() => {
  if (!current.value) return []
  return [current.value.ends.old, current.value.ends.new]
})

const handoverDone = computed(() => current.value?.handover_done ?? false)

const credentialReturnParty = computed(() => {
  if (!current.value) return ''
  const parties: string[] = []
  for (const end of [current.value.ends.old, current.value.ends.new]) {
    if (end.credential_return_required && !end.credential_returned) parties.push(end.name)
  }
  if (current.value.old_credential_returned) parties.push('旧版受理端（旧凭据已交回）')
  return parties.join('；')
})

function stopPolling() {
  if (pollTimer !== null) {
    window.clearInterval(pollTimer)
    pollTimer = null
  }
}

/** 有限轮询：新版端上线/通知迟到时自动刷新状态；两端领取完成或轮次用尽即停，绝不无限刷新。 */
function startBoundedPolling() {
  stopPolling()
  pollRemaining = 12
  pollTimer = window.setInterval(async () => {
    pollRemaining -= 1
    if (pollRemaining <= 0) {
      stopPolling()
      return
    }
    if (!credentialInput.value) return
    try {
      const next = await fetchRecoveryCase(credentialInput.value.trim())
      current.value = next
      if (next.status === 'reconciled' || (next.ends.old.claimed && next.ends.new.claimed)) {
        stopPolling()
      }
    } catch {
      /* 轮询中的单次失败不打扰值班员 */
    }
  }, 2000)
}

async function loadCase() {
  const credential = credentialInput.value.trim()
  if (!credential) {
    formError.value = '请先填写或载入已领用的登记凭据'
    return
  }
  loading.value = true
  formError.value = ''
  try {
    current.value = await fetchRecoveryCase(credential)
    try {
      window.sessionStorage.setItem('workbench.recovery.credential', credential)
    } catch {
      /* ignore */
    }
    if (current.value.status !== 'reconciled') startBoundedPolling()
  } catch (error) {
    formError.value = error instanceof Error ? error.message : '恢复单读取失败'
    current.value = null
  } finally {
    loading.value = false
  }
}

async function loadCredential() {
  await loadCase()
}

async function loadDemo() {
  loading.value = true
  formError.value = ''
  try {
    const demo = await fetchDemoCredential()
    credentialInput.value = demo.credential
    await loadCase()
  } catch (error) {
    formError.value = error instanceof Error ? error.message : '演示凭据获取失败'
  } finally {
    loading.value = false
  }
}

async function claimEnd(end: RecoveryEndKey) {
  if (!current.value) return
  loading.value = true
  reconcileMessage.value = ''
  try {
    const result = await claimFromEnd(current.value.credential, end)
    current.value = result.case
    reconcileMessage.value = result.message
    if (result.ready) stopPolling()
  } catch (error) {
    formError.value = error instanceof Error ? error.message : '领取失败'
  } finally {
    loading.value = false
  }
}

async function reconcile() {
  if (!current.value) return
  loading.value = true
  formError.value = ''
  reconcileMessage.value = ''
  try {
    const result = await reconcileRecovery(current.value.credential)
    current.value = result.case
    reconcileMessage.value = result.message
    if (result.ready) stopPolling()
  } catch (error) {
    formError.value = error instanceof Error ? error.message : '核对恢复失败'
  } finally {
    loading.value = false
  }
}

async function submitReturnCredential(end: RecoveryEndKey) {
  if (!current.value) return
  loading.value = true
  try {
    const updated = await returnCredentialApi(current.value.credential, end)
    current.value = updated
  } catch (error) {
    formError.value = error instanceof Error ? error.message : '凭据交回失败'
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  const queryCredential = String(route.query.credential ?? route.query.ticket ?? '').trim()
  const stored = (() => {
    try {
      return window.sessionStorage.getItem('workbench.recovery.credential') ?? ''
    } catch {
      return ''
    }
  })()
  credentialInput.value = queryCredential || stored
  if (credentialInput.value) {
    await loadCase()
  } else {
    await loadDemo()
  }
})

onBeforeUnmount(stopPolling)
</script>

<style scoped>
.credential-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: flex-end;
  background: #fff;
  border: 1px solid var(--border, #cfdbd5);
  border-radius: 10px;
  padding: 14px;
  margin: 16px 0;
}
.credential-field {
  display: grid;
  gap: 5px;
  flex: 1 1 280px;
  font-size: 13px;
  font-weight: 600;
  color: #344e40;
}
.credential-field input {
  width: 100%;
  border: 1px solid #9eafa4;
  border-radius: 6px;
  padding: 9px 11px;
  font: inherit;
}
.recovery-form-error {
  margin: 8px 0;
}
.case-summary {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 12px;
  background: #fff;
  border: 1px solid #cfdbd5;
  border-radius: 10px;
  padding: 16px;
  margin-bottom: 16px;
}
.summary-item {
  display: grid;
  gap: 3px;
  min-width: 0;
}
.summary-label {
  font-size: 12px;
  color: #50665e;
}
.summary-item strong {
  font-size: 15px;
  word-break: break-all;
}
.summary-item code {
  font-size: 12px;
  color: #166554;
}
.end-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: 16px;
  margin-bottom: 16px;
}
.end-card {
  background: #fff;
  border: 1px solid #cfdbd5;
  border-radius: 12px;
  padding: 18px;
  border-top: 4px solid #708c70;
}
.end-card[data-online='false'] {
  border-top-color: #b42318;
  opacity: 0.92;
}
.end-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  margin-bottom: 10px;
}
.end-head h3 {
  margin: 0;
  font-size: 18px;
}
.online-badge {
  font-size: 12px;
  font-weight: 700;
  border-radius: 999px;
  padding: 3px 10px;
  white-space: nowrap;
}
.online-badge.online {
  background: #e7f3ec;
  color: #166554;
  border: 1px solid #b9d8c6;
}
.online-badge.offline {
  background: #fef2f2;
  color: #a22b28;
  border: 1px solid #fecaca;
}
.end-facts {
  margin: 0 0 12px;
  display: grid;
  gap: 6px;
}
.end-facts div {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  font-size: 13px;
  border-bottom: 1px dashed #e2e8e4;
  padding-bottom: 5px;
}
.end-facts dt {
  color: #50665e;
  flex-shrink: 0;
}
.end-facts dd {
  margin: 0;
  text-align: right;
  font-weight: 600;
  word-break: break-all;
}
.end-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.reconcile-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  align-items: center;
  background: #fff;
  border: 1px solid #cfdbd5;
  border-radius: 10px;
  padding: 16px;
  margin-bottom: 16px;
}
.btn.large {
  min-height: 46px;
  padding: 10px 22px;
  font-size: 15px;
  text-decoration: none;
  display: inline-flex;
  align-items: center;
}
.reconcile-message {
  color: #166554;
  font-weight: 600;
  font-size: 14px;
}
.audit-panel {
  background: #fff;
  border: 1px solid #cfdbd5;
  border-radius: 12px;
  padding: 18px;
}
.audit-panel h3 {
  font-size: 16px;
  margin: 14px 0 8px;
}
.audit-panel h3:first-child {
  margin-top: 0;
}
.facts-list {
  margin: 0;
  padding-left: 20px;
  display: grid;
  gap: 6px;
  font-size: 14px;
  line-height: 1.7;
}
.audit-table-wrap {
  overflow-x: auto;
}
.audit-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12px;
}
.audit-table th,
.audit-table td {
  border: 1px solid #e2e8e4;
  padding: 7px 9px;
  text-align: left;
  vertical-align: top;
}
.audit-table th {
  background: #e6ede7;
  color: #344e40;
  white-space: nowrap;
}
.audit-path {
  font-family: ui-monospace, Menlo, monospace;
  word-break: break-all;
}
</style>
