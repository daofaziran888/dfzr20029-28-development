/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_BASE?: string
  readonly VITE_APP_NAME?: string
  readonly VITE_RECOVERY_BASE?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}

interface Window {
  /** main.ts 完成 Vue 挂载后置为 true，index.html 故障外壳据此隐藏。 */
  __WORKBENCH_MOUNTED__?: boolean
  /** index.html 内联故障引导暴露的受控重试句柄（仅排障/自动化核对用）。 */
  __RECOVERY_FALLBACK__?: {
    moduleKey: string
    moduleName: string
    target: string
    credential: string
    attempts: () => number
    retry: () => Promise<void>
  }
}
