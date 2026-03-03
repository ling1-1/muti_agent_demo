import asyncio
import json
import logging
from typing import Dict, Set, Any, Optional
from fastapi import WebSocket, WebSocketDisconnect
from datetime import datetime

logger = logging.getLogger(__name__)


def serialize_datetime(obj: Any) -> Any:
    """Recursively serialize datetime objects to ISO format strings."""
    if isinstance(obj, datetime):
        return obj.isoformat()
    elif isinstance(obj, dict):
        return {k: serialize_datetime(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [serialize_datetime(item) for item in obj]
    return obj


class ConnectionManager:
    """Manage WebSocket connections."""

    def __init__(self):
        # Map workflow_id -> set of connections
        self.active_connections: Dict[str, Set[WebSocket]] = {}
        # Map connection -> workflow_id
        self.connection_workflows: Dict[WebSocket, str] = {}

    async def connect(self, websocket: WebSocket, workflow_id: str):
        """Accept WebSocket connection and add to workflow room."""
        await websocket.accept()

        # Add connection to workflow room
        if workflow_id not in self.active_connections:
            self.active_connections[workflow_id] = set()
        self.active_connections[workflow_id].add(websocket)
        self.connection_workflows[websocket] = workflow_id

        logger.info(f"WebSocket connected to workflow {workflow_id}")
        logger.info(f"Active connections for {workflow_id}: {len(self.active_connections[workflow_id])}")

        # Send welcome message
        welcome_message = {
            "type": "connection_established",
            "workflow_id": workflow_id,
            "timestamp": datetime.now().isoformat(),
            "message": f"Connected to workflow {workflow_id}"
        }
        await websocket.send_json(welcome_message)

    def disconnect(self, websocket: WebSocket):
        """Remove WebSocket connection."""
        workflow_id = self.connection_workflows.pop(websocket, None)
        if workflow_id and workflow_id in self.active_connections:
            self.active_connections[workflow_id].discard(websocket)

            # Clean up empty rooms
            if not self.active_connections[workflow_id]:
                del self.active_connections[workflow_id]

            logger.info(f"WebSocket disconnected from workflow {workflow_id}")

    async def send_personal_message(self, message: Dict[str, Any], websocket: WebSocket):
        """Send message to a specific connection."""
        try:
            await websocket.send_json(message)
        except Exception as e:
            logger.error(f"Failed to send personal message: {e}")
            self.disconnect(websocket)

    async def broadcast_to_workflow(self, workflow_id: str, message: Dict[str, Any]):
        """Broadcast message to all connections in a workflow room."""
        if workflow_id not in self.active_connections:
            return

        disconnected = set()
        message["timestamp"] = datetime.now().isoformat()

        for connection in self.active_connections[workflow_id]:
            try:
                await connection.send_json(message)
            except Exception as e:
                logger.error(f"Failed to broadcast to connection: {e}")
                disconnected.add(connection)

        # Clean up disconnected sockets
        for connection in disconnected:
            self.disconnect(connection)

    async def broadcast_state_update(self, workflow_id: str, state: Dict[str, Any]):
        """Broadcast workflow state update."""
        message = {
            "type": "state_update",
            "workflow_id": workflow_id,
            "state": state,
            "timestamp": datetime.now().isoformat()
        }
        await self.broadcast_to_workflow(workflow_id, message)

    async def broadcast_agent_result(self, workflow_id: str, agent_name: str,
                                    result: Dict[str, Any]):
        """Broadcast agent execution result."""
        message = {
            "type": "agent_result",
            "workflow_id": workflow_id,
            "agent": agent_name,
            "result": result,
            "timestamp": datetime.now().isoformat()
        }
        await self.broadcast_to_workflow(workflow_id, message)

    async def broadcast_workflow_completion(self, workflow_id: str,
                                           final_state: Dict[str, Any]):
        """Broadcast workflow completion."""
        # Serialize datetime objects in final_state
        serialized_state = serialize_datetime(final_state)
        message = {
            "type": "workflow_completed",
            "workflow_id": workflow_id,
            "final_state": serialized_state,
            "timestamp": datetime.now().isoformat()
        }
        await self.broadcast_to_workflow(workflow_id, message)

    async def broadcast_workflow_error(self, workflow_id: str, error: str):
        """Broadcast workflow error."""
        message = {
            "type": "workflow_error",
            "workflow_id": workflow_id,
            "error": error,
            "timestamp": datetime.now().isoformat()
        }
        await self.broadcast_to_workflow(workflow_id, message)

    async def broadcast_task_update(self, workflow_id: str, task: Dict[str, Any]):
        """Broadcast task status update."""
        message = {
            "type": "task_update",
            "workflow_id": workflow_id,
            "task": task,
            "timestamp": datetime.now().isoformat()
        }
        await self.broadcast_to_workflow(workflow_id, message)


# Global connection manager
manager = ConnectionManager()


async def handle_websocket(websocket: WebSocket, workflow_id: str):
    """Handle WebSocket connection for a specific workflow."""
    await manager.connect(websocket, workflow_id)

    try:
        # Keep connection alive and handle incoming messages
        while True:
            try:
                # Receive and handle messages from client
                data = await websocket.receive_text()
                await handle_client_message(websocket, workflow_id, data)
            except WebSocketDisconnect:
                logger.info(f"WebSocket disconnected for workflow {workflow_id}")
                break
            except Exception as e:
                logger.error(f"Error handling WebSocket message: {e}")
                # Send error to client
                error_message = {
                    "type": "error",
                    "message": str(e),
                    "timestamp": datetime.now().isoformat()
                }
                await websocket.send_json(error_message)

    finally:
        manager.disconnect(websocket)


async def handle_client_message(websocket: WebSocket, workflow_id: str, data: str):
    """Handle message from WebSocket client."""
    try:
        message = json.loads(data)
        message_type = message.get("type")

        if message_type == "ping":
            # Respond to ping
            response = {
                "type": "pong",
                "timestamp": datetime.now().isoformat()
            }
            await websocket.send_json(response)

        elif message_type == "request_status":
            # Client requesting current status
            # This would typically fetch from database
            response = {
                "type": "status_response",
                "workflow_id": workflow_id,
                "status": "active",  # Would be fetched from state
                "timestamp": datetime.now().isoformat()
            }
            await websocket.send_json(response)

        elif message_type == "control_command":
            # Client sending control command (pause, resume, cancel)
            command = message.get("command")
            await handle_control_command(websocket, workflow_id, command, message.get("data"))

        else:
            logger.warning(f"Unknown message type: {message_type}")
            response = {
                "type": "error",
                "message": f"Unknown message type: {message_type}",
                "timestamp": datetime.now().isoformat()
            }
            await websocket.send_json(response)

    except json.JSONDecodeError:
        error_message = {
            "type": "error",
            "message": "Invalid JSON",
            "timestamp": datetime.now().isoformat()
        }
        await websocket.send_json(error_message)
    except Exception as e:
        logger.error(f"Error handling client message: {e}", exc_info=True)
        error_message = {
            "type": "error",
            "message": str(e),
            "timestamp": datetime.now().isoformat()
        }
        await websocket.send_json(error_message)


async def handle_control_command(websocket: WebSocket, workflow_id: str,
                                command: str, data: Dict[str, Any]):
    """Handle control command from client."""
    # In a real implementation, this would interact with the workflow engine
    # For now, just acknowledge and log

    logger.info(f"Control command received: {command} for workflow {workflow_id}")

    response = {
        "type": "command_acknowledged",
        "command": command,
        "workflow_id": workflow_id,
        "timestamp": datetime.now().isoformat(),
        "message": f"Command '{command}' received"
    }

    await websocket.send_json(response)

    # Broadcast command to other clients in same workflow
    broadcast_message = {
        "type": "control_command_broadcast",
        "command": command,
        "workflow_id": workflow_id,
        "initiator": "client",  # Could track which client initiated
        "timestamp": datetime.now().isoformat()
    }

    await manager.broadcast_to_workflow(workflow_id, broadcast_message)


# Integration with workflow execution
async def notify_workflow_start(workflow_id: str, project_name: str):
    """Notify WebSocket clients about workflow start."""
    message = {
        "type": "workflow_started",
        "workflow_id": workflow_id,
        "project_name": project_name,
        "timestamp": datetime.now().isoformat(),
        "message": f"Workflow started for project: {project_name}"
    }
    await manager.broadcast_to_workflow(workflow_id, message)


async def notify_agent_start(workflow_id: str, agent_name: str, task: Dict[str, Any]):
    """Notify WebSocket clients about agent starting."""
    message = {
        "type": "agent_started",
        "workflow_id": workflow_id,
        "agent": agent_name,
        "task": task,
        "timestamp": datetime.now().isoformat(),
        "message": f"Agent {agent_name} started execution"
    }
    await manager.broadcast_to_workflow(workflow_id, message)


async def notify_agent_complete(workflow_id: str, agent_name: str, result: Dict[str, Any]):
    """Notify WebSocket clients about agent completion."""
    message = {
        "type": "agent_completed",
        "workflow_id": workflow_id,
        "agent": agent_name,
        "result": result,
        "timestamp": datetime.now().isoformat(),
        "message": f"Agent {agent_name} completed execution"
    }
    await manager.broadcast_to_workflow(workflow_id, message)


async def notify_task_progress(workflow_id: str, task_id: str, progress: float,
                              status: str, details: str = ""):
    """Notify WebSocket clients about task progress."""
    message = {
        "type": "task_progress",
        "workflow_id": workflow_id,
        "task_id": task_id,
        "progress": progress,
        "status": status,
        "details": details,
        "timestamp": datetime.now().isoformat(),
        "message": f"Task {task_id}: {status} ({progress:.1f}%)"
    }
    await manager.broadcast_to_workflow(workflow_id, message)


async def notify_iteration_start(workflow_id: str, iteration: int,
                                reason: str = ""):
    """Notify WebSocket clients about iteration start."""
    message = {
        "type": "iteration_started",
        "workflow_id": workflow_id,
        "iteration": iteration,
        "reason": reason,
        "timestamp": datetime.now().isoformat(),
        "message": f"Iteration {iteration} started: {reason}"
    }
    await manager.broadcast_to_workflow(workflow_id, message)


async def notify_git_operation(workflow_id: str, operation: str,
                              result: Dict[str, Any]):
    """Notify WebSocket clients about Git operation."""
    message = {
        "type": "git_operation",
        "workflow_id": workflow_id,
        "operation": operation,
        "result": result,
        "timestamp": datetime.now().isoformat(),
        "message": f"Git operation: {operation}"
    }
    await manager.broadcast_to_workflow(workflow_id, message)


async def notify_file_created(workflow_id: str, file_path: str,
                             size: int = 0):
    """Notify WebSocket clients about file creation."""
    message = {
        "type": "file_created",
        "workflow_id": workflow_id,
        "file_path": file_path,
        "size": size,
        "timestamp": datetime.now().isoformat(),
        "message": f"File created: {file_path}"
    }
    await manager.broadcast_to_workflow(workflow_id, message)


async def notify_agent_conversation(workflow_id: str, agent_name: str,
                                    conversation: Dict[str, Any]):
    """
    Notify WebSocket clients about agent conversation (prompt/response).
    用于实时显示智能体对话记录
    """
    message = {
        "type": "agent_conversation",
        "workflow_id": workflow_id,
        "agent": agent_name,
        "conversation": conversation,
        "timestamp": datetime.now().isoformat()
    }
    await manager.broadcast_to_workflow(workflow_id, message)


async def notify_conflict_detected(workflow_id: str, conflict: Dict[str, Any]):
    """
    Notify WebSocket clients about a conflict requiring manual resolution.
    用于实时提示用户有冲突需要裁决
    """
    message = {
        "type": "conflict_detected",
        "workflow_id": workflow_id,
        "conflict": conflict,
        "timestamp": datetime.now().isoformat(),
        "message": f"Conflict detected for task {conflict.get('task_id')}. User decision required."
    }
    await manager.broadcast_to_workflow(workflow_id, message)
    logger.info(f"Conflict notification sent for workflow {workflow_id}, task {conflict.get('task_id')}")


async def notify_conflict_resolved(workflow_id: str, task_id: str, selected_index: int):
    """
    Notify WebSocket clients about a conflict being resolved.
    用于通知用户冲突已解决
    """
    message = {
        "type": "conflict_resolved",
        "workflow_id": workflow_id,
        "task_id": task_id,
        "selected_index": selected_index,
        "timestamp": datetime.now().isoformat(),
        "message": f"Conflict resolved for task {task_id}. Continuing workflow..."
    }
    await manager.broadcast_to_workflow(workflow_id, message)