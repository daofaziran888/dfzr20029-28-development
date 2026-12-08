# 网络舆情智能预警平台

采集多源舆情数据，用本地文本分类模型判断情感倾向与预警等级，低置信度转人工研判。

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
| 信息源管理 | `source` | 信息源 | 源名称、源类型、URL |
| 采集任务 | `crawl` | 采集任务 | 任务名称、信息源、关键词 |
| 舆情收录 | `inbox` | 舆情条目 | 标题、来源、URL |
| 情感模型 | `model` | 模型版本 | 模型名称、算法类型、训练样本数 |
| 情感分析 | `predict` | 分析结果 | 舆情编号、预测情感、置信度 |
| 预警规则 | `rule` | 预警规则 | 规则名称、触发条件、预警等级 |
| 预警事件 | `alert` | 预警事件 | 事件编号、舆情编号、预警等级 |
| 专题追踪 | `topic` | 专题 | 专题名称、关键词组合、创建日期 |
| 人工研判 | `review` | 研判记录 | 舆情编号、研判人、研判意见 |
| 复核任务 | `task` | 复核单 | 任务编号、舆情编号、复核原因 |
| 标签字典 | `label` | 标签 | 标签名称、标签类别、判定说明 |
| 关键词库 | `keyword` | 关键词 | 关键词、词性、权重 |
| 舆情报告 | `report` | 舆情报告 | 报告名称、报告周期、统计范围 |
| 趋势分析 | `trend` | 趋势数据 | 分析日期、话题名称、热度值 |
| 标注反馈 | `feedback` | 标注记录 | 舆情编号、原始预测、人工标注 |
| 模型重训 | `retrain` | 训练记录 | 训练编号、训练样本、训练日期 |
| 敏感词管理 | `sensitive` | 敏感词 | 敏感词、级别、启用日期 |
| 竞品分析 | `compete` | 竞品档案 | 竞品名称、监测关键词、最新动态 |
| 信源核验 | `verify` | 核验记录 | 信息源编号、核验日期、核验方式 |
| 监控面板 | `dashboard` | 统计指标 | 统计日期、指标名称、指标值 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 资源中断与恢复

针对「入口文档已到达、生产脚本却 404/离线」和「脚本能加载、业务来源查询失败」两类故障，做了分层恢复：

- **脚本资源故障页**：`frontend/index.html` 内联了零依赖故障外壳。入口模块脚本加载失败时（捕获阶段监听脚本 `error`，另有 12 秒挂载兜底），在原 URL（如 `/source`）直接渲染故障页：
  - `[data-testid="recovery-page"]` 容器带 `data-failure-kind="resource"`，与业务接口错误区分；
  - `[data-testid="recovery-target-name"]` / `[data-testid="recovery-target-path"]` / `[data-testid="recovery-target"]` 标明目标模块与书签地址；
  - `[data-testid="recovery-retry"]`（可见文案「重试」，别名 `[data-testid="retry"]`、`[data-testid="retry-entry"]`）只做**一轮**受控的入口脚本重新注入（`data-attempts` 记录轮次，busy 守卫保证只有一个实例），不做任何自动循环刷新；成功后 Vue 在原路由挂载，故障外壳移出 DOM。
- **业务接口故障态**：`WorkbenchView.vue` 把列表分为 `loading / ready / error` 三态。来源查询失败时显示 `[data-testid="list-error"]`（`data-failure-kind="api"`，带 `data-error-kind` 与 `data-error-status`）和 `[data-testid="list-retry"]`（别名 `[data-testid="retry-list"]`）；只有接口成功且 `items` 为 0 才显示 `[data-testid="list-empty"]`，离线绝不会被误判为「暂无记录」。重试每次只发起一次新读取。
- **凭据 / 收据 / 新旧两端交接**：`/recovery`（`RecoveryView.vue`）配合后端 `/api/recovery/*`（`app/routers/recovery.py`、`app/recovery_store.py`）实现。值班员凭已领用凭据核对旧版受理端（`old`）与新版恢复端（`new`）的完整收据：任一端先齐备即先领取并在目标模块幂等恢复一段办理（凭据标记去重），另一端上线后继续领取、核对移交、交回旧凭据；恢复请求只携带凭据，不携带登记正文，所有调用记入审计（`browser_body_replays` 与审计表可核对浏览器是否重传正文）。故障页凭据框（`[data-testid="recovery-credential-input"]`）或 URL 的 `credential/ticket/rc` 参数可把凭据带入一次点击的恢复闭环。
- **书签兼容**：`/source` 等 20 个模块路由保持不变，新增 `/recovery` 与未知书签兜底面板；Vite dev/preview 均有 SPA 回退与 `/api` 代理；后端在 `frontend/dist` 存在时还会同源托管构建产物并对非 API 路径回退 `index.html`，发布或回滚后旧书签仍可直接打开，缺失的哈希脚本返回 404 从而被故障外壳识别。
- 未提交的登记表单只存在于组件内存，恢复流程不持久化、不重放任何登记正文。

## 工作台使用

分类器在本机用带标签的反馈样本构建 TF-IDF 向量，按余弦相似度寻找邻近样本。样本不足或类别分数接近时转人工复核，复核记录会进入后续预测。无需模型密钥。
