"""API endpoints for LLM model management."""

import logging
from typing import List, Optional, Dict, Any
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from src.database import get_db
from src.models.llm_models import LLMProvider, LLMModel, AgentModelAssignment
from src.tools.llm_client import LLMClientFactory

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/models", tags=["models"])

def _parse_bool(value: Optional[str], default: bool = True) -> bool:
    if value is None:
        return default
    return str(value).strip().lower() not in {"0", "false", "no", "off"}


def _models_probe_url(base_url: str) -> str:
    base = base_url.rstrip("/")
    if base.endswith("/v1"):
        return f"{base}/models"
    return f"{base}/v1/models"


# Pydantic models for requests/responses
class ProviderCreate(BaseModel):
    name: str
    provider_type: str
    base_url: Optional[str] = None
    api_key: Optional[str] = None
    config: Optional[Dict[str, Any]] = None
    is_active: bool = True


class ProviderResponse(ProviderCreate):
    id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ProviderUpdate(BaseModel):
    name: Optional[str] = None
    provider_type: Optional[str] = None
    base_url: Optional[str] = None
    api_key: Optional[str] = None
    config: Optional[Dict[str, Any]] = None
    is_active: Optional[bool] = None


class ProviderTestResponse(BaseModel):
    ok: bool
    status_code: Optional[int] = None
    url: Optional[str] = None
    detail: Optional[str] = None


class ProxyConfig(BaseModel):
    enabled: bool = True
    http_proxy: Optional[str] = None
    https_proxy: Optional[str] = None


class ProxyTestResponse(BaseModel):
    ok: bool
    status_code: Optional[int] = None
    url: Optional[str] = None
    detail: Optional[str] = None


class ImportModelsRequest(BaseModel):
    selected_models: Optional[List[str]] = None  # List of model IDs to import, None means import all


class ImportModelsResponse(BaseModel):
    created: int
    skipped: int
    available_models: Optional[List[Dict[str, Any]]] = None  # For preview mode


class ModelCreate(BaseModel):
    name: str
    model_id: str
    provider_id: int
    description: Optional[str] = None
    context_length: Optional[int] = None
    max_tokens: int = 4096
    temperature: float = 0.7
    cost_per_token: Optional[float] = None
    is_active: bool = True
    capabilities: Optional[Dict[str, bool]] = None
    config: Optional[Dict[str, Any]] = None


class ModelUpdate(BaseModel):
    name: Optional[str] = None
    model_id: Optional[str] = None
    provider_id: Optional[int] = None
    description: Optional[str] = None
    context_length: Optional[int] = None
    max_tokens: Optional[int] = None
    temperature: Optional[float] = None
    cost_per_token: Optional[float] = None
    is_active: Optional[bool] = None
    capabilities: Optional[Dict[str, bool]] = None
    config: Optional[Dict[str, Any]] = None


class ModelResponse(ModelCreate):
    id: int
    created_at: datetime
    updated_at: datetime
    provider_name: Optional[str] = None

    class Config:
        from_attributes = True


class AgentAssignmentCreate(BaseModel):
    agent_role: str
    model_id: int
    workflow_id: Optional[str] = None
    is_default: bool = False
    config: Optional[Dict[str, Any]] = None


class AgentAssignmentResponse(AgentAssignmentCreate):
    id: int
    created_at: datetime
    updated_at: datetime
    model_name: Optional[str] = None
    model_id_str: Optional[str] = None

    class Config:
        from_attributes = True


class AvailableModel(BaseModel):
    id: int
    name: str
    model_id: str
    provider_name: str
    provider_type: str
    description: Optional[str] = None
    capabilities: Optional[Dict[str, bool]] = None


class ModelTestRequest(BaseModel):
    prompt: str = Field(..., min_length=1)
    system: Optional[str] = None
    max_tokens: Optional[int] = None
    temperature: Optional[float] = None


