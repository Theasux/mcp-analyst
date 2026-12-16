from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import get_services
from app.container import AppServices
from app.schemas import HealthResponse, RunOut, SampleQuestion, ToolOut


router = APIRouter(prefix="/api", tags=["meta"])


SAMPLE_QUESTIONS = [
    SampleQuestion(title="地区销售表现", question="各地区销售额和销量表现如何？请找出销售额最高的地区。"),
    SampleQuestion(title="渠道分析", question="各销售渠道的销售额和销量是多少？哪个渠道贡献最高？"),
    SampleQuestion(title="品类分析", question="不同商品品类的销售额和销量如何？"),
    SampleQuestion(title="退款原因", question="退款金额最高的原因是什么？各退款原因的表现如何？"),
    SampleQuestion(title="库存概览", question="各品类的库存数量和平均价格是多少？"),
    SampleQuestion(title="月度趋势", question="2026 年各月销售额的变化趋势如何？"),
]


@router.get("/health", response_model=HealthResponse)
async def health(services: AppServices = Depends(get_services)) -> HealthResponse:
    tools = await services.toolkit.list_tools()
    return HealthResponse(
        status="ok",
        app=services.settings.app_name,
        llm_configured=services.settings.llm_configured,
        mcp_mode=services.settings.mcp_mode,
        tools=[tool.name for tool in tools],
        database=str(services.settings.sales_db_path),
    )


@router.get("/tools", response_model=list[ToolOut])
async def list_tools(services: AppServices = Depends(get_services)) -> list[ToolOut]:
    tools = await services.toolkit.list_tools(refresh=True)
    return [
        ToolOut(
            name=tool.name,
            description=tool.description or "",
            input_schema=tool.inputSchema or {},
        )
        for tool in tools
    ]


@router.get("/sample-questions", response_model=list[SampleQuestion])
def sample_questions() -> list[SampleQuestion]:
    return SAMPLE_QUESTIONS


@router.get("/runs/{run_id}", response_model=RunOut)
def get_run(run_id: str, services: AppServices = Depends(get_services)) -> RunOut:
    run = services.repository.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="运行记录不存在")
    return RunOut(
        id=run["id"],
        session_id=run["session_id"],
        question=run["question"],
        status=run["status"],
        answer=run["answer"],
        created_at=datetime.fromisoformat(run["created_at"]),
        finished_at=datetime.fromisoformat(run["finished_at"]) if run["finished_at"] else None,
        events=run["events"],
    )
