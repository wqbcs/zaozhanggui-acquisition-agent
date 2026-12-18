from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from ..identity import authenticate
from .service import CATEGORIES, build_scripts, hot_topics, publish_package

router = APIRouter(prefix="/api/v1/growth")
PlatformCode = Literal["DOUYIN", "XIAOHONGSHU", "KUAISHOU", "SHIPINHAO"]


class ScriptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    topic_id: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    product_name: Annotated[str, StringConstraints(max_length=40)] = ""
    price_fen: int | None = Field(default=None, ge=0, le=10_000_000)
    selling_points: Annotated[str, StringConstraints(max_length=150)] = ""
    audience: Annotated[str, StringConstraints(max_length=60)] = ""
    duration_seconds: int = Field(default=20, ge=10, le=60)


class PublishRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    platforms: Annotated[list[PlatformCode], Field(min_length=1, max_length=4)]
    title: Annotated[str, StringConstraints(min_length=1, max_length=80)]
    description: Annotated[str, StringConstraints(max_length=2000)] = ""
    topics: Annotated[list[Annotated[str, StringConstraints(max_length=30)]], Field(max_length=10)] = []
    price_fen: int | None = Field(default=None, ge=0, le=10_000_000)


@router.get("/categories")
def categories(request: Request):
    with request.app.state.session_factory() as session:
        authenticate(request, session)
    return {"items": [{"id": key, "label": label} for key, label in CATEGORIES]}


@router.get("/hot-topics")
def topics(request: Request, category: Annotated[str | None, Query(max_length=20)] = None):
    with request.app.state.session_factory() as session:
        authenticate(request, session)
    items, scope = hot_topics(category)
    return {"scope": scope, "items": items, "source": "DEMO", "live": False,
            "note": "示例热点：未接入抖音开放平台或第三方热点数据，仅用于走通二创流程。"}


@router.post("/scripts")
def scripts(payload: ScriptRequest, request: Request):
    with request.app.state.session_factory() as session:
        authenticate(request, session, write=True)
    return {"items": build_scripts(payload), "generator": "RULE_BASED",
            "notice": "脚本由本地规则模板生成，已结合商品与价格；配置门店文本模型后可改写为更贴店的口吻。"}


@router.post("/publish-package")
def publish(payload: PublishRequest, request: Request):
    with request.app.state.session_factory() as session:
        authenticate(request, session, write=True)
    return publish_package(payload)