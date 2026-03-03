# 首先加载 .env 文件（必须在任何模块导入之前）
try:
    from dotenv import load_dotenv
    from pathlib import Path
    env_path = Path(__file__).parent.parent.parent / ".env"
    if env_path.exists():
        load_dotenv(env_path, override=True)
        print(f"✅ Loaded .env from {env_path}")
    else:
        print(f"⚠️ .env file not found at {env_path}")
except ImportError:
    print("⚠️ python-dotenv not installed, skipping .env loading")

import json
from fastapi import FastAPI, HTTPException, BackgroundTasks, Depends, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Dict, Any, Optional, List
import asyncio
import uuid
import logging
from datetime import datetime

from pytest import Session

from src.workflows.software_development import SoftwareDevelopmentWorkflow
from src.workflows.state import ProjectState, WorkflowStatus
from src.api.websocket import manager, handle_websocket, notify_workflow_start, notify_agent_start, notify_agent_complete, notify_task_progress, notify_iteration_start, notify_git_operation, notify_file_created
from src.api.models import router as models_router
from src.database import create_tables, get_db, SessionLocal
from src.models.llm_models import Project, AgentExecution
from config.settings import settings
from src.services.nvidia_mcp_client import nvidia_mcp_client
from src.utils.error_collector import init_error_collector, get_error_collector

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Create FastAPI app
app = FastAPI(
    title="Engineering Agent Team API",
    description="API for multi-agent software development workflow",
    version="0.1.0"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include models router
app.include_router(models_router)


# Startup event to initialize database
@app.on_event("startup")
async def startup_event():
    """Initialize database and error collector on startup."""
    try:
        logger.info("Initializing database tables...")
        create_tables()
        logger.info("Database tables initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize database: {e}", exc_info=True)
    
    # Initialize error collector
    try:
        logger.info("Initializing error collector...")
        log_dir = Path(settings.project_root) / "logs" / "errors"
        init_error_collector(log_dir=str(log_dir))
        logger.info(f"Error collector initialized. Logs will be saved to: {log_dir}")
    except Exception as e:
        logger.error(f"Failed to initialize error collector: {e}", exc_info=True)


# In-memory storage for active workflows
# In production, use a proper database
active_workflows: Dict[str, Dict[str, Any]] = {}
workflow_results: Dict[str, ProjectState] = {}


def update_project_status(db, workflow_id: str, **kwargs):
    """Update project status in database."""
    project = db.query(Project).filter(Project.workflow_id == workflow_id).first()
    if project:
        for key, value in kwargs.items():
            if hasattr(project, key):
                setattr(project, key, value)
        db.commit()
    return project


# Pydantic models for API
class ProjectRequest(BaseModel):
    name: str
    description: str
    config: Optional[Dict[str, Any]] = None
    agent_settings: Optional[Dict[str, int]] = None  # {"planner": 1, "developer": 3, ...}


class ProjectResponse(BaseModel):
    project_id: str
    name: str
    description: str
    status: str
    created_at: datetime
    workflow_id: Optional[str] = None


class WorkflowStatusResponse(BaseModel):
    workflow_id: str
    project_id: str
    status: str
    current_agent: Optional[str] = None
    progress: float
    tasks_completed: int
    total_tasks: int
    last_updated: datetime


class AgentResultResponse(BaseModel):
    agent_name: str
    status: str
    output: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    timestamp: datetime


class NvidiaMcpRequest(BaseModel):
    model_name: Optional[str] = None
    method: Optional[str] = None
    payload: Dict[str, Any]
    rpm: Optional[int] = 60
    fallback: Optional[bool] = True
    fallback_method: Optional[str] = None


class NvidiaSwitchRequest(BaseModel):
    model_name: str


# API endpoints
@app.get("/")
async def root():
    """Root endpoint with API information."""
    return {
        "name": "Engineering Agent Team API",
        "version": "0.1.0",
        "description": "Multi-agent software development workflow",
        "endpoints": {
            "projects": "/api/projects",
            "workflows": "/api/workflows",
            "status": "/api/status/{workflow_id}",
            "results": "/api/results/{workflow_id}"
        }
    }


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "timestamp": datetime.now()}


@app.get("/api/projects")
async def list_projects(db: Session = Depends(get_db)):
    """List all projects from database."""
    try:
        projects_db = db.query(Project).order_by(Project.created_at.desc()).all()
        projects = []
        for p in projects_db:
            projects.append({
                "project_id": p.project_id,
                "workflow_id": p.workflow_id,
                "name": p.name,
                "description": p.description or "",
                "status": p.status,
                "created_at": p.created_at.isoformat() if p.created_at else None,
                "progress": p.progress or 0,
                "tasks_completed": p.tasks_completed or 0,
                "total_tasks": p.total_tasks or 0,
                "current_agent": p.current_agent,
            })
        return {"projects": projects}
    except Exception as e:
        logger.error(f"Failed to list projects: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/projects/select-dir")
