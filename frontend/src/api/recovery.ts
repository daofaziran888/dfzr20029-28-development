/**
 * 恢复办理（凭据 / 收据 / 新旧两端交接）客户端。
 *
 * 关键约束：恢复流程只凭「已经领用的登记凭据」与两端核对收据，
 * 所有写请求都不携带登记正文（values），因此浏览器不会把登记正文再传一次，
 * 也不会把未执行的登记当作已提交重放。
 */
import { ApiRequestError, request } from './client'

export type RecoveryEndKey = 'old' | 'new'

export type Receipt = {
  receipt_no: string
  complete: boolean
  issued_at: string
  module: string
  record_id: number | null
  note?: string
} | null

export type RecoveryEndState = {
  key: RecoveryEndKey
  name: string
  kind: 'legacy-acceptance' | 'new-recovery'
  online: boolean
  notification_delivered: boolean
  credential_held: boolean
  credential_return_required: boolean
  credential_returned: boolean
  handed_over: boolean
  receipt: Receipt
  claimed: boolean
  claimed_at: string | null
}

export type RecoveryCase = {
  credential: string
  status: 'waiting' | 'receipt_ready' | 'recovered' | 'reconciled'
  module: string
  module_name: string
  target_path: string
  entity: string
  claimed_at: string
  body_sha256: string
  body_fields: string[]
  ready: boolean
  restored_entry: Record<string, string | number | boolean> | null
  handover_done: boolean
  old_credential_returned: boolean
  browser_body_replays: number
  ends: Record<RecoveryEndKey, RecoveryEndState>
  audit: RecoveryAuditItem[]
}

export type RecoveryAuditItem = {
  at: string
  method: string
  path: string
  end?: string | null
  has_registration_body: boolean
  body_sha256: string | null
  note: string
}

export type ReconcileResult = {
  ok: boolean
  message: string
  case: RecoveryCase
  claimed_ends: RecoveryEndKey[]
  ready: boolean
}

async function readJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await request(path, init)
  if (!response.ok) {
    let detail = `恢复接口返回 ${response.status}`
    try {
      const body = await response.json()
      if (body && typeof body.detail === 'string') detail = body.detail
    } catch {
      /* 忽略错误体解析失败 */
    }
    throw new ApiRequestError(detail, { kind: 'http', status: response.status, url: path })
  }
  return (await response.json()) as T
}

export function fetchDemoCredential(): Promise<{ credential: string; module: string; target_path: string }> {
  return readJson('/api/recovery/demo')
}

export function fetchRecoveryCase(credential: string): Promise<RecoveryCase> {
  return readJson(`/api/recovery/cases/${encodeURIComponent(credential)}`)
}

/** 从指定一端领取完整收据对应的办理段；请求体只含凭据，绝不含登记正文。 */
export function claimFromEnd(credential: string, end: RecoveryEndKey): Promise<ReconcileResult> {
  return readJson(`/api/recovery/cases/${encodeURIComponent(credential)}/claim/${end}`, {
    method: 'POST',
    // 刻意只发空对象：凭据在路径上，登记正文由服务端台账持有。
    body: JSON.stringify({}),
  })
}

/** 一次核对两端：哪端先有完整收据就先恢复可用办理段；另一端上线后继续领取。 */
export function reconcileRecovery(credential: string): Promise<ReconcileResult> {
  return readJson(`/api/recovery/cases/${encodeURIComponent(credential)}/reconcile`, {
    method: 'POST',
    body: JSON.stringify({}),
  })
}

/** 交回旧凭据（由台账指明需要交回的一方）。 */
export async function returnCredential(credential: string, end: RecoveryEndKey): Promise<RecoveryCase> {
  const result = await readJson<{ ok: boolean; message: string; case: RecoveryCase }>(
    `/api/recovery/cases/${encodeURIComponent(credential)}/return-credential`,
    {
      method: 'POST',
      body: JSON.stringify({ end }),
    },
  )
  return result.case
}
