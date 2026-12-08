import { createApp } from 'vue'

import App from './App.vue'
import router from './router'
import './styles/global.css'

const app = createApp(App)

// 供 index.html 内的零依赖故障页判断「生产脚本是否真正启动」：
// 只有 Vue 完成挂载才置位，脚本 404 时该标记永远不会出现。
app.config.errorHandler = (error, _instance, info) => {
  console.error('[workbench] 应用运行时错误：', info, error)
}

app.use(router)
app.mount('#app')

window.__WORKBENCH_MOUNTED__ = true
window.dispatchEvent(new CustomEvent('workbench:mounted'))
