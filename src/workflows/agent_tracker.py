"""Helper module for tracking agent executions."""

import logging
from datetime import datetime
from typing import Optional, Dict, Any
from src.database import SessionLocal
from src.models.llm_models import AgentExecution

logger = logging.getLogger(__name__)


class AgentExecutionTracker:
    """Track agent execution for statistics."""

    def __init__(self, workflow_id: str, agent_name: str, task_id: Optional[str] = None):
        self.workflow_id = workflow_id
        self.agent_name = agent_name
        self.task_id = task_id
        self.execution_id = None
        self.start_time = None

    async def start(self):
        """Record agent execution start."""
        if not self.workflow_id:
            return

        self.start_time = datetime.now()
        db = SessionLocal()
        try:
            execution = AgentExecution(
                workflow_id=self.workflow_id,
                agent_name=self.agent_name,
                status="started",
                task_id=self.task_id,
                started_at=self.start_time
            )
            db.add(execution)
            db.commit()
            self.execution_id = execution.id
            logger.info(f"Started tracking {self.agent_name} execution: {self.execution_id}")
        except Exception as e:
            logger.warning(f"Failed to record agent execution start: {e}")
        finally:
            db.close()

    async def complete(self, result_summary: Optional[Dict[str, Any]] = None):
        """Record agent execution completion."""
        if not self.workflow_id or not self.execution_id:
            return

        db = SessionLocal()
        try:
            execution = db.query(AgentExecution).filter(AgentExecution.id == self.execution_id).first()
            if execution:
                execution.status = "completed"
                execution.completed_at = datetime.now()
                if self.start_time:
                    execution.duration_seconds = (datetime.now() - self.start_time).total_seconds()
                execution.result_summary = result_summary or {}
                db.commit()
                logger.info(f"Completed tracking {self.agent_name} execution: {self.execution_id}")
        except Exception as e:
            logger.warning(f"Failed to record agent execution completion: {e}")
        finally:
            db.close()

    async def fail(self, error_message: str):
        """Record agent execution failure."""
        if not self.workflow_id or not self.execution_id:
            return

        db = SessionLocal()
        try:
            execution = db.query(AgentExecution).filter(AgentExecution.id == self.execution_id).first()
            if execution:
                execution.status = "failed"
                execution.completed_at = datetime.now()
                if self.start_time:
                    execution.duration_seconds = (datetime.now() - self.start_time).total_seconds()
                execution.error_message = error_message
                db.commit()
                logger.info(f"Failed tracking {self.agent_name} execution: {self.execution_id}")
        except Exception as e:
            logger.warning(f"Failed to record agent execution failure: {e}")
        finally:
            db.close()
