"""网络舆情智能预警平台 后端服务入口。

启动：uvicorn app.main:app --host 127.0.0.1 --port 8000
健康检查：GET /api/health
"""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from app.triage_feature import router as feature_router
from app.config import settings
from app.routers import ROUTERS
from app.store import store

app = FastAPI(title="网络舆情智能预警平台", version="1.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict[str, object]:
    """健康检查：确认服务已经监听、示例数据已经就绪。"""
    return {"ok": True, "app": settings.app_name, "modules": len(store.module_names())}


@app.get("/api/overview")
def overview() -> dict[str, object]:
    """运营概览：把各业务模块的待处理量汇总成看板卡片。"""
    return store.overview()


# 资源路由含 /api/{module}，必须放在 health / overview 之后注册，
# 否则固定路径会被动态路径抢先匹配。
app.include_router(feature_router)
for module in ROUTERS:
    app.include_router(module.router)


# 可选的生产态托管：当 frontend/dist 已构建时，由后端同源提供静态资源，
# 并对非 API 的前端路径回退 index.html，保证 /source 等旧书签在重新发布、
# 回滚后仍可直接打开（SPA history 路由兼容）。开发态仍由 Vite 5173 提供页面。
FRONTEND_DIST = Path(
    os.environ.get(
        "FRONTEND_DIST",
        str(Path(__file__).resolve().parents[2] / "frontend" / "dist"),
    )
)

if FRONTEND_DIST.is_dir():

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_frontend(full_path: str) -> FileResponse:
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="未找到该接口")
        candidate = (FRONTEND_DIST / full_path).resolve()
        try:
            candidate.is_relative_to(FRONTEND_DIST.resolve())
        except AttributeError:  # pragma: no cover - 极旧 Python
            if FRONTEND_DIST.resolve() not in candidate.parents:
                raise HTTPException(status_code=404, detail="资源不存在")
        if full_path and candidate.is_file():
            return FileResponse(str(candidate))
        # 带文件后缀但缺失的资源（如发布后旧哈希脚本）直接 404，
        # 让前端故障外壳能识别为脚本资源故障，而不是把 HTML 当 JS 返回。
        if "." in Path(full_path).name:
            raise HTTPException(status_code=404, detail=f"静态资源不存在：{full_path}")
        return FileResponse(str(FRONTEND_DIST / "index.html"))