async def select_project_dir():
    """Open a native directory picker and return the selected path."""
    try:
        def _pick_dir() -> str:
            from tkinter import Tk, filedialog
            root = Tk()
            root.withdraw()
            root.attributes("-topmost", True)
            path = filedialog.askdirectory()
            root.destroy()
            return path or ""

        selected = await asyncio.to_thread(_pick_dir)
        if not selected:
            raise HTTPException(status_code=400, detail="No directory selected")
        return {"path": selected}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Directory picker failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/mcp/nvidia")
async def mcp_nvidia(request: NvidiaMcpRequest):
    """Unified NVIDIA ecosystem MCP endpoint."""
    try:
        logger.info(f"MCP NVIDIA request: model={request.model_name}, method={request.method}")
        logger.info(f"MCP NVIDIA payload: {request.payload}")
        result = await nvidia_mcp_client.call(
            model_name=request.model_name,
            method=request.method,
            payload=request.payload,
            rpm=request.rpm or 60,
            fallback=request.fallback if request.fallback is not None else False,
            fallback_method=request.fallback_method
        )
        logger.info(f"MCP NVIDIA result: {result}")
        if not result.get("success"):
            raise HTTPException(status_code=400, detail=result.get("error", "unknown error"))
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"MCP NVIDIA error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/mcp/nvidia/switch")
async def mcp_nvidia_switch(request: NvidiaSwitchRequest):
    """Switch default NVIDIA model for MCP calls."""
    if not nvidia_mcp_client.switch_nvidia_model(request.model_name):
        raise HTTPException(status_code=400, detail="model not allowed")
    return {"ok": True, "default_model": request.model_name}


@app.get("/mcp/nvidia/models")
async def mcp_nvidia_models():
    return nvidia_mcp_client.list_models()