# Provider endpoints
@router.get("/providers", response_model=List[ProviderResponse])
async def list_providers(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """List all LLM providers."""
    providers = db.query(LLMProvider).offset(skip).limit(limit).all()
    return providers


@router.post("/providers", response_model=ProviderResponse, status_code=status.HTTP_201_CREATED)
async def create_provider(
    provider: ProviderCreate,
    db: Session = Depends(get_db)
):
    """Create a new LLM provider."""
    # Check if provider already exists
    existing = db.query(LLMProvider).filter(LLMProvider.name == provider.name).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Provider with name '{provider.name}' already exists"
        )

    db_provider = LLMProvider(**provider.dict())
    db.add(db_provider)
    db.commit()
    db.refresh(db_provider)
    return db_provider


@router.get("/providers/{provider_id}", response_model=ProviderResponse)
async def get_provider(provider_id: int, db: Session = Depends(get_db)):
    """Get a specific provider."""
    provider = db.query(LLMProvider).filter(LLMProvider.id == provider_id).first()
    if not provider:
        raise HTTPException(status_code=404, detail="Provider not found")
    return provider


@router.put("/providers/{provider_id}", response_model=ProviderResponse)
async def update_provider(
    provider_id: int,
    provider: ProviderUpdate,
    db: Session = Depends(get_db)
):
    """Update a provider."""
    db_provider = db.query(LLMProvider).filter(LLMProvider.id == provider_id).first()
    if not db_provider:
        raise HTTPException(status_code=404, detail="Provider not found")

    update_data = provider.dict(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_provider, key, value)

    db.commit()
    db.refresh(db_provider)
    return db_provider


@router.get("/proxy", response_model=ProxyConfig)
async def get_proxy_config():
    """Get proxy configuration for outbound requests."""
    import os

    enabled = _parse_bool(os.getenv("PROXY_ENABLED"), default=True)
    http_proxy = os.getenv("HTTP_PROXY") or os.getenv("http_proxy")
    https_proxy = os.getenv("HTTPS_PROXY") or os.getenv("https_proxy")
    return ProxyConfig(enabled=enabled, http_proxy=http_proxy, https_proxy=https_proxy)


@router.post("/proxy", response_model=ProxyConfig)
async def set_proxy_config(config: ProxyConfig):
    """Set proxy configuration for outbound requests."""
    import os

    os.environ["PROXY_ENABLED"] = "1" if config.enabled else "0"
    if config.http_proxy:
        os.environ["HTTP_PROXY"] = config.http_proxy
        os.environ["http_proxy"] = config.http_proxy
    else:
        os.environ.pop("HTTP_PROXY", None)
        os.environ.pop("http_proxy", None)
    if config.https_proxy:
        os.environ["HTTPS_PROXY"] = config.https_proxy
        os.environ["https_proxy"] = config.https_proxy
    else:
        os.environ.pop("HTTPS_PROXY", None)
        os.environ.pop("https_proxy", None)

    return await get_proxy_config()


@router.post("/proxy/test", response_model=ProxyTestResponse)
async def test_proxy(url: Optional[str] = None):
    """Test proxy connectivity by requesting a known URL."""
    import os
    import httpx

    test_url = url or "https://integrate.api.nvidia.com/v1/models"

    trust_env = _parse_bool(os.getenv("PROXY_ENABLED"), default=True)

    try:
        async with httpx.AsyncClient(timeout=10.0, trust_env=trust_env) as client:
            resp = await client.get(test_url)
        return ProxyTestResponse(
            ok=resp.status_code < 500,
            status_code=resp.status_code,
            url=test_url,
            detail=resp.text[:500] if resp.text else None
        )
    except Exception as e:
        return ProxyTestResponse(
            ok=False,
            status_code=None,
            url=test_url,
            detail=str(e)
        )


