"""Service for managing agent model assignments."""

from typing import Dict, Any, Optional
from sqlalchemy.orm import Session
from src.models.llm_models import LLMProvider, LLMModel, AgentModelAssignment
from src.tools.llm_client import LLMClientFactory, BaseLLMClient
import logging

logger = logging.getLogger(__name__)


class AgentModelService:
    """Service for managing agent model assignments."""

    def __init__(self, db: Session):
        self.db = db

    def get_agent_model(self, agent_role: str, workflow_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Get the model assigned to an agent role.

        Args:
            agent_role: Agent role (planner, developer, tester, project_manager)
            workflow_id: Optional workflow ID for workflow-specific assignments

        Returns:
            Dictionary with model and provider information, or None if not found
        """
        # Try workflow-specific assignment first
        if workflow_id:
            assignment = self.db.query(AgentModelAssignment).filter(
                AgentModelAssignment.agent_role == agent_role,
                AgentModelAssignment.workflow_id == workflow_id
            ).first()
            if assignment:
                return self._get_model_info(assignment.model_id, assignment.config)

        # Fall back to default assignment
        assignment = self.db.query(AgentModelAssignment).filter(
            AgentModelAssignment.agent_role == agent_role,
            AgentModelAssignment.is_default == True,
            AgentModelAssignment.workflow_id.is_(None)
        ).first()

        if assignment:
            return self._get_model_info(assignment.model_id, assignment.config)

        return None

    def _get_model_info(
        self,
        model_id: int,
        assignment_config: Optional[Dict[str, Any]] = None
    ) -> Optional[Dict[str, Any]]:
        """Get model and provider information.

        Args:
            model_id: Model ID

        Returns:
            Dictionary with model and provider information
        """
        import os

        model = self.db.query(LLMModel).filter(LLMModel.id == model_id).first()
        if not model:
            return None

        provider = self.db.query(LLMProvider).filter(LLMProvider.id == model.provider_id).first()
        if not provider:
            return None

        merged_config: Dict[str, Any] = {}
        if isinstance(model.config, dict):
            merged_config.update(model.config)
        if isinstance(assignment_config, dict):
            merged_config.update(assignment_config)

        # Fall back to environment variables if database values are missing
        api_key = provider.api_key
        base_url = provider.base_url

        # For Anthropic provider, check environment variables
        if provider.provider_type == "anthropic":
            if not api_key or api_key == "your-api-key-here":
                api_key = os.getenv("ANTHROPIC_API_KEY")
                logger.info("Using ANTHROPIC_API_KEY from environment")
            if not base_url:
                base_url = os.getenv("ANTHROPIC_BASE_URL")
                if base_url:
                    logger.info(f"Using ANTHROPIC_BASE_URL from environment: {base_url}")

        # For OpenAI provider
        elif provider.provider_type == "openai":
            if not api_key or api_key == "your-api-key-here":
                api_key = os.getenv("OPENAI_API_KEY")
            if not base_url:
                base_url = os.getenv("OPENAI_BASE_URL")

        # Ensure max_tokens/temperature are available to the client config
        if model.max_tokens and "max_tokens" not in merged_config:
            merged_config["max_tokens"] = model.max_tokens
        if model.temperature is not None and "temperature" not in merged_config:
            merged_config["temperature"] = model.temperature
        # Gemini uses max_output_tokens
        if provider.provider_type == "google" and "max_output_tokens" not in merged_config and model.max_tokens:
            merged_config["max_output_tokens"] = model.max_tokens

        return {
            "model_id": model.model_id,
            "model_name": model.name,
            "provider_type": provider.provider_type,
            "provider_name": provider.name,
            "api_key": api_key,
            "base_url": base_url,
            "config": merged_config,
            "max_tokens": model.max_tokens,
            "temperature": model.temperature
        }

    def create_llm_client(self, agent_role: str, workflow_id: Optional[str] = None) -> Optional[BaseLLMClient]:
        """Create an LLM client for an agent role.

        Args:
            agent_role: Agent role
            workflow_id: Optional workflow ID

        Returns:
            Configured LLM client, or None if no assignment found
        """
        model_info = self.get_agent_model(agent_role, workflow_id)
        if not model_info:
            logger.warning(f"No model assignment found for agent role: {agent_role}")
            return None

        try:
            # Check if model should use MCP (NVIDIA API)
            config = model_info.get("config") or {}
            model_id = model_info.get("model_id", "")

            # Auto-detect NVIDIA models by model_id pattern or config
            # NVIDIA models have format like: "moonshotai/kimi-k2.5", "deepseek-ai/deepseek-v3.2"
            is_nvidia_model = (
                config.get("use_mcp") or
                "/" in model_id  # NVIDIA model IDs contain "/"
            )

            if is_nvidia_model:
                from src.tools.llm_client import NvidiaMcpClient
                logger.info(f"Using MCP/NVIDIA client for {agent_role}: {model_id}")
                return NvidiaMcpClient(model_id, config=config)

            client = LLMClientFactory.create_client(
                provider_type=model_info["provider_type"],
                model_id=model_info["model_id"],
                api_key=model_info["api_key"],
                base_url=model_info["base_url"],
                config=model_info["config"]
            )
            logger.info(f"Created LLM client for {agent_role}: {model_info['model_name']} ({model_info['provider_name']})")
            return client
        except Exception as e:
            logger.error(f"Failed to create LLM client for {agent_role}: {e}", exc_info=True)
            return None

    def get_all_assignments(self, workflow_id: Optional[str] = None) -> Dict[str, Dict[str, Any]]:
        """Get all agent model assignments.

        Args:
            workflow_id: Optional workflow ID

        Returns:
            Dictionary mapping agent roles to model information
        """
        roles = ["planner", "project_manager", "developer", "tester"]
        assignments = {}

        for role in roles:
            model_info = self.get_agent_model(role, workflow_id)
            if model_info:
                assignments[role] = model_info

        return assignments

    def set_workflow_assignment(
        self,
        workflow_id: str,
        agent_role: str,
        model_id: int,
        config: Optional[Dict[str, Any]] = None
    ) -> bool:
        """Set a workflow-specific model assignment.

        Args:
            workflow_id: Workflow ID
            agent_role: Agent role
            model_id: Model ID
            config: Optional configuration override

        Returns:
            True if successful, False otherwise
        """
        try:
            # Check if assignment exists
            existing = self.db.query(AgentModelAssignment).filter(
                AgentModelAssignment.agent_role == agent_role,
                AgentModelAssignment.workflow_id == workflow_id
            ).first()

            if existing:
                # Update existing
                existing.model_id = model_id
                if config:
                    existing.config = config
            else:
                # Create new
                assignment = AgentModelAssignment(
                    agent_role=agent_role,
                    model_id=model_id,
                    workflow_id=workflow_id,
                    is_default=False,
                    config=config
                )
                self.db.add(assignment)

            self.db.commit()
            logger.info(f"Set workflow assignment: {workflow_id} / {agent_role} -> model {model_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to set workflow assignment: {e}", exc_info=True)
            self.db.rollback()
            return False
