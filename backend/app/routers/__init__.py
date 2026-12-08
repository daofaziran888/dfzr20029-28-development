"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。

注意顺序：recovery 自带 /api/recovery 前缀且路径更具体，必须先于通用的
/api/{module}/{entry_id} 资源路由注册，否则 /api/recovery/demo 会被当成
module=recovery、entry_id=demo 而触发整数校验错误。
"""
from __future__ import annotations

from app.routers import recovery, resource, sentiment_api

ROUTERS = [recovery, resource, sentiment_api]
