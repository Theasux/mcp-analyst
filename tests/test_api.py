from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from scripts.build_sales_db import build_database


def build_settings(tmp_path: Path) -> Settings:
    sales_db = tmp_path / "sales.db"
    build_database(sales_db)
    return Settings(
        deepseek_api_key=None,
        allow_demo_mode=True,
        sales_db_path=sales_db,
        audit_db_path=tmp_path / "analyst.db",
        sql_max_rows=50,
    )


def test_health_tools_and_demo_chat(tmp_path: Path) -> None:
    app = create_app(build_settings(tmp_path))
    with TestClient(app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"
        assert health.json()["mcp_mode"] == "memory"
        assert "run_readonly_sql" in health.json()["tools"]

        tools = client.get("/api/tools")
        assert tools.status_code == 200
        assert len(tools.json()) >= 5

        response = client.post(
            "/api/chat/stream",
            json={"message": "各销售渠道的销售额和销量是多少？哪个渠道贡献最高？"},
        )
        assert response.status_code == 200
        assert "event: tool_start" in response.text
        assert "event: tool_result" in response.text
        assert "event: done" in response.text
        assert "天猫" in response.text

        sessions = client.get("/api/sessions")
        assert sessions.status_code == 200
        assert len(sessions.json()) == 1
        session_id = sessions.json()[0]["id"]

        detail = client.get(f"/api/sessions/{session_id}")
        assert detail.status_code == 200
        assert [message["role"] for message in detail.json()["messages"]] == ["user", "assistant"]


def test_run_trace_is_persisted(tmp_path: Path) -> None:
    app = create_app(build_settings(tmp_path))
    with TestClient(app) as client:
        response = client.post("/api/chat/stream", json={"message": "分析退款原因"})
        assert response.status_code == 200
        import json
        run_id = None
        for block in response.text.split("\n\n"):
            if "event: run" not in block:
                continue
            data_line = next(line for line in block.splitlines() if line.startswith("data:"))
            run_id = json.loads(data_line[5:].strip())["run_id"]
            break
        assert run_id

        run = client.get(f"/api/runs/{run_id}")
        assert run.status_code == 200
        payload = run.json()
        assert payload["status"] == "completed"
        assert payload["events"]
        assert any(event["tool_name"] == "run_readonly_sql" for event in payload["events"])

