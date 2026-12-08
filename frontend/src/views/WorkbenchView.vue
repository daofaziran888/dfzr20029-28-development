<template>
  <section v-if="!meta" class="page" data-testid="unknown-module-page" :data-module-key="props.moduleKey">
    <header class="page-head">
      <div>
        <h2>业务模块不存在或已下线</h2>
        <p class="page-desc">书签指向的模块「{{ props.moduleKey }}」在当前版本中没有登记。重新发布或回滚后，请从信息源管理等现有模块继续办理。</p>
      </div>
    </header>
    <div class="recovery-panel" data-testid="unknown-module">
      <p>没有找到模块 key 为 <code>{{ props.moduleKey }}</code> 的业务配置。</p>
      <div class="page-actions">
        <RouterLink class="btn primary" data-testid="unknown-goto-source" to="/source">前往信息源管理</RouterLink>
        <RouterLink class="btn" data-testid="unknown-goto-overview" to="/">返回运营概览</RouterLink>
      </div>
    </div>
  </section>

  <section v-else class="page" :data-module="meta.key" data-testid="module-page">
    <header class="page-head">
      <div>
        <h2 data-testid="module-title">{{ meta.name }}</h2>
        <p class="page-desc">{{ meta.desc }}</p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate">
          登记{{ meta.entity }}
        </button>
        <button class="btn" data-testid="export" type="button" @click="exportRows">
          导出{{ meta.name }}清单
        </button>
        <RouterLink class="btn" data-testid="open-recovery-center" to="/recovery">恢复中心</RouterLink>
      </div>
    </header>

    <div v-if="recoveryCase && recoveryCase.ready" class="recovery-banner" data-testid="recovery-banner" role="status">
      <strong>恢复办理已接通：</strong>
      凭据 <code data-testid="recovery-banner-credential">{{ recoveryCase.credential }}</code>
      已核对到完整收据，{{ meta.name }}的一段办理已恢复（台账记录 #{{ recoveryCase.restored_entry?.id ?? '—' }}）。
      <RouterLink :to="`/recovery?credential=${encodeURIComponent(recoveryCase.credential)}`" data-testid="recovery-banner-link">
        查看新旧两端核对结果
      </RouterLink>
    </div>

    <div class="stat-row">
      <article v-for="item in stats" :key="item.label" class="stat-card">
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value }}</strong>
      </article>
    </div>

    <p class="status-legend">
      <span v-for="item in statusSummary" :key="item.status" class="legend-item">
        {{ item.status }}：{{ item.count }}
      </span>
    </p>

    <form class="filter-bar" @submit.prevent="reload">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <!-- 业务接口故障：与浏览器资源（脚本）故障是两类不同恢复动作，单独成板。 -->
    <div
      v-if="listState === 'error' && rows.length === 0"
      class="recovery-panel list-error-panel"
      data-testid="list-error"
      data-failure-kind="api"
      data-error-domain="business-api"
      :data-error-kind="listErrorKind"
      :data-error-status="listErrorStatus ?? ''"
      role="alert"
      aria-live="assertive"
    >
      <h3 data-testid="list-error-title">业务列表暂时读取失败</h3>
      <p class="error-text" data-testid="list-error-message">{{ listError }}</p>
      <p class="recovery-hint">
        页面脚本已正常加载，失败的是「{{ meta.name }}」的来源查询接口。这与脚本 404 的资源故障不同，
        请重新读取列表；不会把任何未提交的登记内容当作已登记重放。
      </p>
      <div class="page-actions">
        <span class="retry-alias" data-testid="retry-list" @click="retryList">
          <span class="retry-alias" data-testid="retry" @click="retryList">
            <button
              class="btn primary"
              data-testid="list-retry"
              type="button"
              :disabled="retryInFlight"
              :aria-busy="retryInFlight"
              @click="retryList"
            >
              {{ retryInFlight ? '正在重新读取…' : '重新读取列表' }}
            </button>
          </span>
        </span>
      </div>
    </div>

    <template v-else>
      <div class="table-scroll"><table class="data-table">
        <thead>
          <tr>
            <th v-for="column in meta.fields" :key="column">{{ column }}</th>
            <th>当前状态</th>
            <th>可执行动作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-if="listState === 'loading' && rows.length === 0" data-testid="list-loading-row">
            <td :colspan="meta.fields.length + 2" class="empty-state" data-testid="list-loading">
              正在读取{{ meta.name }}列表…
            </td>
          </tr>
          <tr v-for="row in rows" :key="String(row.id)" :data-testid="`row-${row.id}`" :data-status="String(row.status)">
            <td v-for="column in meta.fields" :key="column">{{ row[column] ?? '—' }}</td>
            <td>{{ row.status }}</td>
            <td class="row-actions">
              <button
                v-for="action in meta.actions"
                :key="action"
                class="link"
                type="button"
                :data-testid="`action-${row.id}-${action}`"
                @click="runAction(action, row)"
              >
                {{ action }}
              </button>
            </td>
          </tr>
          <!-- 只有接口成功返回且确实为 0 条时才是「真正没有记录」。 -->
          <tr v-if="listState === 'ready' && rows.length === 0">
            <td :colspan="meta.fields.length + 2" class="empty-state" data-testid="list-empty">
              暂无{{ meta.name }}数据，可先登记{{ meta.entity }}
            </td>
          </tr>
        </tbody>
      </table></div>
    </template>

    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记{{ meta.entity }}</h3>
        <label v-for="field in meta.fields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="createValues[field]" :data-testid="`create-${field}`" :required="meta.fields.slice(0, 3).includes(field)" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <footer class="page-foot">
      <span>共 {{ total }} 条{{ meta.name }}记录</span>
      <span v-if="errorMessage" class="error-text" data-testid="page-error">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'