@router.post("/providers/{provider_id}/test", response_model=ProviderTestResponse)
async def test_provider(
    provider_id: int,
    db: Session = Depends(get_db)
):
    """Test provider connectivity by pinging base URL and common endpoints."""
    db_provider = db.query(LLMProvider).filter(LLMProvider.id == provider_id).first()
    if not db_provider:
        raise HTTPException(status_code=404, detail="Provider not found")

    if not db_provider.base_url:
        return ProviderTestResponse(
            ok=False,
            status_code=None,
            url=None,
            detail="Base URL is empty"
        )

    import httpx
    import os

    base_url = db_provider.base_url.rstrip("/")
    headers: Dict[str, str] = {}
    if db_provider.provider_type == "anthropic" and db_provider.api_key:
        headers["x-api-key"] = db_provider.api_key
        headers["anthropic-version"] = "2023-06-01"
    elif db_provider.api_key:
        headers["Authorization"] = f"Bearer {db_provider.api_key}"

    models_url = _models_probe_url(base_url)
    candidates = [models_url, base_url]

    last_error = None
    trust_env = _parse_bool(os.getenv("PROXY_ENABLED"), default=True)

    for url in candidates:
        try:
            async with httpx.AsyncClient(timeout=10.0, trust_env=trust_env) as client:
                resp = await client.get(url, headers=headers)
            ok = resp.status_code < 500
            # 404 for a probe endpoint should not mark provider as hard-fail
            if resp.status_code == 404:
                ok = True
            return ProviderTestResponse(
                ok=ok,
                status_code=resp.status_code,
                url=url,
                detail=resp.text[:500] if resp.text else None
            )
        except Exception as e:
            last_error = str(e)

    return ProviderTestResponse(
        ok=False,
        status_code=None,
        url=base_url,
        detail=last_error or "Unknown error"
    )


@router.post("/providers/{provider_id}/import-models", response_model=ImportModelsResponse)
async def import_provider_models(
    provider_id: int,
    request: Optional[ImportModelsRequest] = None,
    preview: bool = False,
    db: Session = Depends(get_db)
):
    """Import models from provider /v1/models endpoint.

    Args:
        provider_id: Provider ID
        request: Optional request body with selected_models list
        preview: If True, return available models without importing
        db: Database session
    """
    import httpx
    import os

    provider = db.query(LLMProvider).filter(LLMProvider.id == provider_id).first()
    if not provider:
        raise HTTPException(status_code=404, detail="Provider not found")
    if not provider.base_url:
        raise HTTPException(status_code=400, detail="Provider base_url is empty")

    headers: Dict[str, str] = {}
    if provider.provider_type == "anthropic" and provider.api_key:
        headers["x-api-key"] = provider.api_key
        headers["anthropic-version"] = "2023-06-01"
    elif provider.api_key:
        headers["Authorization"] = f"Bearer {provider.api_key}"

    models_url = _models_probe_url(provider.base_url)
    trust_env = _parse_bool(os.getenv("PROXY_ENABLED"), default=True)

    try:
        async with httpx.AsyncClient(timeout=20.0, trust_env=trust_env) as client:
            resp = await client.get(models_url, headers=headers)
            resp.raise_for_status()
            payload = resp.json()
    except httpx.HTTPStatusError as e:
        raise HTTPException(status_code=e.response.status_code, detail=f"Provider API error: {e.response.text[:200]}")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to fetch models: {str(e)}")

    data = payload.get("data", [])

    # Preview mode: return available models for selection
    if preview:
        available = []
        for item in data:
            model_id = item.get("id")
            if not model_id:
                continue
            exists = db.query(LLMModel).filter(LLMModel.model_id == model_id).first()
            available.append({
                "id": model_id,
                "name": item.get("name", model_id),
                "owned_by": item.get("owned_by"),
                "created": item.get("created"),
                "already_imported": exists is not None
            })
        return ImportModelsResponse(created=0, skipped=0, available_models=available)

    # Import mode
    selected_models = request.selected_models if request else None
    created = 0
    skipped = 0

    for item in data:
        model_id = item.get("id")
        if not model_id:
            continue

        # If selected_models is specified, only import those
        if selected_models is not None and model_id not in selected_models:
            continue

        exists = db.query(LLMModel).filter(LLMModel.model_id == model_id).first()
        if exists:
            skipped += 1
            continue

        name = item.get("name", model_id)
        db_model = LLMModel(
            name=name,
            model_id=model_id,
            provider_id=provider.id,
            description=f"Imported from {provider.name}",
            is_active=True
        )
        db.add(db_model)
        created += 1

    try:
        db.commit()
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")

    return ImportModelsResponse(created=created, skipped=skipped)


