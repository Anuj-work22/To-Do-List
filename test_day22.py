import asyncio
import httpx
import pytest
from day22 import app,get_http_client,lifespan

@pytest.fixture
async def client():
    async with lifespan(app):
        transport= httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport,base_url="http://test") as ac:
            yield ac
    app.dependency_overrides.clear()

@pytest.mark.anyio
async def test_create_and_get_task(client):
    res_post = await client.post("/tasks",json={"title": "Refactor UNO engine", "priority": 2, "tags": ["uno", "oop"]}  )
    assert res_post.status_code == 201
    created_data = res_post.json()
    assert created_data["id"] == 1
    assert created_data["title"] == "Refactor UNO engine"
    assert created_data["status"] == "pending"

    # 2. Fetch the created task via GET
    res_get = await client.get("/tasks/1")
    assert res_get.status_code == 200
    assert res_get.json()["id"] == 1

    # 3. Verify missing task returns 404
    res_missing = await client.get("/tasks/999")
    assert res_missing.status_code == 404


@pytest.mark.anyio
async def test_create_task_validation_error(client):
    res = await client.post("/tasks",json={"title": "ab", "priority": 99})
    assert res.status_code == 422

@pytest.mark.anyio
async def test_batch_urls_offline(client):
    async def mock_handler(request: httpx.Request) -> httpx.Response:
        if "slow" in str(request.url):
            await asyncio.sleep(0.5)
        return httpx.Response(200, json={"ok": True})

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(mock_handler))
    app.dependency_overrides[get_http_client] = lambda: mock_client

    res = await client.post(
        "/health/batch-urls",
        json={"urls": ["https://fast.local/ping", "https://slow.local/hang"],"max_concurrency":"2","timeout_sec":"0.2"}
    )
    await mock_client.aclose()

    assert res.status_code == 200
    body = res.json()
    assert len(body["results"]) == 2
    # Check results by URL
    by_url = {item["url"]: item for item in body["results"]}
    assert by_url["https://fast.local/ping"]["status_code"] == 200
    assert by_url["https://fast.local/ping"]["error"] is None
    assert by_url["https://slow.local/hang"]["status_code"] is None
    assert by_url["https://slow.local/hang"]["error"] == "Timeout"