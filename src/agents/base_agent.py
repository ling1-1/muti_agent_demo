from abc import ABC, abstractmethod
from typing import Any, Dict, Optional
import logging
from config.settings import settings
from config.prompts import *
from src.tools.llm_client import BaseLLMClient, LLMClientFactory

logger = logging.getLogger(__name__)


class BaseAgent(ABC):
    """Base class for all agents."""

    def __init__(self, name: str, description: str, llm_client: Optional[BaseLLMClient] = None):
        self.name = name
        self.description = description
        self.logger = logging.getLogger(f"agent.{name}")
        self.llm_client = llm_client  # Optional: can be set later

    @abstractmethod
    async def execute(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """Execute the agent's main task.

        Args:
            input_data: Input data for the agent

        Returns:
            Dictionary with execution results
        """
        pass

    def log_start(self, task_id: str):
        """Log agent execution start."""
        self.logger.info(f"Starting execution for task {task_id}")

    def log_complete(self, task_id: str, result: Dict[str, Any]):
        """Log agent execution completion."""
        self.logger.info(f"Completed execution for task {task_id}. Result: {result.get('status', 'unknown')}")

    def log_error(self, task_id: str, error: Exception):
        """Log agent execution error."""
        self.logger.error(f"Error in execution for task {task_id}: {error}", exc_info=True)

    async def run(self, task_id: str, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """Run agent with logging and error handling.

        Args:
            task_id: Unique task identifier
            input_data: Input data for the agent

        Returns:
            Execution results
        """
        self.log_start(task_id)

        try:
            result = await self.execute(input_data)
            result["agent"] = self.name
            result["task_id"] = task_id
            result["status"] = "completed"

            self.log_complete(task_id, result)
            return result

        except Exception as e:
            self.log_error(task_id, e)
            return {
                "agent": self.name,
                "task_id": task_id,
                "status": "failed",
                "error": str(e),
                "error_type": type(e).__name__
            }