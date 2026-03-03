from typing import Dict, Any, Annotated, List, Optional, Callable
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
import asyncio
import logging
import uuid

from src.workflows.state import (
    ProjectState, WorkflowStatus, AgentStatus,
    create_initial_state, update_state_timestamp,
    add_error_to_state, get_current_task,
    mark_task_completed, mark_task_failed
)
from src.agents.planner import PlannerAgent
from src.agents.project_manager import ProjectManagerAgent
from src.agents.developer import DeveloperAgent
from src.agents.tester import TesterAgent
from src.tools.git_operations import GitManager
from src.database import SessionLocal
from src.services.agent_model_service import AgentModelService
from src.models.llm_models import AgentExecution
from src.workflows.agent_tracker import AgentExecutionTracker
from src.api.websocket import (
    notify_agent_start,
    notify_agent_complete,
    notify_task_progress,
    notify_iteration_start,
    notify_conflict_detected,
    manager
)

logger = logging.getLogger(__name__)


class SoftwareDevelopmentWorkflow:
    """LangGraph workflow for software development with multiple agents."""

    def __init__(
        self,
        workflow_id: Optional[str] = None,
        model_config: Optional[Dict[str, int]] = None,
        project_path: Optional[str] = None,
        allow_file_ops: bool = True,
        pause_checker: Optional[Callable[[], bool]] = None
    ):
        """Initialize workflow with optional model configuration.

        Args:
            workflow_id: Optional workflow ID for workflow-specific model assignments
            model_config: Optional dict mapping agent roles to model IDs (e.g., {"planner": 1, "developer": 3})
            project_path: Optional project working directory
            allow_file_ops: Whether agents can write/patch files in project_path
        """
        self.workflow_id = workflow_id
        self.model_config = model_config or {}
        self.project_path = project_path
        self.allow_file_ops = allow_file_ops
        self.pause_checker = pause_checker

        # Initialize agents with model configuration
        self._initialize_agents()

        # Initialize GitManager with project-specific path
        git_repo_path = self.project_path if self.project_path else None
        self.git_manager = GitManager(repo_path=git_repo_path)

        # Build the workflow graph
        self.graph = self._build_graph()

    async def _await_unpaused(self):
        if not self.pause_checker:
            return
        while self.pause_checker():
            await asyncio.sleep(0.5)

    def _initialize_agents(self):
        """Initialize agents with appropriate LLM clients from database."""
        try:
            # Get database session
            db = SessionLocal()
            agent_service = AgentModelService(db)

            # Set workflow-specific model assignments if provided
            if self.workflow_id and self.model_config:
                for role, model_id in self.model_config.items():
                    agent_service.set_workflow_assignment(
                        workflow_id=self.workflow_id,
                        agent_role=role,
                        model_id=model_id
                    )

            # Create LLM clients for each agent
            planner_client = agent_service.create_llm_client("planner", self.workflow_id)
            pm_client = agent_service.create_llm_client("project_manager", self.workflow_id)
            developer_client = agent_service.create_llm_client("developer", self.workflow_id)
            tester_client = agent_service.create_llm_client("tester", self.workflow_id)

            # Initialize agents with their LLM clients
            self.planner = PlannerAgent(llm_client=planner_client)
            self.pm = ProjectManagerAgent(llm_client=pm_client)
            self.developer = DeveloperAgent(
                llm_client=developer_client,
                project_path=self.project_path,
                allow_file_ops=self.allow_file_ops
            )
            self.tester = TesterAgent(
                llm_client=tester_client,
                project_path=self.project_path,
                allow_file_ops=self.allow_file_ops
            )

            db.close()
            logger.info(f"Initialized agents with model configuration for workflow: {self.workflow_id}")

        except Exception as e:
            logger.error(f"Failed to initialize agents with model configuration: {e}", exc_info=True)
            # Fall back to default initialization without model configuration
            logger.warning("Falling back to default agent initialization")
            self.planner = PlannerAgent()
            self.pm = ProjectManagerAgent()
            self.developer = DeveloperAgent(
                project_path=self.project_path,
                allow_file_ops=self.allow_file_ops
            )
            self.tester = TesterAgent(
                project_path=self.project_path,
                allow_file_ops=self.allow_file_ops
            )

    def _build_graph(self):
        """Build the LangGraph state machine.

        Returns:
            Compiled workflow graph
        """
        # Create state graph
        workflow = StateGraph(ProjectState)

        # Define nodes (agent execution steps)
        workflow.add_node("initialize", self._initialize_project)
        workflow.add_node("plan", self._execute_planner)
        workflow.add_node("manage", self._execute_project_manager)
        workflow.add_node("develop", self._execute_developer)
        workflow.add_node("test", self._execute_tester)
        workflow.add_node("review", self._review_results)
        workflow.add_node("iterate", self._iterate_fixes)
        workflow.add_node("finalize", self._finalize_project)
        workflow.add_node("blocked", self._blocked)

        # Define edges (transitions)
        workflow.add_edge("initialize", "plan")

        workflow.add_conditional_edges(
            "plan",
            self._after_planning,
            {
                "continue": "manage",
                "retry": "plan",
                "fail": END
            }
        )

        workflow.add_conditional_edges(
            "manage",
            self._after_management,
            {
                "continue": "develop",
                "retry": "manage",
                "fail": END
            }
        )

        workflow.add_conditional_edges(
            "develop",
            self._after_development,
            {
                "continue": "test",
                "retry": "develop",
                "skip": "test",
                "blocked": "blocked",
                "fail": END
            }
        )

        workflow.add_conditional_edges(
            "test",
            self._after_testing,
            {
                "pass": "review",
                "fail": "iterate",
                "error": END
            }
        )

        workflow.add_conditional_edges(
            "iterate",
            self._after_iteration,
            {
                "continue": "develop",
                "max_iterations": "review",
                "fail": END
            }
        )

        workflow.add_conditional_edges(
            "review",
            self._after_review,
            {
                "complete": "finalize",
                "incomplete": "iterate",
                "fail": END
            }
        )

        workflow.add_edge("finalize", END)
        workflow.add_edge("blocked", END)

        # Set entry point
        workflow.set_entry_point("initialize")

        # Compile the graph
        return workflow.compile()

    async def _initialize_project(self, state: ProjectState) -> ProjectState:
        """Initialize project with Git repository.

        Args:
            state: Current project state

        Returns:
            Updated state
        """
        logger.info(f"Initializing project: {state.get('project_name')}")
        await self._await_unpaused()

        try:
            # Update workflow status
            state["workflow_status"] = WorkflowStatus.PLANNING
            state["start_time"] = state.get("created_at")
            self._log_event(state, "info", "workflow_start", {"project": state.get("project_name")})

            # Create Git branch for project
            branch_name = f"feature/{state.get('project_id')}"
            git_result = await self.git_manager.create_branch(branch_name)

            if git_result.get("success", False):
                state["git_branch"] = branch_name
                logger.info(f"Created Git branch: {branch_name}")
            else:
                logger.warning(f"Failed to create Git branch: {git_result.get('error')}")

            # Update timestamp
            state = update_state_timestamp(state)

            logger.info(f"Project initialized: {state.get('project_id')}")
            return state

        except Exception as e:
            logger.error(f"Failed to initialize project: {e}", exc_info=True)
            return add_error_to_state(state, e, "initialize_project")

    async def _blocked(self, state: ProjectState) -> ProjectState:
        """Mark workflow as blocked for manual arbitration."""
        state["workflow_status"] = WorkflowStatus.BLOCKED
        state["current_agent"] = None
        
        # 广播 blocked 状态
        await self._broadcast_state(state)
        logger.info(f"Workflow {self.workflow_id} is now BLOCKED, waiting for manual resolution")
        
        return update_state_timestamp(state)

    async def _execute_planner(self, state: ProjectState) -> ProjectState:
        """Execute planner agent.

        Args:
            state: Current project state

        Returns:
            Updated state with planner results
        """
        logger.info("Executing planner agent")
        await self._await_unpaused()

        # Track agent execution
        tracker = AgentExecutionTracker(self.workflow_id or "", "planner", state.get("project_id"))
        await tracker.start()

        try:
            state["workflow_status"] = WorkflowStatus.PLANNING
            state["current_agent"] = "planner"
            await notify_agent_start(self.workflow_id or "unknown", "planner", {"task_id": state.get("project_id")})
            self._log_event(state, "info", "planner_start", {})
            await self._broadcast_state(state)  # 广播状态更新（智能体开始）

            # Prepare input for planner
            planner_input = {
                "project_name": state.get("project_name", ""),
                "project_description": state.get("project_description", ""),
                "additional_requirements": state.get("config", {}).get("requirements", "")
            }

            # Execute planner
            planner_result = await self.planner.run(
                task_id=state.get("project_id", "unknown"),
                input_data=planner_input
            )
            planner_result["trace_id"] = f"planner-{uuid.uuid4().hex[:12]}"

            # Store results
            state["planner_result"] = planner_result
            if planner_result.get("status") != "completed":
                state["retry_count"] = state.get("retry_count", 0) + 1
                self._log_event(state, "error", "planner_failed", {"error": planner_result.get("error"), "trace_id": planner_result.get("trace_id")})
                await tracker.fail(planner_result.get("error", "Unknown error"))
            else:
                self._log_event(state, "info", "planner_completed", {"trace_id": planner_result.get("trace_id")})
                await tracker.complete({"status": planner_result.get("status")})

            # Update timestamp
            state = update_state_timestamp(state)
            await notify_agent_complete(self.workflow_id or "unknown", "planner", planner_result)
            await self._broadcast_state(state)
            
            # 推送对话数据（实时更新）
            if planner_result.get("status") == "completed":
                await self._broadcast_conversation("planner", {
                    "agent": "planner",
                    "task_id": state.get("project_id"),
                    "trace_id": planner_result.get("trace_id"),
                    "summary": "Generated project plan",
                    "content": str(planner_result.get("plan_text", ""))[:2000],
                    "prompt": str(planner_result.get("llm_prompt", ""))[:4000],
                    "system": str(planner_result.get("llm_system", ""))[:2000],
                    "response": str(planner_result.get("llm_response", ""))[:4000]
                })

            logger.info("Planner execution completed")
            return state

        except Exception as e:
            logger.error(f"Planner execution failed: {e}", exc_info=True)
            await tracker.fail(str(e))
            return add_error_to_state(state, e, "execute_planner")

    async def _execute_project_manager(self, state: ProjectState) -> ProjectState:
        """Execute project manager agent.

        Args:
            state: Current project state

        Returns:
            Updated state with task breakdown
        """
        logger.info("Executing project manager agent")
        await self._await_unpaused()

        # Track agent execution
        tracker = AgentExecutionTracker(self.workflow_id or "", "project_manager", state.get("project_id"))
        await tracker.start()

        try:
            state["workflow_status"] = WorkflowStatus.MANAGING
            state["current_agent"] = "project_manager"
            await notify_agent_start(self.workflow_id or "unknown", "project_manager", {"task_id": state.get("project_id")})
            self._log_event(state, "info", "project_manager_start", {})
            await self._broadcast_state(state)  # 广播状态更新（智能体开始）

            # Get planner results
            planner_result = state.get("planner_result", {})
            architectural_plan = planner_result.get("plan_structure", {})

            # Prepare input for PM
            pm_input = {
                "architectural_plan": architectural_plan,
                "project_name": state.get("project_name", ""),
                "constraints": state.get("config", {}).get("constraints", {})
            }

            # Execute project manager
            pm_result = await self.pm.run(
                task_id=state.get("project_id", "unknown"),
                input_data=pm_input
            )
            pm_result["trace_id"] = f"pm-{uuid.uuid4().hex[:12]}"

            # Store results
            state["pm_result"] = pm_result

            # Convert tasks to TaskDefinition format
            tasks = pm_result.get("tasks", [])
            state["tasks"] = self._convert_to_task_definitions(tasks)
            state["total_tasks"] = len(tasks)
            if pm_result.get("status") != "completed" or not tasks:
                state["retry_count"] = state.get("retry_count", 0) + 1
                self._log_event(state, "error", "project_manager_failed", {"error": pm_result.get("error"), "trace_id": pm_result.get("trace_id")})
                await tracker.fail(pm_result.get("error", "No tasks created"))
            else:
                self._log_event(state, "info", "project_manager_completed", {"tasks": len(tasks), "trace_id": pm_result.get("trace_id")})
                await tracker.complete({"status": pm_result.get("status"), "tasks_count": len(tasks)})

            # Update timestamp
            state = update_state_timestamp(state)
            await notify_agent_complete(self.workflow_id or "unknown", "project_manager", pm_result)
            await self._broadcast_state(state)
            
            # 推送对话数据（实时更新）
            if pm_result.get("status") == "completed":
                await self._broadcast_conversation("project_manager", {
                    "agent": "project_manager",
                    "task_id": state.get("project_id"),
                    "trace_id": pm_result.get("trace_id"),
                    "summary": "Generated task breakdown",
                    "content": str(pm_result.get("task_text", ""))[:2000],
                    "prompt": str(pm_result.get("llm_prompt", ""))[:4000],
                    "system": str(pm_result.get("llm_system", ""))[:2000],
                    "response": str(pm_result.get("llm_response", ""))[:4000]
                })

            logger.info(f"Project manager created {len(tasks)} tasks")
            return state

        except Exception as e:
            logger.error(f"Project manager execution failed: {e}", exc_info=True)
            await tracker.fail(str(e))
            return add_error_to_state(state, e, "execute_project_manager")

    async def _execute_developer(self, state: ProjectState) -> ProjectState:
        """Execute developer agent for pending tasks.

        Args:
            state: Current project state

        Returns:
            Updated state with development results
        """
        logger.info("Executing developer agent")
        await self._await_unpaused()

        # Track agent execution
        tracker = AgentExecutionTracker(self.workflow_id or "", "developer")
        await tracker.start()

        try:
            state["workflow_status"] = WorkflowStatus.DEVELOPING
            state["current_agent"] = "developer"
            await notify_agent_start(self.workflow_id or "unknown", "developer", {"tasks": len(state.get("tasks", []))})
            self._log_event(state, "info", "developer_start", {})
            await self._broadcast_state(state)  # 广播状态更新（智能体开始）

            pending_tasks = self._get_pending_tasks(state)
            ready_tasks = self._get_ready_tasks(state)
            if not pending_tasks:
                logger.warning("No pending tasks found")
                await tracker.complete({"status": "no_tasks"})
                return state
            if not ready_tasks:
                logger.warning("No ready tasks (dependencies not met)")
                await tracker.fail("No ready tasks")
                return add_error_to_state(state, Exception("No ready tasks"), "execute_developer")

            parallel = state.get("config", {}).get("parallel_tasks", False)
            max_concurrency = state.get("config", {}).get("max_concurrency", 3)

            async def run_task(task: Dict[str, Any]):
                await self._await_unpaused()
                state["shared_context"] = self._build_shared_context(state, task)
                dev_input = {
                    "task_description": task.get("description", ""),
                    "task_details": task.get("details", ""),
                    "current_context": self._get_development_context(state),
                    "existing_code": self._get_existing_code(state),
                    "task_id": task.get("task_id", ""),
                    "shared_context": state["shared_context"]
                }
                return task, await self.developer.run(
                    task_id=task.get("task_id", "unknown"),
                    input_data=dev_input
                )

            results = []
            # Mark tasks as running
            for task in ready_tasks:
                task["status"] = AgentStatus.RUNNING

            if parallel and len(ready_tasks) > 1:
                semaphore = asyncio.Semaphore(max_concurrency)

                async def run_with_sem(task):
                    async with semaphore:
                        return await run_task(task)

                results = await asyncio.gather(
                    *[run_with_sem(t) for t in ready_tasks],
                    return_exceptions=True
                )
            else:
                task = ready_tasks[0]
                results = [await run_task(task)]

            for item in results:
                if isinstance(item, Exception):
                    logger.error(f"Developer task failed: {item}")
                    continue
                task, dev_result = item
                dev_result["trace_id"] = f"dev-{uuid.uuid4().hex[:12]}"

                conflict = self._detect_conflict(state, task, dev_result)
                if conflict:
                    # 检查是否已经有这个任务的冲突待裁决
                    existing_conflict = next(
                        (c for c in state.get("conflicts", []) if c.get("task_id") == task.get("task_id")), 
                        None
                    )
                    if existing_conflict:
                        # 已有冲突，合并候选方案而不是创建新冲突
                        existing_candidates = existing_conflict.get("candidates", [])
                        if dev_result not in existing_candidates:
                            existing_candidates.append(dev_result)
                            existing_conflict["candidates"] = existing_candidates
                        logger.info(f"Added new candidate to existing conflict for task {task.get('task_id')}")
                    else:
                        # 新冲突，添加到列表并暂停工作流
                        state.setdefault("conflicts", []).append(conflict)
                        state["requires_user_decision"] = True
                        # 广播冲突检测通知
                        await notify_conflict_detected(self.workflow_id or "unknown", conflict)
                        logger.warning(f"Conflict detected for task {task.get('task_id')}: {conflict.get('reason')} - Workflow PAUSED")
                
                # 只有当没有冲突时才添加结果
                if not conflict:
                    state["dev_results"].append(dev_result)
                self._log_command_outputs(state, task.get("task_id", ""), dev_result.get("execution_result", {}), dev_result.get("trace_id"))

                if dev_result.get("status") == "completed":
                    generated_code = dev_result.get("generated_code", {})
                    state["generated_code"].append(generated_code)

                    files_created = dev_result.get("files_created", [])
                    state["files_created"].extend(files_created)
                    for file_path in files_created:
                        self._log_event(state, "info", "file_created", {
                            "task_id": task.get("task_id"),
                            "file_path": file_path,
                            "trace_id": dev_result.get("trace_id")
                        })

                    state = mark_task_completed(state, task["task_id"], dev_result)
                    await notify_task_progress(self.workflow_id or "unknown", task["task_id"], 100.0, "completed")
                    self._log_event(state, "info", "task_completed", {"task_id": task.get("task_id"), "trace_id": dev_result.get("trace_id")})
                    
                    # 推送对话数据（实时更新）- 每个任务完成后推送
                    await self._broadcast_conversation("developer", {
                        "agent": "developer",
                        "task_id": task.get("task_id"),
                        "trace_id": dev_result.get("trace_id"),
                        "summary": task.get("description", "Task implementation"),
                        "content": str((dev_result.get("generated_code", {}) or {}).get("response_text", "") or dev_result.get("explanation", ""))[:2000],
                        "prompt": str(dev_result.get("llm_prompt", ""))[:4000],
                        "system": str(dev_result.get("llm_system", ""))[:2000],
                        "response": str(dev_result.get("llm_response", ""))[:4000]
                    })
                else:
                    state = mark_task_failed(state, task["task_id"], dev_result.get("error", "unknown"))
                    await notify_task_progress(self.workflow_id or "unknown", task["task_id"], 0.0, "failed", dev_result.get("error", "unknown"))
                    self._log_event(state, "error", "task_failed", {"task_id": task.get("task_id"), "error": dev_result.get("error"), "trace_id": dev_result.get("trace_id")})

                if state.get("config", {}).get("auto_commit", True):
                    await self._commit_development(state, dev_result, task)

            state = update_state_timestamp(state)
            await notify_agent_complete(self.workflow_id or "unknown", "developer", {"status": "completed"})
            await self._broadcast_state(state)
            await tracker.complete({"status": "completed", "tasks_processed": len(ready_tasks)})
            logger.info("Developer execution completed")
            return state

        except Exception as e:
            logger.error(f"Developer execution failed: {e}", exc_info=True)
            await tracker.fail(str(e))
            return add_error_to_state(state, e, "execute_developer")


    async def _execute_tester(self, state: ProjectState) -> ProjectState:
        """Execute tester agent for available development results.

        Args:
            state: Current project state

        Returns:
            Updated state with test results
        """
        logger.info("Executing tester agent")
        await self._await_unpaused()

        # Track agent execution
        tracker = AgentExecutionTracker(self.workflow_id or "", "tester")
        await tracker.start()

        try:
            state["workflow_status"] = WorkflowStatus.TESTING
            state["current_agent"] = "tester"
            await notify_agent_start(self.workflow_id or "unknown", "tester", {"tasks": len(state.get("tasks", []))})
            self._log_event(state, "info", "tester_start", {})
            await self._broadcast_state(state)  # 广播状态更新（智能体开始）

            if not state.get("dev_results"):
                logger.warning("No development results to test")
                await tracker.complete({"status": "no_results"})
                return state

            tested_task_ids = {r.get("task_id") for r in state.get("tester_results", [])}
            dev_by_task = {r.get("task_id"): r for r in state.get("dev_results", [])}
            tasks = state.get("tasks", [])
            tasks_to_test = [
                t for t in tasks
                if t.get("task_id") in dev_by_task
                and t.get("task_id") not in tested_task_ids
                and t.get("status") == AgentStatus.COMPLETED
            ]

            if not tasks_to_test:
                logger.info("No new tasks to test")
                return state

            parallel = state.get("config", {}).get("parallel_tasks", False)
            max_concurrency = state.get("config", {}).get("max_concurrency", 3)

            async def run_task(task: Dict[str, Any]):
                dev_result = dev_by_task.get(task.get("task_id"))
                tester_input = {
                    "task_description": task.get("description", ""),
                    "implemented_code": dev_result.get("generated_code", {}),
                    "requirements": task.get("acceptance_criteria", []),
                    "test_environment": state.get("config", {}).get("test_environment", {}),
                    "files_created": dev_result.get("files_created", [])
                }
                return task, await self.tester.run(
                    task_id=task.get("task_id", "unknown"),
                    input_data=tester_input
                )

            results = []
            if parallel and len(tasks_to_test) > 1:
                semaphore = asyncio.Semaphore(max_concurrency)

                async def run_with_sem(task):
                    async with semaphore:
                        return await run_task(task)

                results = await asyncio.gather(
                    *[run_with_sem(t) for t in tasks_to_test],
                    return_exceptions=True
                )
            else:
                task = tasks_to_test[0]
                results = [await run_task(task)]

            for item in results:
                if isinstance(item, Exception):
                    logger.error(f"Tester task failed: {item}")
                    continue
                task, tester_result = item
                tester_result["trace_id"] = f"tester-{uuid.uuid4().hex[:12]}"
                state["tester_results"].append(tester_result)
                state["test_results"].append(tester_result.get("overall_assessment", {}))
                self._log_test_failures(state, task.get("task_id", ""), tester_result, tester_result.get("trace_id"))
                if not tester_result.get("passes", False):
                    task["status"] = AgentStatus.FAILED
                    self._log_event(state, "error", "test_failed", {"task_id": task.get("task_id"), "trace_id": tester_result.get("trace_id")})
                else:
                    self._log_event(state, "info", "test_passed", {"task_id": task.get("task_id"), "trace_id": tester_result.get("trace_id")})
                
                # 推送对话数据（实时更新）- 每个任务测试完成后推送
                await self._broadcast_conversation("tester", {
                    "agent": "tester",
                    "task_id": task.get("task_id"),
                    "trace_id": tester_result.get("trace_id"),
                    "summary": task.get("description", "Test results"),
                    "content": str((tester_result.get("code_review", {}) or {}).get("review_text", ""))[:2000],
                    "prompt": str(tester_result.get("llm_prompt", ""))[:4000],
                    "system": str(tester_result.get("llm_system", ""))[:2000],
                    "response": str(tester_result.get("llm_response", ""))[:4000]
                })

            state = update_state_timestamp(state)
            await notify_agent_complete(self.workflow_id or "unknown", "tester", {"status": "completed"})
            await self._broadcast_state(state)
            await tracker.complete({"status": "completed", "tasks_tested": len(tasks_to_test)})
            logger.info("Tester execution completed")
            return state

        except Exception as e:
            logger.error(f"Tester execution failed: {e}", exc_info=True)
            await tracker.fail(str(e))
            return add_error_to_state(state, e, "execute_tester")


    async def _review_results(self, state: ProjectState) -> ProjectState:
        """Review overall results and decide next steps.

        Args:
            state: Current project state

        Returns:
            Updated state
        """
        logger.info("Reviewing results")
        await self._await_unpaused()

        try:
            state["workflow_status"] = WorkflowStatus.REVIEWING
            state["current_agent"] = "reviewer"

            # Check if all tasks are completed
            all_tasks_completed = state.get("completed_tasks_count", 0) >= state.get("total_tasks", 0)

            # Check test results
            all_tests_passed = all(
                result.get("passes", False)
                for result in state.get("test_results", [])
            )

            # Check if we've reached max iterations
            max_iterations_reached = state.get("current_iteration", 0) >= state.get("max_iterations", 10)

            # Update state based on review
            state["review_completed"] = all_tasks_completed and all_tests_passed
            state["needs_iteration"] = (not all_tasks_completed or not all_tests_passed) and not max_iterations_reached

            # Update timestamp
            state = update_state_timestamp(state)

            logger.info(f"Review completed: tasks={all_tasks_completed}, tests={all_tests_passed}")
            return state

        except Exception as e:
            logger.error(f"Review failed: {e}", exc_info=True)
            return add_error_to_state(state, e, "review_results")

    async def _iterate_fixes(self, state: ProjectState) -> ProjectState:
        """Prepare for iteration to fix failed tests.

        Args:
            state: Current project state

        Returns:
            Updated state for next iteration
        """
        logger.info("Preparing for iteration")
        await self._await_unpaused()

        try:
            state["workflow_status"] = WorkflowStatus.ITERATING
            state["current_iteration"] = state.get("current_iteration", 0) + 1

            # Identify failed tasks based on test results
            failed_tasks = self._identify_failed_tasks(state)

            # Reset task status for retry
            for task in state.get("tasks", []):
                if task.get("task_id") in failed_tasks:
                    task["status"] = AgentStatus.PENDING
                    task["retry_count"] = task.get("retry_count", 0) + 1

            # Reset current task index to first failed task
            if failed_tasks:
                for i, task in enumerate(state.get("tasks", [])):
                    if task.get("task_id") in failed_tasks:
                        state["current_task_index"] = i
                        break

            # Update timestamp
            state = update_state_timestamp(state)

            logger.info(f"Iteration {state['current_iteration']} for {len(failed_tasks)} failed tasks")
            return state

        except Exception as e:
            logger.error(f"Iteration preparation failed: {e}", exc_info=True)
            return add_error_to_state(state, e, "iterate_fixes")

    async def _finalize_project(self, state: ProjectState) -> ProjectState:
        """Finalize the project.

        Args:
            state: Current project state

        Returns:
            Final state
        """
        logger.info("Finalizing project")

        try:
            state["workflow_status"] = WorkflowStatus.COMPLETED
            state["current_agent"] = None
            state["end_time"] = datetime.now()

            # Create final Git commit
            if state.get("git_branch"):
                commit_message = f"Project completed: {state.get('project_name')}"
                await self.git_manager.commit_changes(commit_message)

                # Merge to main if configured
                if state.get("config", {}).get("auto_merge", False):
                    await self.git_manager.merge_branch(
                        source_branch=state["git_branch"],
                        target_branch="main"
                    )

            # Calculate final metrics
            total_time = None
            if state.get("start_time") and state.get("end_time"):
                total_time = (state["end_time"] - state["start_time"]).total_seconds()

            state["total_time_seconds"] = total_time
            state["success_rate"] = calculate_success_rate(state)

            # Update timestamp
            state = update_state_timestamp(state)

            logger.info(f"Project finalized: {state.get('project_name')}")
            return state

        except Exception as e:
            logger.error(f"Finalization failed: {e}", exc_info=True)
            return add_error_to_state(state, e, "finalize_project")

    def _after_planning(self, state: ProjectState) -> str:
        """Determine next step after planning.

        Args:
            state: Current project state

        Returns:
            Next step: "continue", "retry", or "fail"
        """
        planner_result = state.get("planner_result", {})
        if planner_result.get("status") == "completed":
            return "continue"
        elif state.get("retry_count", 0) < 3:
            return "retry"
        else:
            return "fail"

    def _after_management(self, state: ProjectState) -> str:
        """Determine next step after project management.

        Args:
            state: Current project state

        Returns:
            Next step: "continue", "retry", or "fail"
        """
        pm_result = state.get("pm_result", {})
        if pm_result.get("status") == "completed" and state.get("tasks"):
            return "continue"
        elif state.get("retry_count", 0) < 3:
            return "retry"
        else:
            return "fail"

    def _after_development(self, state: ProjectState) -> str:
        """Determine next step after development.

        Args:
            state: Current project state

        Returns:
            Next step: "continue", "retry", "skip", or "fail"
        """
        if state.get("requires_user_decision"):
            return "blocked"

        if not state.get("dev_results"):
            if state.get("errors"):
                return "fail"
            return "skip"

        return "continue"

    def _after_testing(self, state: ProjectState) -> str:
        """Determine next step after testing.

        Args:
            state: Current project state

        Returns:
            Next step: "pass", "fail", or "error"
        """
        if not state.get("tester_results"):
            return "error"

        all_completed = all(r.get("status") == "completed" for r in state.get("tester_results", []))
        if not all_completed:
            return "error"

        all_passed = all(r.get("passes", False) for r in state.get("tester_results", []))
        return "pass" if all_passed else "fail"

    def _after_iteration(self, state: ProjectState) -> str:
        """Determine next step after iteration.

        Args:
            state: Current project state

        Returns:
            Next step: "continue", "max_iterations", or "fail"
        """
        current_iteration = state.get("current_iteration", 0)
        max_iterations = state.get("max_iterations", 10)

        if current_iteration >= max_iterations:
            return "max_iterations"
        elif state.get("retry_count", 0) < 5:
            return "continue"
        else:
            return "fail"

    def _after_review(self, state: ProjectState) -> str:
        """Determine next step after review.

        Args:
            state: Current project state

        Returns:
            Next step: "complete", "incomplete", or "fail"
        """
        if state.get("review_completed", False):
            return "complete"
        elif state.get("needs_iteration", False):
            return "incomplete"
        else:
            return "fail"

    def _log_event(self, state: ProjectState, level: str, event: str, data: Dict[str, Any]):
        entry = {
            "timestamp": datetime.now().isoformat(),
            "level": level,
            "event": event,
            "data": data
        }
        state.setdefault("event_log", []).append(entry)
        
        # 同时保存到数据库（异步执行，不阻塞主流程）
        if self.workflow_id:
            asyncio.create_task(self._save_event_to_db(level, event, data))
    
    async def _save_event_to_db(self, level: str, event: str, data: Dict[str, Any]):
        """保存事件到数据库（后台异步执行）"""
        try:
            from src.database import SessionLocal
            from src.models.llm_models import WorkflowEvent
            
            # 推断 agent 名称
            agent = None
            if event.startswith("planner"):
                agent = "planner"
            elif event.startswith("project_manager"):
                agent = "project_manager"
            elif event.startswith("developer") or event.startswith("task") or event.startswith("file"):
                agent = "developer"
            elif event.startswith("tester") or event.startswith("test"):
                agent = "tester"
            elif event.startswith("workflow"):
                agent = "system"
            
            db = SessionLocal()
            try:
                workflow_event = WorkflowEvent(
                    workflow_id=self.workflow_id,
                    level=level,
                    event=event,
                    data=data,
                    agent=agent
                )
                db.add(workflow_event)
                db.commit()
            finally:
                db.close()
        except Exception as e:
            # 数据库保存失败不应影响主流程
            logger.debug(f"Failed to save event to database: {e}")

    def _truncate_text(self, text: str, limit: int = 1000) -> str:
        if not text:
            return ""
        return text if len(text) <= limit else text[:limit] + "..."

    def _log_command_outputs(self, state: ProjectState, task_id: str, execution_result: Dict[str, Any], trace_id: Optional[str] = None):
        if not execution_result:
            return
        results = execution_result.get("results", [])
        if not isinstance(results, list):
            return
        for r in results:
            stdout = self._truncate_text(r.get("stdout", ""))
            stderr = self._truncate_text(r.get("stderr", ""))
            exit_code = r.get("exit_code")
            command = r.get("command")
            if stdout:
                self._log_event(state, "info", "command_stdout", {
                    "task_id": task_id,
                    "language": r.get("language"),
                    "stdout": stdout,
                    "trace_id": trace_id,
                    "exit_code": exit_code,
                    "command": command
                })
            if stderr:
                self._log_event(state, "error", "command_stderr", {
                    "task_id": task_id,
                    "language": r.get("language"),
                    "stderr": stderr,
                    "trace_id": trace_id,
                    "exit_code": exit_code,
                    "command": command
                })

    def _log_test_failures(self, state: ProjectState, task_id: str, tester_result: Dict[str, Any], trace_id: Optional[str] = None):
        test_results = tester_result.get("test_results", {}) if tester_result else {}
        test_cases = test_results.get("test_cases", []) if isinstance(test_results, dict) else []
        if not isinstance(test_cases, list):
            return
        for test in test_cases:
            if not test.get("passed", False):
                details = self._truncate_text(test.get("details", ""))
                self._log_event(state, "error", "test_case_failed", {
                    "task_id": task_id,
                    "name": test.get("name"),
                    "details": details,
                    "trace_id": trace_id
                })

    async def _broadcast_conversation(self, agent_name: str, conversation: Dict[str, Any]):
        """广播智能体对话数据（实时更新对话记录页面）"""
        if not self.workflow_id:
            return
        try:
            from src.api.websocket import notify_agent_conversation
            await notify_agent_conversation(self.workflow_id, agent_name, conversation)
        except Exception as e:
            logger.debug(f"Failed to broadcast conversation: {e}")

    async def _broadcast_state(self, state: ProjectState):
        """Broadcast state update and save to active_workflows for real-time queries."""
        if not self.workflow_id:
            return
        
        # Import here to avoid circular import
        from src.api.server import active_workflows
        
        status = state.get("workflow_status")
        if hasattr(status, "value"):
            status = status.value
        tasks_completed = state.get("completed_tasks_count", 0)
        total_tasks = state.get("total_tasks", 0)
        progress = (tasks_completed / total_tasks * 100) if total_tasks > 0 else 0
        
        # 构建状态摘要
        summary = {
            "status": status,
            "current_agent": state.get("current_agent"),
            "tasks_completed": tasks_completed,
            "total_tasks": total_tasks,
            "progress": progress,
            "event_log": state.get("event_log", [])[-50:],
            "errors": state.get("errors", [])[-10:]
        }
        
        # 更新 active_workflows 以支持实时查询
        if self.workflow_id in active_workflows:
            active_workflows[self.workflow_id].update({
                "current_agent": state.get("current_agent"),
                "tasks_completed": tasks_completed,
                "total_tasks": total_tasks,
                "progress": progress,
                "status": status,
                "event_log": state.get("event_log", []),
                "errors": state.get("errors", []),
                "files_created": state.get("files_created", []),
                "git_branch": state.get("git_branch"),
                # 保存智能体结果用于实时构建对话
                "planner_result": state.get("planner_result"),
                "pm_result": state.get("pm_result"),
                "dev_results": state.get("dev_results", []),
                "tester_results": state.get("tester_results", []),
            })
        
        await manager.broadcast_state_update(self.workflow_id, summary)

    def _convert_to_task_definitions(self, tasks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Convert PM tasks to TaskDefinition format.

        Args:
            tasks: Tasks from project manager

        Returns:
            List of TaskDefinition dictionaries
        """
        task_definitions = []
        for i, task in enumerate(tasks):
            task_id = f"task_{i+1:03d}"
            task_definitions.append({
                "task_id": task_id,
                "description": task.get("description", ""),
                "details": "\n".join(task.get("details", [])),
                "priority": task.get("priority", "medium"),
                "estimated_effort": task.get("estimated_effort", 0),
                "dependencies": task.get("dependencies", []),
                "acceptance_criteria": task.get("acceptance_criteria", []),
                "assigned_agent": "developer",
                "status": AgentStatus.PENDING,
                "result": None
            })
        return task_definitions

    def _get_pending_tasks(self, state: ProjectState) -> List[Dict[str, Any]]:
        tasks = state.get("tasks", [])
        pending = []
        for task in tasks:
            status = task.get("status")
            if status in [AgentStatus.COMPLETED, AgentStatus.FAILED]:
                continue
            pending.append(task)
        return pending

    def _get_ready_tasks(self, state: ProjectState) -> List[Dict[str, Any]]:
        """Tasks with all dependencies completed."""
        tasks = state.get("tasks", [])
        completed_ids = {t.get("task_id") for t in tasks if t.get("status") == AgentStatus.COMPLETED}
        ready = []
        for task in tasks:
            status = task.get("status")
            if status in [AgentStatus.COMPLETED, AgentStatus.FAILED, AgentStatus.RUNNING]:
                continue
            deps = task.get("dependencies", []) or []
            if all(dep in completed_ids for dep in deps):
                ready.append(task)
        return ready

    def _build_shared_context(self, state: ProjectState, task: Dict[str, Any]) -> Dict[str, Any]:
        """Task-level shared context (selected scope)."""
        shared = {
            "project_name": state.get("project_name"),
            "project_description": state.get("project_description"),
            "planner_result": state.get("planner_result"),
            "pm_result": state.get("pm_result"),
            "task": {
                "task_id": task.get("task_id"),
                "description": task.get("description"),
                "details": task.get("details"),
                "dependencies": task.get("dependencies", []),
                "acceptance_criteria": task.get("acceptance_criteria", []),
            },
            "dependency_results": [],
            "files_created": state.get("files_created", [])
        }
        dep_ids = set(task.get("dependencies", []) or [])
        if dep_ids:
            for r in state.get("dev_results", []):
                if r.get("task_id") in dep_ids:
                    shared["dependency_results"].append({
                        "task_id": r.get("task_id"),
                        "summary": r.get("explanation") or r.get("task_description") or ""
                    })
        return shared

    def _detect_conflict(self, state: ProjectState, task: Dict[str, Any], dev_result: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Detect conflicting outputs for the same task_id."""
        task_id = task.get("task_id")
        if not task_id:
            return None
        existing = [r for r in state.get("dev_results", []) if r.get("task_id") == task_id]
        if not existing:
            return None
        latest = existing[-1]
        # Simple conflict heuristic: different generated_code payloads
        if latest.get("generated_code") != dev_result.get("generated_code"):
            return {
                "task_id": task_id,
                "reason": "multiple_outputs",
                "candidates": [latest, dev_result]
            }
        return None

    def _get_development_context(self, state: ProjectState) -> str:
        """Get context for developer agent.

        Args:
            state: Current project state

        Returns:
            Context string
        """
        context_parts = []

        # Add project info
        context_parts.append(f"Project: {state.get('project_name')}")
        context_parts.append(f"Description: {state.get('project_description')}")

        # Add planner results
        planner_result = state.get("planner_result", {})
        if planner_result.get("plan_text"):
            context_parts.append("Architectural Plan:")
            context_parts.append(planner_result["plan_text"])

        # Add previously generated code
        if state.get("generated_code"):
            context_parts.append("Previously Generated Code:")
            for i, code_artifact in enumerate(state["generated_code"]):
                context_parts.append(f"--- Code Artifact {i+1} ---")
                if isinstance(code_artifact, dict) and "response_text" in code_artifact:
                    context_parts.append(code_artifact["response_text"])

        return "\n\n".join(context_parts)

    def _get_existing_code(self, state: ProjectState) -> str:
        """Get existing code for developer agent.

        Args:
            state: Current project state

        Returns:
            Existing code string
        """
        if not state.get("files_created"):
            return ""

        # For simplicity, return list of created files
        # In production, you might read actual file contents
        files_list = "\n".join([f"- {file}" for file in state.get("files_created", [])])
        return f"Existing files:\n{files_list}"

    def _identify_failed_tasks(self, state: ProjectState) -> List[str]:
        """Identify tasks that failed testing.

        Args:
            state: Current project state

        Returns:
            List of failed task IDs
        """
        failed_tasks = set()

        for task in state.get("tasks", []):
            if task.get("status") == AgentStatus.FAILED:
                if task.get("task_id"):
                    failed_tasks.add(task.get("task_id"))

        for test_result in state.get("tester_results", []):
            if not test_result.get("passes", False):
                task_id = test_result.get("task_id")
                if task_id:
                    failed_tasks.add(task_id)

        return list(failed_tasks)

    async def _commit_development(self, state: ProjectState, dev_result: Dict[str, Any], task: Dict[str, Any]):
        """Commit development changes to Git.

        Args:
            state: Current project state
            dev_result: Development result
            task: Task metadata
        """
        try:
            commit_message = f"Task: {task.get('description')}\n\n"
            commit_message += f"Status: {dev_result.get('status', 'unknown')}\n"

            if dev_result.get('files_created'):
                commit_message += f"Files created: {len(dev_result['files_created'])}"

            await self.git_manager.commit_changes(commit_message)

        except Exception as e:
            logger.warning(f"Failed to commit development changes: {e}")

    async def run(self, project_name: str, project_description: str,
                  config: Optional[Dict[str, Any]] = None) -> ProjectState:
        """Run the complete workflow.

        Args:
            project_name: Name of the project
            project_description: Description of the project
            config: Optional configuration

        Returns:
            Final project state
        """
        logger.info(f"Starting workflow for project: {project_name}")

        # Create initial state
        initial_state = create_initial_state(project_name, project_description, config)

        # Run the graph
        final_state = await self.graph.ainvoke(initial_state)

        logger.info(f"Workflow completed for project: {project_name}")
        return final_state

    async def continue_from_state(self, state: ProjectState) -> ProjectState:
        """Continue workflow from an existing state after manual arbitration."""
        logger.info("Continuing workflow from existing state")
        state["requires_user_decision"] = False
        state = update_state_timestamp(state)
        await self._broadcast_state(state)

        while True:
            state = await self._execute_tester(state)
            next_step = self._after_testing(state)

            if next_step == "pass":
                state = await self._review_results(state)
                review_decision = self._after_review(state)
                if review_decision == "complete":
                    return await self._finalize_project(state)
                if review_decision == "incomplete":
                    state = await self._iterate_fixes(state)
                    iteration_decision = self._after_iteration(state)
                    if iteration_decision == "max_iterations":
                        state = await self._review_results(state)
                        if self._after_review(state) == "complete":
                            return await self._finalize_project(state)
                        return state
                    if iteration_decision == "fail":
                        return state
                    state = await self._execute_developer(state)
                    if state.get("requires_user_decision"):
                        return await self._blocked(state)
                    continue
                return state

            if next_step == "fail":
                state = await self._iterate_fixes(state)
                iteration_decision = self._after_iteration(state)
                if iteration_decision == "max_iterations":
                    state = await self._review_results(state)
                    if self._after_review(state) == "complete":
                        return await self._finalize_project(state)
                    return state
                if iteration_decision == "fail":
                    return state
                state = await self._execute_developer(state)
                if state.get("requires_user_decision"):
                    return await self._blocked(state)
                continue

            return state


# Helper function for import
from datetime import datetime
from src.workflows.state import calculate_success_rate