import {
  createEntry,
  downloadEntries,
  listEntries,
  moduleMeta,
  runAction as applyAction,
} from '@/api/backend-service'
import { describeApiError } from '@/api/client'
import { reconcileRecovery, type RecoveryCase } from '@/api/recovery'
import { MODULE_BY_KEY } from '@/data/modules'
import type { EntryRow } from '@/data/types'

const props = defineProps<{ moduleKey: string }>()
const route = useRoute()

const meta = computed(() => MODULE_BY_KEY.get(props.moduleKey) ?? null)
// moduleMeta 仍供其它模块复用；这里对未知书签走兜底面板。
const knownMeta = computed(() => (meta.value ? moduleMeta(props.moduleKey) : null))

const rows = ref<EntryRow[]>([])
const total = ref(0)
const errorMessage = ref('')
const filters = ref<Record<string, string>>({})
const filterFields = computed(() => knownMeta.value?.fields.slice(0, 3) ?? [])
const showCreate = ref(false)
const creating = ref(false)
const createValues = ref<Record<string, string>>({})

// 列表三态：loading（读取中）/ ready（成功，含真空）/ error（离线或接口错误）。
const listState = ref<'loading' | 'ready' | 'error'>('loading')
const listError = ref('')
const listErrorKind = ref<'network' | 'http' | 'parse' | 'unknown'>('unknown')
const listErrorStatus = ref<number | null>(null)

// 恢复凭据核对结果（可选：URL 带 credential 或会话中存有已领用凭据时触发）。
const recoveryCase = ref<RecoveryCase | null>(null)
const retryInFlight = ref(false)

const stats = computed(() => {
  const m = knownMeta.value
  if (!m) return []
  return [
    { label: m.metrics[0], value: total.value },
    { label: m.metrics[1], value: rows.value.filter((row) => row.status === m.statuses[1]).length },
    {
      label: m.metrics[2],
      value: rows.value.filter((row) => row.status === (m.statuses.includes('已确认') ? '已确认' : m.statuses[m.statuses.length - 1])).length,
    },
  ]
})
const statusSummary = computed(() => {
  const m = knownMeta.value
  if (!m) return []
  return m.statuses.map((status) => ({
    status,
    count: rows.value.filter((row) => String(row.status) === status).length,
  }))
})