# Model endpoints
@router.get("/models", response_model=List[ModelResponse])
async def list_models(
    skip: int = 0,
    limit: int = 100,
    active_only: bool = True,
    db: Session = Depends(get_db)
):
    """List all LLM models."""
    query = db.query(LLMModel)
    if active_only:
        query = query.filter(LLMModel.is_active == True)

    models = query.offset(skip).limit(limit).all()

    # Add provider name to response
    result = []
    for model in models:
        model_dict = {c.name: getattr(model, c.name) for c in model.__table__.columns}
        model_dict["provider_name"] = model.provider.name if model.provider else None
        result.append(model_dict)

    return result


@router.post("/models", response_model=ModelResponse, status_code=status.HTTP_201_CREATED)
async def create_model(model: ModelCreate, db: Session = Depends(get_db)):
    """Create a new LLM model."""
    # Check if provider exists
    provider = db.query(LLMProvider).filter(LLMProvider.id == model.provider_id).first()
    if not provider:
        raise HTTPException(status_code=404, detail="Provider not found")

    # Check if model already exists
    existing = db.query(LLMModel).filter(
        (LLMModel.name == model.name) | (LLMModel.model_id == model.model_id)
    ).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Model with name '{model.name}' or ID '{model.model_id}' already exists"
        )

    model_data = model.dict()
    if model_data.get("capabilities") == {}:
        model_data["capabilities"] = None
    db_model = LLMModel(**model_data)
    db.add(db_model)
    db.commit()
    db.refresh(db_model)

    # Add provider name to response
    model_dict = {c.name: getattr(db_model, c.name) for c in db_model.__table__.columns}
    model_dict["provider_name"] = provider.name
    return model_dict


@router.put("/models/{model_id}", response_model=ModelResponse)
async def update_model(
    model_id: int,
    model: ModelUpdate,
    db: Session = Depends(get_db)
):
    """Update an existing LLM model."""
    db_model = db.query(LLMModel).filter(LLMModel.id == model_id).first()
    if not db_model:
        raise HTTPException(status_code=404, detail="Model not found")

    update_data = model.dict(exclude_unset=True)
    if update_data.get("capabilities") == {}:
        update_data["capabilities"] = None
    # If provider_id is updated, ensure provider exists
    if "provider_id" in update_data:
        provider = db.query(LLMProvider).filter(LLMProvider.id == update_data["provider_id"]).first()
        if not provider:
            raise HTTPException(status_code=404, detail="Provider not found")

    for key, value in update_data.items():
        setattr(db_model, key, value)

    db.commit()
    db.refresh(db_model)

    model_dict = {c.name: getattr(db_model, c.name) for c in db_model.__table__.columns}
    model_dict["provider_name"] = db_model.provider.name if db_model.provider else None
    return model_dict


@router.post("/models/{model_id}/test")
async def test_model(
    model_id: int,
    request: ModelTestRequest,
    db: Session = Depends(get_db)
):
    """Test a model by sending a simple prompt."""
    db_model = db.query(LLMModel).filter(LLMModel.id == model_id).first()
    if not db_model:
        raise HTTPException(status_code=404, detail="Model not found")

    provider = db.query(LLMProvider).filter(LLMProvider.id == db_model.provider_id).first()
    if not provider:
        raise HTTPException(status_code=404, detail="Provider not found")

    try:
        logger.info(f"Testing model {db_model.name} (ID: {model_id}) from provider {provider.name}")
        logger.info(f"Provider type: {provider.provider_type}, base_url: {provider.base_url}")

        client = LLMClientFactory.create_from_db_model(db_model, provider)
        result = await client.create_message(
            messages=[{"role": "user", "content": request.prompt}],
            system=request.system,
            max_tokens=request.max_tokens or db_model.max_tokens,
            temperature=request.temperature if request.temperature is not None else db_model.temperature
        )

        logger.info(f"Model test successful, response length: {len(result.get('content', ''))}")

        # Return JSON response directly
        return {
            "success": True,
            "model_id": db_model.id,
            "model_name": db_model.name,
            "provider_name": provider.name,
            "response": result.get("content"),
            "usage": result.get("usage"),
            "prompt": request.prompt
        }

    except Exception as e:
        logger.error(f"Model test failed: {e}", exc_info=True)
        # Return error as JSON instead of raising HTTPException
        return {
            "success": False,
            "model_id": db_model.id,
            "model_name": db_model.name,
            "provider_name": provider.name,
            "error": str(e),
            "error_type": type(e).__name__
        }


