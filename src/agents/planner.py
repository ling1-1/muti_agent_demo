from typing import Dict, Any, Optional
import anthropic
from src.agents.base_agent import BaseAgent
from src.tools.llm_client import BaseLLMClient
from config.settings import settings
from config.prompts import PLANNER_SYSTEM_PROMPT, PLANNER_USER_TEMPLATE


class PlannerAgent(BaseAgent):
    """Planner agent for analyzing requirements and creating development plans."""

    def __init__(self, llm_client: Optional[BaseLLMClient] = None):
        super().__init__(
            name="planner",
            description="Analyzes project requirements and creates architectural plans",
            llm_client=llm_client
        )
        # Fall back to default Anthropic client if no client provided
        if not self.llm_client:
            self.client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        else:
            self.client = None

    async def execute(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """Create development plan based on project requirements.

        Args:
            input_data: Dictionary containing:
                - project_name: Name of the project
                - project_description: Description of the project
                - additional_requirements: Any additional requirements

        Returns:
            Dictionary containing the development plan
        """
        project_name = input_data.get("project_name", "")
        project_description = input_data.get("project_description", "")
        additional_requirements = input_data.get("additional_requirements", "")

        # Prepare the prompt
        user_prompt = PLANNER_USER_TEMPLATE.format(
            project_name=project_name,
            project_description=project_description,
            additional_requirements=additional_requirements
        )

        # Call LLM using unified client or fallback
        if self.llm_client:
            # Use unified LLM client
            response = await self.llm_client.create_message(
                messages=[{"role": "user", "content": user_prompt}],
                system=PLANNER_SYSTEM_PROMPT
            )
            plan_text = response["content"]
        else:
            # Fall back to direct Anthropic API call
            message = self.client.messages.create(
                model=settings.anthropic_model,
                max_tokens=settings.anthropic_max_tokens,
                temperature=settings.anthropic_temperature,
                system=PLANNER_SYSTEM_PROMPT,
                messages=[
                    {"role": "user", "content": user_prompt}
                ]
            )
            plan_text = message.content[0].text

        # Parse the plan into structured format
        plan_structure = self._parse_plan(plan_text)

        return {
            "plan_text": plan_text,
            "plan_structure": plan_structure,
            "project_name": project_name,
            "project_description": project_description,
            "llm_system": PLANNER_SYSTEM_PROMPT,
            "llm_prompt": user_prompt,
            "llm_response": plan_text
        }

    def _parse_plan(self, plan_text: str) -> Dict[str, Any]:
        """Parse the plan text into structured data.

        Args:
            plan_text: Raw plan text from Claude

        Returns:
            Structured plan data
        """
        # This is a simplified parser - in production, you'd want
        # a more sophisticated parsing or ask Claude to output structured data
        lines = plan_text.split('\n')
        sections = {}

        current_section = None
        current_content = []

        for line in lines:
            line = line.strip()
            if not line:
                continue

            # Detect section headers (lines ending with colon or starting with #)
            if line.endswith(':') or (len(line) > 0 and line[0] == '#'):
                # Save previous section
                if current_section:
                    sections[current_section] = '\n'.join(current_content)

                # Start new section
                current_section = line.strip(': #')
                current_content = []
            else:
                if current_section:
                    current_content.append(line)
                else:
                    # Content before first section
                    if 'general' not in sections:
                        sections['general'] = []
                    sections['general'].append(line)

        # Save the last section
        if current_section and current_content:
            sections[current_section] = '\n'.join(current_content)

        # Ensure we have required sections
        required_sections = [
            "architecture_design",
            "technology_stack",
            "development_phases",
            "task_breakdown",
            "risk_assessment",
            "success_criteria"
        ]

        for section in required_sections:
            if section not in sections:
                sections[section] = "Not specified in plan"

        return sections