@app.post("/api/projects", response_model=ProjectResponse)
async def create_project(project: ProjectRequest, db: Session = Depends(get_db)):
    """Create a new project and save to database."""
    try:
        project_id = str(uuid.uuid4())
        workflow_id = str(uuid.uuid4())
        project_config = project.config or {}

        project_dir = project_config.get("project_dir")
        if project_dir:
            from pathlib import Path
            if not Path(project_dir).exists():
                raise HTTPException(status_code=400, detail="project_dir does not exist")

        # Create database record
        db_project = Project(
            project_id=project_id,
            workflow_id=workflow_id,
            name=project.name,
            description=project.description,
            config=project_config,
            agent_settings=project.agent_settings or {},
            status="created",
            paused=False,
            progress=0,
            tasks_completed=0,
            total_tasks=0
        )
        db.add(db_project)
        db.commit()
        db.refresh(db_project)

        # Also keep in memory for active workflow tracking
        project_data = {
            "project_id": project_id,
            "workflow_id": workflow_id,
            "name": project.name,
            "description": project.description,
            "config": project_config,
            "agent_settings": project.agent_settings or {},
            "created_at": db_project.created_at,
            "status": "created",
            "paused": False
        }
        active_workflows[workflow_id] = project_data

        logger.info(f"Created project: {project_id} with workflow: {workflow_id}")

        return ProjectResponse(
            project_id=project_id,
            name=project.name,
            description=project.description,
            status="created",
            created_at=db_project.created_at,
            workflow_id=workflow_id
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to create project: {e}", exc_info=True)
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/workflows/{workflow_id}/start")
async def start_workflow(workflow_id: str, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """Start a workflow for a project."""
    try:
        # Try to get from memory first, then from database
        project_data = active_workflows.get(workflow_id)
        if not project_data:
            project = db.query(Project).filter(Project.workflow_id == workflow_id).first()
            if not project:
                raise HTTPException(status_code=404, detail="Workflow not found")
            project_data = {
                "project_id": project.project_id,
                "workflow_id": project.workflow_id,
                "name": project.name,
                "description": project.description or "",
                "config": project.config or {},
                "agent_settings": project.agent_settings or {},
                "created_at": project.created_at,
                "status": project.status,
                "paused": project.paused
            }
            active_workflows[workflow_id] = project_data

        # Update status in memory and database
        project_data["status"] = "starting"
        project_data["paused"] = False
        project_data["started_at"] = datetime.now()
        update_project_status(db, workflow_id, status="starting", paused=False, started_at=datetime.now())

        # Start workflow in background
        background_tasks.add_task(
            execute_workflow,
            workflow_id,
            project_data["name"],
            project_data["description"],
            project_data["config"],
            project_data.get("agent_settings")
        )

        logger.info(f"Started workflow: {workflow_id}")

        return {
            "workflow_id": workflow_id,
            "project_id": project_data["project_id"],
            "status": "started",
            "message": "Workflow execution started"
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to start workflow: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/workflows/{workflow_id}/status", response_model=WorkflowStatusResponse)
async def get_workflow_status(workflow_id: str, db: Session = Depends(get_db)):
    """Get current status of a workflow."""
    try:
        # 优先检查活跃工作流的实时状态
        project_data = active_workflows.get(workflow_id)
        
        # 检查工作流是否已完成（在 workflow_results 中）
        if workflow_id in workflow_results:
            result = workflow_results[workflow_id]
            status = result.get("workflow_status", "unknown")
            if hasattr(status, "value"):
                status = status.value
            if result.get("requires_user_decision"):
                status = "blocked"
            current_agent = result.get("current_agent")
            tasks_completed = result.get("completed_tasks_count", 0)
            total_tasks = result.get("total_tasks", 0)
            progress = (tasks_completed / total_tasks * 100) if total_tasks > 0 else 0
            project_id = result.get("project_id")
        elif project_data:
            # 工作流正在执行中，使用实时数据
            status = project_data.get("status", "unknown")
            current_agent = project_data.get("current_agent")
            tasks_completed = project_data.get("tasks_completed", 0)
            total_tasks = project_data.get("total_tasks", 0)
            progress = project_data.get("progress", 0)
            project_id = project_data.get("project_id")
            if project_data.get("paused"):
                status = "paused"
        else:
            # 从数据库获取
            project = db.query(Project).filter(Project.workflow_id == workflow_id).first()
            if not project:
                raise HTTPException(status_code=404, detail="Workflow not found")
            status = project.status
            current_agent = project.current_agent
            tasks_completed = project.tasks_completed or 0
            total_tasks = project.total_tasks or 0
            progress = project.progress or 0
            project_id = project.project_id
            if project.paused:
                status = "paused"

        if not project_id:
            project = db.query(Project).filter(Project.workflow_id == workflow_id).first()
            if not project:
                raise HTTPException(status_code=404, detail="Workflow not found")
            project_id = project.project_id

        return WorkflowStatusResponse(
            workflow_id=workflow_id,
            project_id=project_id,
            status=status,
            current_agent=current_agent,
            progress=progress,
            tasks_completed=tasks_completed,
            total_tasks=total_tasks,
            last_updated=datetime.now()
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get workflow status: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/workflows/{workflow_id}/pause")
async def pause_workflow(workflow_id: str, db: Session = Depends(get_db)):
    """Pause a running workflow (cooperative)."""
    project_data = active_workflows.get(workflow_id)
    if not project_data:
        project = db.query(Project).filter(Project.workflow_id == workflow_id).first()
        if not project:
            raise HTTPException(status_code=404, detail="Workflow not found")
        project_data = {
            "project_id": project.project_id,
            "paused": project.paused,
            "status": project.status
        }
        active_workflows[workflow_id] = project_data
    project_data["paused"] = True
    project_data["status"] = "paused"
    update_project_status(db, workflow_id, paused=True, status="paused")
    return {"workflow_id": workflow_id, "status": "paused"}


@app.post("/api/workflows/{workflow_id}/resume")
async def resume_workflow(workflow_id: str, db: Session = Depends(get_db)):
    """Resume a paused workflow."""
    project_data = active_workflows.get(workflow_id)
    if not project_data:
        project = db.query(Project).filter(Project.workflow_id == workflow_id).first()
        if not project:
            raise HTTPException(status_code=404, detail="Workflow not found")
        project_data = {
            "project_id": project.project_id,
            "paused": project.paused,
            "status": project.status
        }
        active_workflows[workflow_id] = project_data
    project_data["paused"] = False
    if project_data.get("status") == "paused":
        project_data["status"] = "running"
    update_project_status(db, workflow_id, paused=False, status=project_data.get("status"))
    return {"workflow_id": workflow_id, "status": project_data.get("status")}


@app.post("/api/workflows/{workflow_id}/restart")
async def restart_workflow(workflow_id: str, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """Restart a workflow from scratch using the same project data."""
    logger.info(f"Restart requested for workflow: {workflow_id}")

    # 优先从数据库获取完整数据
    project = db.query(Project).filter(Project.workflow_id == workflow_id).first()
    if not project:
        raise HTTPException(status_code=404, detail=f"Workflow not found: {workflow_id}")

    # 构建完整的项目数据
    project_data = {
        "project_id": project.project_id,
        "name": project.name,
        "description": project.description or "",
        "config": project.config or {},
        "agent_settings": project.agent_settings or {},
        "status": project.status,
        "paused": project.paused,
    }

    # 更新内存缓存
    active_workflows[workflow_id] = project_data

    if project_data.get("status") in {"running", "starting"} and not project_data.get("paused"):
        raise HTTPException(status_code=400, detail="Workflow is running")

    project_data["status"] = "starting"
    project_data["paused"] = False
    project_data["started_at"] = datetime.now()
    workflow_results.pop(workflow_id, None)
    update_project_status(db, workflow_id, status="starting", paused=False, started_at=datetime.now(),
                          progress=0, tasks_completed=0, current_agent=None)

    background_tasks.add_task(
        execute_workflow,
        workflow_id,
        project_data["name"],
        project_data["description"],
        project_data["config"],
        project_data.get("agent_settings")
    )
    return {"workflow_id": workflow_id, "status": "started"}


@app.get("/api/workflows/{workflow_id}/results")
async def get_workflow_results(workflow_id: str, db: Session = Depends(get_db)):
    """Get results of a workflow (completed or in-progress)."""
    try:
        # 如果工作流已完成，返回完整结果
        if workflow_id in workflow_results:
            result = workflow_results[workflow_id]
        elif workflow_id in active_workflows:
            # 工作流正在执行中，构建实时状态
            project_data = active_workflows[workflow_id]
            result = {
                "project_id": project_data.get("project_id"),
                "project_name": project_data.get("name"),
                "workflow_status": project_data.get("status"),
                "current_agent": project_data.get("current_agent"),
                "total_tasks": project_data.get("total_tasks", 0),
                "completed_tasks_count": project_data.get("tasks_completed", 0),
                "progress": project_data.get("progress", 0),
                "event_log": project_data.get("event_log", []),
                "errors": project_data.get("errors", []),
                "files_created": project_data.get("files_created", []),
                "git_branch": project_data.get("git_branch"),
            }
        else:
            # 尝试从数据库获取
            project = db.query(Project).filter(Project.workflow_id == workflow_id).first()
            if not project:
                raise HTTPException(status_code=404, detail="Workflow results not found")
            result = {
                "project_id": project.project_id,
                "project_name": project.name,
                "workflow_status": project.status,
                "current_agent": project.current_agent,
                "total_tasks": project.total_tasks or 0,
                "completed_tasks_count": project.tasks_completed or 0,
                "progress": project.progress or 0,
                "event_log": [],
                "errors": [],
                "files_created": [],
            }

        # Format response
        response = {
            "workflow_id": workflow_id,
            "project_id": result.get("project_id"),
            "project_name": result.get("project_name"),
            "status": result.get("workflow_status", "unknown"),
            "start_time": result.get("start_time"),
            "end_time": result.get("end_time"),
            "total_tasks": result.get("total_tasks", 0),
            "completed_tasks": result.get("completed_tasks_count", 0),
            "success_rate": result.get("success_rate", 0),
            "files_created": result.get("files_created", []),
            "git_branch": result.get("git_branch"),
            "errors": result.get("errors", []),
            "conflicts": result.get("conflicts", []),
            "requires_user_decision": result.get("requires_user_decision", False),
            "shared_context": result.get("shared_context", {}),
            "event_log": result.get("event_log", [])
        }

        # Add agent results if available
        agent_results = []
        for agent_name in ["planner", "project_manager", "developer", "tester"]:
            agent_data = result.get(f"{agent_name}_result") or result.get(f"{agent_name}_results")
            if agent_data:
                if isinstance(agent_data, list):
                    for i, result_item in enumerate(agent_data):
                        agent_results.append({
                            "agent": agent_name,
                            "iteration": i + 1,
                            "status": result_item.get("status", "unknown"),
                            "timestamp": result_item.get("timestamp", datetime.now())
                        })
                else:
                    agent_results.append({
                        "agent": agent_name,
                        "status": agent_data.get("status", "unknown"),
                        "timestamp": agent_data.get("timestamp", datetime.now())
                    })

        response["agent_results"] = agent_results
        def _truncate(text: str, limit: int = 2000) -> str:
            if not text:
                return ""
            return text if len(text) <= limit else text[:limit] + "..."

        conversations = []
        planner = result.get("planner_result") or {}
        if planner:
            conversations.append({
                "agent": "planner",
                "task_id": result.get("project_id"),
                "trace_id": planner.get("trace_id"),
                "summary": "Generated project plan",
                "content": _truncate(planner.get("plan_text", "")),
                "prompt": _truncate(planner.get("llm_prompt", ""), 4000),
                "system": _truncate(planner.get("llm_system", ""), 2000),
                "response": _truncate(planner.get("llm_response", ""), 4000)
            })

        pm = result.get("pm_result") or {}
        if pm:
            conversations.append({
                "agent": "project_manager",
                "task_id": result.get("project_id"),
                "trace_id": pm.get("trace_id"),
                "summary": "Generated task breakdown",
                "content": _truncate(pm.get("task_text", "")),
                "prompt": _truncate(pm.get("llm_prompt", ""), 4000),
                "system": _truncate(pm.get("llm_system", ""), 2000),
                "response": _truncate(pm.get("llm_response", ""), 4000)
            })

        for dev in result.get("dev_results", []) or []:
            conversations.append({
                "agent": "developer",
                "task_id": dev.get("task_id"),
                "trace_id": dev.get("trace_id"),
                "summary": dev.get("task_description", "Task implementation"),
                "content": _truncate(
                    (dev.get("generated_code", {}) or {}).get("response_text")
                    or dev.get("explanation")
                    or ""
                ),
                "prompt": _truncate(dev.get("llm_prompt", ""), 4000),
                "system": _truncate(dev.get("llm_system", ""), 2000),
                "response": _truncate(dev.get("llm_response", ""), 4000)
            })

        for test in result.get("tester_results", []) or []:
            conversations.append({
                "agent": "tester",
                "task_id": test.get("task_id"),
                "trace_id": test.get("trace_id"),
                "summary": test.get("task_description", "Test results"),
                "content": _truncate(
                    (test.get("code_review", {}) or {}).get("review_text")
                    or ""
                ),
                "prompt": _truncate(test.get("llm_prompt", ""), 4000),
                "system": _truncate(test.get("llm_system", ""), 2000),
                "response": _truncate(test.get("llm_response", ""), 4000)
            })

        response["agent_conversations"] = conversations

        return response

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get workflow results: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/workflows/{workflow_id}/resolve")
async def resolve_conflict(workflow_id: str, payload: Dict[str, Any], background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """Resolve workflow conflicts by selecting a candidate result."""
    try:
        if workflow_id not in workflow_results:
            raise HTTPException(status_code=404, detail="Workflow results not found")

        result = workflow_results[workflow_id]
        conflicts = result.get("conflicts", [])
        if not conflicts:
            raise HTTPException(status_code=400, detail="No conflicts to resolve")

        task_id = payload.get("task_id")
        selected_index = payload.get("selected_index")
        if task_id is None or selected_index is None:
            raise HTTPException(status_code=400, detail="task_id and selected_index are required")

        # Find conflict
        conflict = next((c for c in conflicts if c.get("task_id") == task_id), None)
        if not conflict:
            raise HTTPException(status_code=404, detail="Conflict not found for task")

        candidates = conflict.get("candidates", [])
        if not isinstance(selected_index, int) or selected_index < 0 or selected_index >= len(candidates):
            raise HTTPException(status_code=400, detail="selected_index out of range")

        chosen = candidates[selected_index]
        # Replace dev_results entry for this task_id
        dev_results = result.get("dev_results", [])
        dev_results = [r for r in dev_results if r.get("task_id") != task_id]
        dev_results.append(chosen)
        result["dev_results"] = dev_results

        # Mark conflict resolved
        conflict["resolved"] = True
        conflict["selected_index"] = selected_index
        result["requires_user_decision"] = False
        result["workflow_status"] = WorkflowStatus.ITERATING
        workflow_results[workflow_id] = result

        # Update active workflow status in memory and database
        if workflow_id in active_workflows:
            active_workflows[workflow_id]["status"] = "running"
        update_project_status(db, workflow_id, status="running")

        background_tasks.add_task(continue_workflow_after_resolution, workflow_id)
        return {"ok": True, "task_id": task_id, "selected_index": selected_index}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to resolve conflict: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/workflows/{workflow_id}/agents/{agent_name}")
async def get_agent_results(workflow_id: str, agent_name: str):
    """Get detailed results for a specific agent."""
    try:
        if workflow_id not in workflow_results:
            raise HTTPException(status_code=404, detail="Workflow results not found")

        result = workflow_results[workflow_id]

        # Get agent results
        agent_data = None
        if agent_name == "planner":
            agent_data = result.get("planner_result")
        elif agent_name == "project_manager":
            agent_data = result.get("pm_result")
        elif agent_name == "developer":
            agent_data = result.get("dev_results", [])
        elif agent_name == "tester":
            agent_data = result.get("tester_results", [])
        else:
            raise HTTPException(status_code=400, detail=f"Unknown agent: {agent_name}")

        if not agent_data:
            raise HTTPException(status_code=404, detail=f"No results found for agent: {agent_name}")

        return {
            "workflow_id": workflow_id,
            "agent": agent_name,
            "results": agent_data
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get agent results: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/workflows/{workflow_id}/statistics")
async def get_workflow_statistics(workflow_id: str, db: Session = Depends(get_db)):
    """Get agent execution statistics for a workflow."""
    try:
        # Query agent executions for this workflow
        executions = db.query(AgentExecution).filter(
            AgentExecution.workflow_id == workflow_id
        ).all()

        # Aggregate statistics by agent
        stats = {}
        for agent_name in ["planner", "project_manager", "developer", "tester"]:
            agent_execs = [e for e in executions if e.agent_name == agent_name]

            completed = [e for e in agent_execs if e.status == "completed"]
            failed = [e for e in agent_execs if e.status == "failed"]

            total_duration = sum(e.duration_seconds or 0 for e in completed)
            avg_duration = total_duration / len(completed) if completed else 0

            stats[agent_name] = {
                "total_executions": len(agent_execs),
                "completed": len(completed),
                "failed": len(failed),
                "in_progress": len([e for e in agent_execs if e.status == "started"]),
                "total_duration_seconds": round(total_duration, 2),
                "average_duration_seconds": round(avg_duration, 2),
                "success_rate": round(len(completed) / len(agent_execs) * 100, 1) if agent_execs else 0
            }

        return {
            "workflow_id": workflow_id,
            "statistics": stats,
            "total_executions": len(executions)
        }

    except Exception as e:
        logger.error(f"Failed to get workflow statistics: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/workflows/{workflow_id}")
async def cancel_workflow(workflow_id: str, db: Session = Depends(get_db)):
    """Cancel a running workflow."""
    try:
        project_data = active_workflows.get(workflow_id)
        if not project_data:
            project = db.query(Project).filter(Project.workflow_id == workflow_id).first()
            if not project:
                raise HTTPException(status_code=404, detail="Workflow not found")
            project_data = {
                "project_id": project.project_id,
                "status": project.status
            }
            active_workflows[workflow_id] = project_data

        # Update status in memory and database
        project_data["status"] = "cancelled"
        project_data["cancelled_at"] = datetime.now()
        update_project_status(db, workflow_id, status="cancelled")

        logger.info(f"Cancelled workflow: {workflow_id}")

        return {
            "workflow_id": workflow_id,
            "status": "cancelled",
            "message": "Workflow cancellation requested"
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to cancel workflow: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/projects/{workflow_id}")
async def delete_project(workflow_id: str, db: Session = Depends(get_db)):
    """Delete a project and its associated data."""
    try:
        # Find project by workflow_id
        project = db.query(Project).filter(Project.workflow_id == workflow_id).first()
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")

        # Remove from memory
        active_workflows.pop(workflow_id, None)
        workflow_results.pop(workflow_id, None)

        # Delete from database
        db.delete(project)
        db.commit()

        logger.info(f"Deleted project: {workflow_id}")

        return {
            "workflow_id": workflow_id,
            "status": "deleted",
            "message": "Project deleted successfully"
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to delete project: {e}", exc_info=True)
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


# WebSocket endpoints
@app.websocket("/ws/{workflow_id}")
async def websocket_endpoint(websocket: WebSocket, workflow_id: str):
    """WebSocket endpoint for real-time workflow updates."""
    await handle_websocket(websocket, workflow_id)


@app.get("/api/workflows/{workflow_id}/ws-url")
async def get_websocket_url(workflow_id: str, db: Session = Depends(get_db)):
    """Get WebSocket URL for a workflow."""
    project_data = active_workflows.get(workflow_id)
    if not project_data:
        project = db.query(Project).filter(Project.workflow_id == workflow_id).first()
        if not project:
            raise HTTPException(status_code=404, detail="Workflow not found")

    # In production, use actual host/port from settings
    ws_url = f"ws://localhost:{settings.port}/ws/{workflow_id}"
    return {
        "workflow_id": workflow_id,
        "websocket_url": ws_url,
        "message": "Connect to this URL for real-time updates"
    }

# Background task function
async def execute_workflow(workflow_id: str, project_name: str,
                          project_description: str, config: Dict[str, Any],
                          model_config: Optional[Dict[str, int]] = None):
    """Execute workflow in background.

    Args:
        workflow_id: Workflow identifier
        project_name: Project name
        project_description: Project description
        config: Workflow configuration
        model_config: Optional model assignments for agents (e.g., {"planner": 1, "developer": 3})
    """
    db = SessionLocal()
    try:
        logger.info(f"Executing workflow {workflow_id} for project: {project_name}")

        # Notify workflow start
        try:
            await notify_workflow_start(workflow_id, project_name)
        except Exception as e:
            logger.warning(f"Failed to notify workflow start: {e}")

        # Update status in memory and database
        if workflow_id in active_workflows:
            active_workflows[workflow_id]["status"] = "running"
        update_project_status(db, workflow_id, status="running")

        # Create and run workflow with model configuration
        project_dir = None
        allow_file_ops = True
        if isinstance(config, dict):
            project_dir = config.get("project_dir")
            allow_file_ops = config.get("allow_file_ops", True)

        # If no project_dir specified, create one in the projects folder
        if not project_dir:
            from pathlib import Path
            # Use project name (sanitized) and workflow_id for unique directory
            safe_name = "".join(c if c.isalnum() or c in ('-', '_') else '_' for c in project_name)
            project_dir = str(Path(settings.git_repo_path) / f"{safe_name}_{workflow_id[:8]}")
            Path(project_dir).mkdir(parents=True, exist_ok=True)
            logger.info(f"Created project directory: {project_dir}")

        workflow = SoftwareDevelopmentWorkflow(
            workflow_id=workflow_id,
            model_config=model_config,
            project_path=project_dir,
            allow_file_ops=allow_file_ops,
            pause_checker=lambda: bool(active_workflows.get(workflow_id, {}).get("paused"))
        )
        result = await workflow.run(project_name, project_description, config)

        # Store results
        workflow_results[workflow_id] = result

        # Update active workflow status in memory and database
        if workflow_id in active_workflows:
            active_workflows[workflow_id]["status"] = "completed"
            active_workflows[workflow_id]["completed_at"] = datetime.now()

        # Calculate progress
        total_tasks = result.get("total_tasks", 0)
        completed_tasks = result.get("completed_tasks_count", 0)
        progress = (completed_tasks / total_tasks * 100) if total_tasks > 0 else 100

        update_project_status(db, workflow_id,
                              status="completed",
                              completed_at=datetime.now(),
                              progress=progress,
                              tasks_completed=completed_tasks,
                              total_tasks=total_tasks,
                              current_agent=None)

        logger.info(f"Workflow {workflow_id} completed successfully")

        # Notify via WebSocket if implemented
        await notify_workflow_completion(workflow_id, result)
        
        # 自动清理成功工作流的详细事件日志（折中方案）
        # 失败工作流的日志会被保留用于排查
        try:
            from src.models.llm_models import WorkflowEvent
            deleted_count = db.query(WorkflowEvent).filter(
                WorkflowEvent.workflow_id == workflow_id
            ).delete()
            db.commit()
            if deleted_count > 0:
                logger.info(f"Auto-cleaned {deleted_count} event logs for completed workflow {workflow_id}")
        except Exception as cleanup_error:
            logger.warning(f"Failed to auto-cleanup event logs: {cleanup_error}")

    except Exception as e:
        logger.error(f"Workflow execution failed: {e}", exc_info=True)

        # Update status in memory and database
        if workflow_id in active_workflows:
            active_workflows[workflow_id]["status"] = "failed"
            active_workflows[workflow_id]["error"] = str(e)
            active_workflows[workflow_id]["failed_at"] = datetime.now()

        update_project_status(db, workflow_id, status="failed")

        # Store error result
        error_state = {
            "workflow_id": workflow_id,
            "project_name": project_name,
            "workflow_status": "failed",
            "error": str(e),
            "timestamp": datetime.now()
        }
        workflow_results[workflow_id] = error_state

        # Notify error
        await notify_workflow_error(workflow_id, str(e))
    finally:
        db.close()


async def notify_workflow_completion(workflow_id: str, result: ProjectState):
    """Notify WebSocket clients about workflow completion."""
    try:
        await manager.broadcast_workflow_completion(workflow_id, result)
        logger.info(f"Workflow {workflow_id} completed with status: {result.get('workflow_status')}")
    except Exception as e:
        logger.error(f"Failed to notify workflow completion: {e}")


async def notify_workflow_error(workflow_id: str, error: str):
    """Notify WebSocket clients about workflow error."""
    try:
        await manager.broadcast_workflow_error(workflow_id, error)
        logger.error(f"Workflow {workflow_id} failed: {error}")
    except Exception as e:
        logger.error(f"Failed to notify workflow error: {e}")


async def continue_workflow_after_resolution(workflow_id: str):
    """Continue a workflow after manual conflict resolution."""
    try:
        if workflow_id not in workflow_results:
            return

        state = workflow_results[workflow_id]
        model_config = None
        if workflow_id in active_workflows:
            model_config = active_workflows[workflow_id].get("agent_settings")
            active_workflows[workflow_id]["status"] = "running"

        workflow = SoftwareDevelopmentWorkflow(workflow_id=workflow_id, model_config=model_config)
        result = await workflow.continue_from_state(state)
        workflow_results[workflow_id] = result

        if workflow_id in active_workflows:
            status = result.get("workflow_status")
            if hasattr(status, "value"):
                status = status.value
            active_workflows[workflow_id]["status"] = status or "completed"

        await notify_workflow_completion(workflow_id, result)
    except Exception as e:
        logger.error(f"Continue workflow failed: {e}", exc_info=True)


# ========== Workflow Event Log Management API ==========

@app.get("/api/workflows/{workflow_id}/events")
async def get_workflow_events(
    workflow_id: str,
    limit: int = 100,
    level: Optional[str] = None,
    agent: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """Get detailed event logs for a workflow."""
    try:
        from src.models.llm_models import WorkflowEvent
        
        query = db.query(WorkflowEvent).filter(WorkflowEvent.workflow_id == workflow_id)
        
        if level:
            query = query.filter(WorkflowEvent.level == level)
        if agent:
            query = query.filter(WorkflowEvent.agent == agent)
        
        events = query.order_by(WorkflowEvent.timestamp.desc()).limit(limit).all()
        
        return {
            "workflow_id": workflow_id,
            "total": len(events),
            "events": [
                {
                    "id": e.id,
                    "timestamp": e.timestamp.isoformat(),
                    "level": e.level,
                    "event": e.event,
                    "agent": e.agent,
                    "data": e.data
                }
                for e in events
            ]
        }
    except Exception as e:
        logger.error(f"Failed to get workflow events: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/workflows/{workflow_id}/events")
async def delete_workflow_events(workflow_id: str, db: Session = Depends(get_db)):
    """Delete all event logs for a specific workflow."""
    try:
        from src.models.llm_models import WorkflowEvent
        
        count = db.query(WorkflowEvent).filter(WorkflowEvent.workflow_id == workflow_id).delete()
        db.commit()
        
        return {
            "workflow_id": workflow_id,
            "deleted_count": count,
            "message": f"Deleted {count} event logs"
        }
    except Exception as e:
        logger.error(f"Failed to delete workflow events: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/events/cleanup")
async def cleanup_events(
    days: int = 7,
    keep_failed: bool = True,
    db: Session = Depends(get_db)
):
    """
    Clean up old event logs.
    
    Args:
        days: Delete events older than this many days
        keep_failed: If True, keep logs for failed workflows
    """
    try:
        from src.models.llm_models import WorkflowEvent, Project
        from datetime import datetime, timedelta
        
        cutoff_date = datetime.utcnow() - timedelta(days=days)
        
        # 获取所有超过指定天数的事件
        old_events = db.query(WorkflowEvent).filter(WorkflowEvent.timestamp < cutoff_date)
        
        if keep_failed:
            # 获取失败的工作流 ID 列表
            failed_workflows = db.query(Project.workflow_id).filter(
                Project.status.in_(["failed", "error"])
            ).all()
            failed_ids = [w[0] for w in failed_workflows]
            
            # 排除失败工作流的事件
            if failed_ids:
                old_events = old_events.filter(
                    ~WorkflowEvent.workflow_id.in_(failed_ids)
                )
        
        count = old_events.delete(synchronize_session=False)
        db.commit()
        
        return {
            "deleted_count": count,
            "older_than_days": days,
            "keep_failed": keep_failed,
            "message": f"Deleted {count} old event logs"
        }
    except Exception as e:
        logger.error(f"Failed to cleanup events: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/events/statistics")
async def get_events_statistics(db: Session = Depends(get_db)):
    """Get event log statistics."""
    try:
        from src.models.llm_models import WorkflowEvent
        from sqlalchemy import func
        
        total_count = db.query(WorkflowEvent).count()
        
        # 按工作流统计
        workflow_stats = db.query(
            WorkflowEvent.workflow_id,
            func.count(WorkflowEvent.id).label("event_count")
        ).group_by(WorkflowEvent.workflow_id).all()
        
        # 按级别统计
        level_stats = db.query(
            WorkflowEvent.level,
            func.count(WorkflowEvent.id).label("count")
        ).group_by(WorkflowEvent.level).all()
        
        # 按智能体统计
        agent_stats = db.query(
            WorkflowEvent.agent,
            func.count(WorkflowEvent.id).label("count")
        ).group_by(WorkflowEvent.agent).all()
        
        return {
            "total_events": total_count,
            "workflow_count": len(workflow_stats),
            "by_workflow": [{"workflow_id": w[0], "count": w[1]} for w in workflow_stats],
            "by_level": [{"level": l[0], "count": l[1]} for l in level_stats],
            "by_agent": [{"agent": a[0] or "unknown", "count": a[1]} for a in agent_stats]
        }
    except Exception as e:
        logger.error(f"Failed to get event statistics: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


# ========== Error Log Collection API ==========

@app.get("/api/errors")
async def get_error_logs(
    level: Optional[str] = None,
    logger: Optional[str] = None,
    keyword: Optional[str] = None,
    days: int = 7,
    limit: int = 100
):
    """
    查询错误日志
    
    Args:
        level: 过滤日志级别 (ERROR, WARNING, CRITICAL)
        logger: 过滤日志来源
        keyword: 关键词搜索
        days: 查询最近几天的日志
        limit: 返回条数限制
    """
    try:
        collector = get_error_collector()
        from datetime import datetime, timedelta
        
        start_time = datetime.now() - timedelta(days=days) if days > 0 else None
        
        errors = collector.query(
            level=level,
            logger=logger,
            start_time=start_time,
            keyword=keyword,
            limit=limit
        )
        
        return {
            "total": len(errors),
            "filters": {
                "level": level,
                "logger": logger,
                "keyword": keyword,
                "days": days
            },
            "errors": errors
        }
    except Exception as e:
        logger.error(f"Failed to get error logs: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/errors/summary")
async def get_error_summary(days: int = 7):
    """
    获取错误统计摘要
    
    Args:
        days: 统计最近几天的数据
    """
    try:
        collector = get_error_collector()
        summary = collector.get_summary(days=days)
        return summary
    except Exception as e:
        logger.error(f"Failed to get error summary: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/errors/cleanup")
async def cleanup_error_logs(days: int = 7):
    """
    清理指定天数之前的错误日志
    
    Args:
        days: 保留最近几天的日志，删除更早的
    """
    try:
        collector = get_error_collector()
        deleted_count = collector.clear_old_logs(days=days)
        return {
            "deleted_files": deleted_count,
            "retention_days": days,
            "message": f"Cleaned up logs older than {days} days"
        }
    except Exception as e:
        logger.error(f"Failed to cleanup error logs: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/errors/download")
async def download_error_logs(days: int = 7):
    """
    下载最近几天的错误日志（返回文本内容）
    
    Args:
        days: 下载最近几天的日志
    """
    try:
        import json
        collector = get_error_collector()
        from datetime import datetime, timedelta
        
        start_time = datetime.now() - timedelta(days=days)
        errors = collector.query(start_time=start_time, limit=10000)
        
        # 格式化为易读的文本
        lines = []
        lines.append("=" * 80)
        lines.append(f"Error Log Export - Generated at {datetime.now().isoformat()}")
        lines.append(f"Period: Last {days} days")
        lines.append(f"Total Errors: {len(errors)}")
        lines.append("=" * 80)
        lines.append("")
        
        for entry in errors:
            lines.append(f"[{entry.get('timestamp')}] {entry.get('level')} - {entry.get('logger', 'unknown')}")
            lines.append(f"Message: {entry.get('message', '')}")
            
            context = entry.get('context', {})
            if context:
                lines.append(f"Context: {json.dumps(context, ensure_ascii=False)}")
            
            exc = entry.get('exception')
            if exc:
                lines.append(f"Exception Type: {exc.get('type', 'Unknown')}")
                lines.append(f"Exception Message: {exc.get('message', '')}")
                if exc.get('traceback'):
                    lines.append("Traceback:")
                    for tb_line in exc.get('traceback', []):
                        lines.append(tb_line.rstrip())
            
            lines.append("-" * 80)
            lines.append("")
        
        content = "\n".join(lines)
        
        from fastapi.responses import PlainTextResponse
        return PlainTextResponse(
            content=content,
            headers={
                "Content-Disposition": f"attachment; filename=error_logs_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
            }
        )
    except Exception as e:
        logger.error(f"Failed to download error logs: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


# ========== Main Entry Point ==========

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "src.api.server:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug
    )