@router.get("/models/available", response_model=List[AvailableModel])
async def get_available_models(
    agent_role: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """Get available models, optionally filtered by agent role capabilities."""
    query = db.query(LLMModel).join(LLMProvider).filter(LLMModel.is_active == True)

    models = query.all()

    result = []
    for model in models:
        capabilities = model.capabilities
        if isinstance(capabilities, dict) and not capabilities:
            capabilities = None
        result.append(AvailableModel(
            id=model.id,
            name=model.name,
            model_id=model.model_id,
            provider_name=model.provider.name,
            provider_type=model.provider.provider_type,
            description=model.description,
            capabilities=capabilities
        ))

    # Filter by capabilities if agent_role specified
    if agent_role:
        result = [m for m in result if m.capabilities and m.capabilities.get(agent_role, False)]

    return result


# Agent assignment endpoints
@router.get("/agents/{agent_role}/model", response_model=Optional[AgentAssignmentResponse])
async def get_agent_model(
    agent_role: str,
    workflow_id: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """Get the model assigned to an agent role."""
    query = db.query(AgentModelAssignment).filter(
        AgentModelAssignment.agent_role == agent_role
    )

    # Try to find workflow-specific assignment first
    if workflow_id:
        assignment = query.filter(
            AgentModelAssignment.workflow_id == workflow_id
        ).first()
        if assignment:
            return _enrich_assignment_response(assignment, db)

    # Fall back to default assignment
    assignment = query.filter(
        AgentModelAssignment.is_default == True,
        AgentModelAssignment.workflow_id.is_(None)
    ).first()

    if not assignment:
        return None

    return _enrich_assignment_response(assignment, db)


@router.post("/agents/{agent_role}/model", response_model=AgentAssignmentResponse)
async def set_agent_model(
    agent_role: str,
    assignment: AgentAssignmentCreate,
    db: Session = Depends(get_db)
):
    """Assign a model to an agent role."""
    # Verify model exists
    model = db.query(LLMModel).filter(LLMModel.id == assignment.model_id).first()
    if not model:
        raise HTTPException(status_code=404, detail="Model not found")

    # Check if assignment already exists
    existing_query = db.query(AgentModelAssignment).filter(
        AgentModelAssignment.agent_role == agent_role
    )

    if assignment.workflow_id:
        existing_query = existing_query.filter(
            AgentModelAssignment.workflow_id == assignment.workflow_id
        )
    else:
        existing_query = existing_query.filter(
            AgentModelAssignment.workflow_id.is_(None)
        )

    existing = existing_query.first()

    if existing:
        # Update existing assignment
        for key, value in assignment.dict().items():
            setattr(existing, key, value)
    else:
        # Create new assignment
        assignment_data = assignment.dict()
        assignment_data["agent_role"] = agent_role
        existing = AgentModelAssignment(**assignment_data)
        db.add(existing)

    db.commit()
    db.refresh(existing)

    return _enrich_assignment_response(existing, db)


@router.get("/agents/defaults", response_model=Dict[str, Optional[AgentAssignmentResponse]])
async def get_default_assignments(db: Session = Depends(get_db)):
    """Get default model assignments for all agent roles."""
    roles = ["planner", "project_manager", "developer", "tester"]
    result = {}

    for role in roles:
        assignment = db.query(AgentModelAssignment).filter(
            AgentModelAssignment.agent_role == role,
            AgentModelAssignment.is_default == True,
            AgentModelAssignment.workflow_id.is_(None)
        ).first()

        if assignment:
            result[role] = _enrich_assignment_response(assignment, db)
        else:
            result[role] = None

    return result


# Helper function
def _enrich_assignment_response(assignment: AgentModelAssignment, db: Session) -> Dict[str, Any]:
    """Enrich assignment response with model details."""
    model = db.query(LLMModel).filter(LLMModel.id == assignment.model_id).first()
    if not model:
        raise HTTPException(status_code=404, detail="Model not found")

    assignment_dict = {c.name: getattr(assignment, c.name) for c in assignment.__table__.columns}
    assignment_dict["model_name"] = model.name
    assignment_dict["model_id_str"] = model.model_id
    return assignment_dict
