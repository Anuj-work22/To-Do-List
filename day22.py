import asyncio
import time
import httpx
from contextlib import asynccontextmanager
from datetime import datetime,timezone
from typing import Literal
from fastapi import FastAPI,Depends,HTTPException,Request,status
from pydantic import BaseModel,Field
from Testurl import FetchResult,fetch_one

class TaskCreate(BaseModel):
    title:str=Field(min_length=3,max_length=100)
    priority:int=Field(ge=1,le=5)
    tags:list[str]=Field(default_factory=list)

class TaskResponse(BaseModel):
    id:int
    title:str
    priority:int
    tags:list[str]
    status:Literal["pending","completed"]
    created_at:datetime

class BatchCheckRequest(BaseModel):
    urls:list[str]=Field(min_length=1,max_length=20)
    max_concurrency:int=Field(default=3,ge=1,le=10)
    timeout_sec:float=Field(default=1.5,gt=0.1,le=10.0)

class BatchCheckResponse(BaseModel):
    batch_total_ms:float
    results:list[FetchResult]

@asynccontextmanager
async def lifespan(app:FastAPI):
    app.state.http_client=httpx.AsyncClient(timeout=None)
    app.state.tasks={}
    app.state.next_id=1
    yield 
    await app.state.http_client.aclose()
app=FastAPI(title="Week 4 Async Backend",lifespan=lifespan)

def get_http_client(request:Request)-> httpx.AsyncClient:
    return request.app.state.http_client

@app.post("/tasks",response_model=TaskResponse,status_code=status.HTTP_201_CREATED)
async def create_task(payload:TaskCreate,request:Request)->TaskResponse:
    task_id=request.app.state.next_id
    request.app.state.next_id+=1
    new_task=TaskResponse(id=task_id,title=payload.title,priority=payload.priority,tags=payload.tags,status="pending",created_at=datetime.now(timezone.utc))
    request.app.state.tasks[task_id]=new_task
    return new_task

@app.get("/tasks/{task_id}",response_model=TaskResponse)
async def get_task(task_id:int,request:Request) -> TaskResponse:
    task=request.app.state.tasks.get(task_id)
    if task is None:
        raise HTTPException(status_code=404,detail="Task not found")
    return task
@app.post("/health/batch-urls",response_model=BatchCheckResponse)
async def chech_batch_urls(payload:BatchCheckRequest,client:httpx.AsyncClient=Depends(get_http_client))->BatchCheckResponse:
    semaphore=asyncio.Semaphore(payload.max_concurrency)
    batch_start=time.perf_counter()
    tasks=[fetch_one(client,url,semaphore,payload.timeout_sec) for url in payload.urls]
    results= await asyncio.gather(*tasks)
    batch_total_ms=(time.perf_counter()-batch_start)*1000
    return BatchCheckResponse(batch_total_ms=batch_total_ms,results=results)