function resetFilters() {
  filters.value = {}
  void reload()
}

async function exportRows() {
  errorMessage.value = ''
  try {
    await downloadEntries(props.moduleKey, filters.value)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '导出失败'
  }
}

function openCreate() {
  const m = knownMeta.value
  if (!m) return
  createValues.value = Object.fromEntries(m.fields.map((field) => [field, '']))
  errorMessage.value = ''
  showCreate.value = true
}

async function submitCreate() {
  creating.value = true
  errorMessage.value = ''
  try {
    const result = await createEntry(props.moduleKey, createValues.value)
    if (!result.ok) throw new Error(result.message)
    showCreate.value = false
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '登记失败'
  } finally {
    creating.value = false
  }
}

async function runAction(action: string, row: EntryRow) {
  errorMessage.value = ''
  try {
    const result = await applyAction(props.moduleKey, Number(row.id), action)
    if (!result.ok) throw new Error(result.message)
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '操作失败'
  }
}

let requestNumber = 0
async function reload() {
  if (!knownMeta.value) return
  const current = ++requestNumber
  errorMessage.value = ''
  if (rows.value.length === 0) listState.value = 'loading'
  try {
    const payload = await listEntries(props.moduleKey, filters.value)
    if (current !== requestNumber) return
    rows.value = payload.items
    total.value = payload.total
    listState.value = 'ready'
    listError.value = ''
    listErrorStatus.value = null
  } catch (error) {
    if (current !== requestNumber) return
    const info = describeApiError(error)
    listError.value = info.message
    listErrorKind.value = info.kind
    listErrorStatus.value = info.status
    if (rows.value.length === 0) {
      // 关键区分：读取失败时绝不渲染「暂无数据」空态。
      listState.value = 'error'
    } else {
      errorMessage.value = info.message
    }
  }
}

async function retryList() {
  if (listState.value === 'loading' || retryInFlight.value) return
  retryInFlight.value = true
  try {
    await reload()
  } finally {
    retryInFlight.value = false
  }
}

function resolveCredential(): string {
  const query = route.query
  const fromQuery = String(query.credential ?? query.ticket ?? query.rc ?? query.receipt ?? '')
  if (fromQuery) return fromQuery
  try {
    return window.sessionStorage.getItem('workbench.recovery.credential') ?? ''
  } catch {
    return ''
  }
}

/**
 * 进入模块前先完成凭据核对（只发凭据，不发登记正文），
 * 确保恢复出的记录能包含在随后唯一的一次列表读取里。
 * 核对失败不阻断业务列表本身的读取。
 */
async function reconcileBeforeList() {
  const credential = resolveCredential()
  if (!credential) return
  try {
    window.sessionStorage.setItem('workbench.recovery.credential', credential)
    const result = await reconcileRecovery(credential)
    recoveryCase.value = result.case
  } catch (error) {
    // 恢复端不可用时保留普通模块流程；错误会在恢复中心页可查。
    console.warn('[recovery] 凭据核对未完成：', error)
  }
}

onMounted(async () => {
  await reconcileBeforeList()
  await reload()
})
</script>

<style scoped>
.recovery-panel {
  background: #fff;
  border: 1px solid #cfdbd5;
  border-radius: 12px;
  padding: 28px;
  margin: 16px 0;
}
.list-error-panel {
  border-top: 4px solid #b42318;
}
.list-error-panel h3 {
  margin: 0 0 8px;
  font-size: 18px;
  color: #7a271a;
}
.recovery-hint {
  color: #50665e;
  font-size: 13px;
  line-height: 1.7;
  max-width: 720px;
}
.retry-alias {
  display: inline-block;
  line-height: 0;
}
.recovery-banner {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 10px;
  align-items: center;
  background: #e7f3ec;
  border: 1px solid #b9d8c6;
  color: #163e32;
  border-radius: 10px;
  padding: 12px 16px;
  margin: 14px 0;
  font-size: 14px;
}
.recovery-banner a {
  color: #166554;
  font-weight: 700;
  margin-left: auto;
}
</style>
