from typing import Dict, Any, List, Optional
import anthropic
from src.agents.base_agent import BaseAgent
from src.tools.llm_client import BaseLLMClient
from config.settings import settings
from config.prompts import PM_SYSTEM_PROMPT, PM_USER_TEMPLATE


class ProjectManagerAgent(BaseAgent):
    """Project manager agent for task breakdown and management."""

    def __init__(self, llm_client: Optional[BaseLLMClient] = None):
        super().__init__(
            name="project_manager",
            description="Breaks down architectural plans into executable tasks",
            llm_client=llm_client
        )
        # Fall back to default Anthropic client if no client provided
        if not self.llm_client:
            self.client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        else:
            self.client = None

    async def execute(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """Create task breakdown from architectural plan.

        Args:
            input_data: Dictionary containing:
                - architectural_plan: The plan from planner agent
                - project_name: Name of the project
                - constraints: Any constraints (time, resources, etc.)

        Returns:
            Dictionary containing task breakdown
        """
        architectural_plan = input_data.get("architectural_plan", {})
        project_name = input_data.get("project_name", "")
        constraints = input_data.get("constraints", {})

        # Convert plan to text if it's a dictionary
        if isinstance(architectural_plan, dict):
            plan_text = self._format_plan_text(architectural_plan)
        else:
            plan_text = str(architectural_plan)

        # Prepare the prompt
        user_prompt = PM_USER_TEMPLATE.format(
            architectural_plan=plan_text
        )

        # Call LLM using unified client or fallback
        if self.llm_client:
            # Use unified LLM client
            response = await self.llm_client.create_message(
                messages=[{"role": "user", "content": user_prompt}],
                system=PM_SYSTEM_PROMPT
            )
            task_text = response["content"]
        else:
            # Fall back to direct Anthropic API call
            message = self.client.messages.create(
                model=settings.anthropic_model,
                max_tokens=settings.anthropic_max_tokens,
                temperature=settings.anthropic_temperature,
                system=PM_SYSTEM_PROMPT,
                messages=[
                    {"role": "user", "content": user_prompt}
                ]
            )
            task_text = message.content[0].text

        # Parse tasks into structured format
        tasks = self._parse_tasks(task_text)

        # Apply constraints and prioritize
        prioritized_tasks = self._prioritize_tasks(tasks, constraints)

        return {
            "task_text": task_text,
            "tasks": prioritized_tasks,
            "project_name": project_name,
            "total_tasks": len(prioritized_tasks),
            "estimated_effort": sum(task.get("estimated_effort", 0) for task in prioritized_tasks),
            "llm_system": PM_SYSTEM_PROMPT,
            "llm_prompt": user_prompt,
            "llm_response": task_text
        }

    def _format_plan_text(self, plan: Dict[str, Any]) -> str:
        """Format plan dictionary into readable text.

        Args:
            plan: Plan dictionary from planner

        Returns:
            Formatted plan text
        """
        text_parts = []
        for key, value in plan.items():
            if isinstance(value, dict):
                value_str = "\n".join([f"  {k}: {v}" for k, v in value.items()])
            elif isinstance(value, list):
                value_str = "\n".join([f"  - {item}" for item in value])
            else:
                value_str = str(value)

            text_parts.append(f"{key.replace('_', ' ').title()}:\n{value_str}")

        return "\n\n".join(text_parts)

    def _parse_tasks(self, task_text: str) -> List[Dict[str, Any]]:
        """Parse task text into structured task list.

        Args:
            task_text: Raw task text from Claude

        Returns:
            List of task dictionaries
        """
        tasks = []
        lines = task_text.split('\n')
        current_task = None

        for line in lines:
            line = line.strip()
            if not line:
                continue

            # Detect task headers (numbered tasks, bullet points, etc.)
            if (line.startswith('- ') or line.startswith('* ') or
                line[0].isdigit() and '. ' in line[:10]):

                # Save previous task
                if current_task:
                    tasks.append(current_task)

                # Start new task
                task_id = len(tasks) + 1
                task_description = line.lstrip('-* ').split('. ', 1)[-1] if '. ' in line else line[2:]

                current_task = {
                    "id": task_id,
                    "description": task_description,
                    "details": [],
                    "priority": "Medium",  # Default
                    "estimated_effort": 0,
                    "dependencies": [],
                    "acceptance_criteria": []
                }
            elif current_task:
                # Parse task details
                if line.lower().startswith("priority:"):
                    current_task["priority"] = line.split(":", 1)[1].strip()
                elif line.lower().startswith("effort:"):
                    effort_str = line.split(":", 1)[1].strip()
                    try:
                        current_task["estimated_effort"] = float(effort_str.split()[0])
                    except (ValueError, IndexError):
                        current_task["estimated_effort"] = 0
                elif line.lower().startswith("dependencies:"):
                    deps = line.split(":", 1)[1].strip().split(',')
                    current_task["dependencies"] = [d.strip() for d in deps if d.strip()]
                elif line.lower().startswith("acceptance criteria:"):
                    criteria = line.split(":", 1)[1].strip().split(';')
                    current_task["acceptance_criteria"] = [c.strip() for c in criteria if c.strip()]
                else:
                    current_task["details"].append(line)

        # Add the last task
        if current_task:
            tasks.append(current_task)

        # If no structured tasks found, create a simple task list
        if not tasks:
            task_lines = [line.strip('-* ') for line in lines if line.strip()]
            for i, line in enumerate(task_lines):
                tasks.append({
                    "id": i + 1,
                    "description": line,
                    "details": [],
                    "priority": "Medium",
                    "estimated_effort": 0,
                    "dependencies": [],
                    "acceptance_criteria": []
                })

        return tasks

    def _prioritize_tasks(self, tasks: List[Dict[str, Any]], constraints: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Apply prioritization based on dependencies and constraints.

        Args:
            tasks: List of tasks
            constraints: Project constraints

        Returns:
            Prioritized task list
        """
        # Simple prioritization logic
        for task in tasks:
            # Adjust priority based on dependencies
            if task["dependencies"]:
                task["priority"] = "High"

            # Adjust effort based on priority
            if task["priority"] == "High":
                task["estimated_effort"] *= 1.2
            elif task["priority"] == "Low":
                task["estimated_effort"] *= 0.8

        # Sort by priority (High -> Medium -> Low) and dependencies
        priority_order = {"High": 0, "Medium": 1, "Low": 2}

        def sort_key(task):
            # First by priority
            priority_score = priority_order.get(task["priority"], 1)
            # Then by whether it has dependencies (independent tasks first)
            dependency_score = 0 if not task["dependencies"] else 1
            # Then by estimated effort (smaller tasks first)
            effort_score = task["estimated_effort"]
            return (priority_score, dependency_score, effort_score)

        return sorted(tasks, key=sort_key)
