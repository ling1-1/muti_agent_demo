"""Database models for LLM configuration and management."""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Boolean, Text, JSON, ForeignKey, Float
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship

Base = declarative_base()


class LLMProvider(Base):
    """LLM service provider (OpenAI, Anthropic, Google, etc.)"""
    __tablename__ = "llm_providers"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False, unique=True)  # e.g., "OpenAI", "Anthropic"
    provider_type = Column(String(50), nullable=False)  # "openai", "anthropic", "google", "azure", "local"
    base_url = Column(String(500), nullable=True)  # API base URL
    api_key = Column(Text, nullable=True)  # Encrypted API key
    config = Column(JSON, nullable=True)  # Additional configuration
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    models = relationship("LLMModel", back_populates="provider", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<LLMProvider(name='{self.name}', type='{self.provider_type}')>"


class LLMModel(Base):
    """Specific LLM model configuration."""
    __tablename__ = "llm_models"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)  # e.g., "gpt-4-turbo", "claude-3-5-sonnet"
    model_id = Column(String(200), nullable=False)  # API model identifier
    provider_id = Column(Integer, ForeignKey("llm_providers.id", ondelete="CASCADE"), nullable=False)
    description = Column(Text, nullable=True)
    context_length = Column(Integer, nullable=True)  # Max tokens
    max_tokens = Column(Integer, default=4096)  # Default max tokens
    temperature = Column(Float, default=0.7)
    cost_per_token = Column(Float, nullable=True)  # Cost per 1K tokens
    is_active = Column(Boolean, default=True)
    capabilities = Column(JSON, nullable=True)  # {"coding": true, "planning": true, ...}
    config = Column(JSON, nullable=True)  # Model-specific configuration
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    provider = relationship("LLMProvider", back_populates="models")
    agent_assignments = relationship("AgentModelAssignment", back_populates="model")

    def __repr__(self):
        return f"<LLMModel(name='{self.name}', model_id='{self.model_id}')>"


class Project(Base):
    """Project for workflow execution."""
    __tablename__ = "projects"

    id = Column(Integer, primary_key=True, autoincrement=True)
    project_id = Column(String(100), nullable=False, unique=True)  # UUID
    workflow_id = Column(String(100), nullable=False, unique=True)  # UUID
    name = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    config = Column(JSON, nullable=True)  # Project configuration
    agent_settings = Column(JSON, nullable=True)  # Model assignments per agent
    status = Column(String(50), default="created")  # created, starting, running, paused, completed, failed
    paused = Column(Boolean, default=False)
    progress = Column(Float, default=0)
    tasks_completed = Column(Integer, default=0)
    total_tasks = Column(Integer, default=0)
    current_agent = Column(String(50), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)

    def __repr__(self):
        return f"<Project(name='{self.name}', status='{self.status}')>"


class AgentModelAssignment(Base):
    """Assignment of models to agent roles."""
    __tablename__ = "agent_model_assignments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    agent_role = Column(String(50), nullable=False)  # "planner", "developer", "tester", "project_manager"
    model_id = Column(Integer, ForeignKey("llm_models.id", ondelete="CASCADE"), nullable=False)
    workflow_id = Column(String(100), nullable=True)  # Optional: specific workflow assignment
    is_default = Column(Boolean, default=False)  # Is this the default for this role?
    config = Column(JSON, nullable=True)  # Role-specific configuration (temperature, etc.)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    model = relationship("LLMModel", back_populates="agent_assignments")

    # Unique constraint: one default per agent role (when workflow_id is NULL)
    __table_args__ = (
        # Unique constraint for default models per role (global defaults)
        # Allow multiple assignments for same role with different workflow_id
    )

    def __repr__(self):
        return f"<AgentModelAssignment(role='{self.agent_role}', model_id={self.model_id})>"


class AgentExecution(Base):
    """Track agent execution history for statistics."""
    __tablename__ = "agent_executions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    workflow_id = Column(String(100), nullable=False)
    agent_name = Column(String(50), nullable=False)  # "planner", "developer", "tester", "project_manager"
    status = Column(String(50), nullable=False)  # "started", "completed", "failed"
    task_id = Column(String(100), nullable=True)  # Optional task identifier
    started_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)
    duration_seconds = Column(Float, nullable=True)
    result_summary = Column(JSON, nullable=True)  # Summary of execution results
    error_message = Column(Text, nullable=True)

    def __repr__(self):
        return f"<AgentExecution(agent='{self.agent_name}', status='{self.status}')>"


class WorkflowEvent(Base):
    """Store detailed workflow event logs."""
    __tablename__ = "workflow_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    workflow_id = Column(String(100), nullable=False, index=True)
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)
    level = Column(String(20), nullable=False)  # "info", "error", "warning", "debug"
    event = Column(String(100), nullable=False)  # "planner_start", "task_completed", etc.
    data = Column(JSON, nullable=True)  # Detailed event data (task_id, trace_id, etc.)
    agent = Column(String(50), nullable=True)  # Agent name if applicable

    def __repr__(self):
        return f"<WorkflowEvent(workflow='{self.workflow_id}', event='{self.event}', level='{self.level}')>"