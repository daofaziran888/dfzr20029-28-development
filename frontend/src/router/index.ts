import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'
import RecoveryView from '@/views/RecoveryView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    // 恢复办理中心：凭据 / 收据 / 新旧两端交接核对。
    { path: '/recovery', name: 'recovery', component: RecoveryView },
    // 既有书签一律保留：/source、/crawl 等 20 个模块路径继续由共享工作台承接。
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
    // 其余未知书签不再白屏：交给工作台渲染「模块不存在/已下线」面板并给出回退入口。
    { path: '/:pathMatch(.*)*', name: 'missing-bookmark', component: WorkbenchView, props: (route) => ({ moduleKey: String(route.params.pathMatch ?? '').split('/')[0] }) },
  ],
})

export default router
