"""State persistence for workflows."""
import json
import pickle
from typing import Dict, Any, Optional
from pathlib import Path
import sqlite3
from datetime import datetime
import logging

from src.workflows.state import ProjectState

logger = logging.getLogger(__name__)


class StateStore:
    """Persistent storage for workflow states."""

    def __init__(self, storage_path: Optional[str] = None):
        self.storage_path = Path(storage_path) if storage_path else Path("data/states")
        self.storage_path.mkdir(parents=True, exist_ok=True)

        # Initialize SQLite database
        self.db_path = self.storage_path / "workflows.db"
        self._init_database()

    def _init_database(self):
        """Initialize SQLite database."""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()

        # Create workflows table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS workflows (
                workflow_id TEXT PRIMARY KEY,
                project_id TEXT,
                project_name TEXT,
                project_description TEXT,
                status TEXT,
                created_at TIMESTAMP,
                updated_at TIMESTAMP,
                start_time TIMESTAMP,
                end_time TIMESTAMP,
                state_data BLOB
            )
        ''')

        # Create agents table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS agent_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                workflow_id TEXT,
                agent_name TEXT,
                task_id TEXT,
                status TEXT,
                output TEXT,
                error TEXT,
                timestamp TIMESTAMP,
                FOREIGN KEY (workflow_id) REFERENCES workflows (workflow_id)
            )
        ''')

        # Create tasks table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                workflow_id TEXT,
                task_id TEXT,
                description TEXT,
                status TEXT,
                result TEXT,
                error TEXT,
                created_at TIMESTAMP,
                completed_at TIMESTAMP,
                FOREIGN KEY (workflow_id) REFERENCES workflows (workflow_id)
            )
        ''')

        # Create files table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                workflow_id TEXT,
                file_path TEXT,
                size INTEGER,
                created_at TIMESTAMP,
                FOREIGN KEY (workflow_id) REFERENCES workflows (workflow_id)
            )
        ''')

        conn.commit()
        conn.close()

    def save_state(self, workflow_id: str, state: ProjectState):
        """Save workflow state.

        Args:
            workflow_id: Unique workflow identifier
            state: Project state to save
        """
        try:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()

            # Serialize state data
            state_data = pickle.dumps(state)

            # Check if workflow exists
            cursor.execute(
                "SELECT workflow_id FROM workflows WHERE workflow_id = ?",
                (workflow_id,)
            )
            exists = cursor.fetchone()

            if exists:
                # Update existing workflow
                cursor.execute('''
                    UPDATE workflows SET
                        project_id = ?,
                        project_name = ?,
                        project_description = ?,
                        status = ?,
                        updated_at = ?,
                        start_time = ?,
                        end_time = ?,
                        state_data = ?
                    WHERE workflow_id = ?
                ''', (
                    state.get("project_id"),
                    state.get("project_name"),
                    state.get("project_description"),
                    state.get("workflow_status", "").value,
                    state.get("updated_at"),
                    state.get("start_time"),
                    state.get("end_time"),
                    state_data,
                    workflow_id
                ))
            else:
                # Insert new workflow
                cursor.execute('''
                    INSERT INTO workflows (
                        workflow_id, project_id, project_name, project_description,
                        status, created_at, updated_at, start_time, end_time, state_data
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    workflow_id,
                    state.get("project_id"),
                    state.get("project_name"),
                    state.get("project_description"),
                    state.get("workflow_status", "").value,
                    state.get("created_at"),
                    state.get("updated_at"),
                    state.get("start_time"),
                    state.get("end_time"),
                    state_data
                ))

            # Save agent results
            self._save_agent_results(cursor, workflow_id, state)

            # Save tasks
            self._save_tasks(cursor, workflow_id, state)

            # Save files
            self._save_files(cursor, workflow_id, state)

            conn.commit()
            logger.info(f"Saved state for workflow: {workflow_id}")

        except Exception as e:
            logger.error(f"Failed to save state: {e}", exc_info=True)
            raise
        finally:
            conn.close()

    def load_state(self, workflow_id: str) -> Optional[ProjectState]:
        """Load workflow state.

        Args:
            workflow_id: Unique workflow identifier

        Returns:
            Project state or None if not found
        """
        try:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()

            cursor.execute(
                "SELECT state_data FROM workflows WHERE workflow_id = ?",
                (workflow_id,)
            )
            result = cursor.fetchone()

            if result:
                state = pickle.loads(result[0])
                logger.info(f"Loaded state for workflow: {workflow_id}")
                return state
            else:
                logger.warning(f"No state found for workflow: {workflow_id}")
                return None

        except Exception as e:
            logger.error(f"Failed to load state: {e}", exc_info=True)
            return None
        finally:
            conn.close()

    def delete_state(self, workflow_id: str):
        """Delete workflow state.

        Args:
            workflow_id: Unique workflow identifier
        """
        try:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()

            cursor.execute(
                "DELETE FROM workflows WHERE workflow_id = ?",
                (workflow_id,)
            )

            # Cascading delete from related tables
            cursor.execute(
                "DELETE FROM agent_results WHERE workflow_id = ?",
                (workflow_id,)
            )
            cursor.execute(
                "DELETE FROM tasks WHERE workflow_id = ?",
                (workflow_id,)
            )
            cursor.execute(
                "DELETE FROM files WHERE workflow_id = ?",
                (workflow_id,)
            )

            conn.commit()
            logger.info(f"Deleted state for workflow: {workflow_id}")

        except Exception as e:
            logger.error(f"Failed to delete state: {e}", exc_info=True)
            raise
        finally:
            conn.close()

    def list_workflows(self, status: Optional[str] = None) -> list:
        """List all workflows.

        Args:
            status: Optional status filter

        Returns:
            List of workflow summaries
        """
        try:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()

            if status:
                cursor.execute('''
                    SELECT workflow_id, project_name, status, created_at, updated_at
                    FROM workflows WHERE status = ?
                    ORDER BY created_at DESC
                ''', (status,))
            else:
                cursor.execute('''
                    SELECT workflow_id, project_name, status, created_at, updated_at
                    FROM workflows ORDER BY created_at DESC
                ''')

            workflows = []
            for row in cursor.fetchall():
                workflows.append({
                    "workflow_id": row[0],
                    "project_name": row[1],
                    "status": row[2],
                    "created_at": row[3],
                    "updated_at": row[4]
                })

            return workflows

        except Exception as e:
            logger.error(f"Failed to list workflows: {e}", exc_info=True)
            return []
        finally:
            conn.close()

    def _save_agent_results(self, cursor, workflow_id: str, state: ProjectState):
        """Save agent results to database."""
        agents = [
            ("planner", state.get("planner_result")),
            ("project_manager", state.get("pm_result")),
            ("developer", state.get("dev_results", [])),
            ("tester", state.get("tester_results", []))
        ]

        for agent_name, agent_data in agents:
            if not agent_data:
                continue

            if isinstance(agent_data, list):
                for result in agent_data:
                    self._save_single_agent_result(
                        cursor, workflow_id, agent_name, result
                    )
            else:
                self._save_single_agent_result(
                    cursor, workflow_id, agent_name, agent_data
                )

    def _save_single_agent_result(self, cursor, workflow_id: str,
                                 agent_name: str, result: Dict[str, Any]):
        """Save single agent result."""
        cursor.execute('''
            INSERT INTO agent_results (
                workflow_id, agent_name, task_id, status, output, error, timestamp
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (
            workflow_id,
            agent_name,
            result.get("task_id"),
            result.get("status"),
            json.dumps(result.get("output", {})) if result.get("output") else None,
            result.get("error"),
            result.get("timestamp", datetime.now())
        ))

    def _save_tasks(self, cursor, workflow_id: str, state: ProjectState):
        """Save tasks to database."""
        tasks = state.get("tasks", [])
        completed_tasks = state.get("completed_tasks", [])
        failed_tasks = state.get("failed_tasks", [])

        all_tasks = tasks + completed_tasks + failed_tasks

        for task in all_tasks:
            cursor.execute('''
                INSERT OR REPLACE INTO tasks (
                    workflow_id, task_id, description, status, result, error,
                    created_at, completed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                workflow_id,
                task.get("task_id"),
                task.get("description"),
                task.get("status", "").value if hasattr(task.get("status"), "value") else str(task.get("status")),
                json.dumps(task.get("result", {})) if task.get("result") else None,
                task.get("error"),
                datetime.now(),  # created_at
                datetime.now() if task.get("status") in ["completed", "failed"] else None  # completed_at
            ))

    def _save_files(self, cursor, workflow_id: str, state: ProjectState):
        """Save files to database."""
        files_created = state.get("files_created", [])

        for file_path in files_created:
            # Get file size if file exists
            size = 0
            try:
                size = Path(file_path).stat().st_size
            except (OSError, FileNotFoundError):
                pass

            cursor.execute('''
                INSERT OR REPLACE INTO files (
                    workflow_id, file_path, size, created_at
                ) VALUES (?, ?, ?, ?)
            ''', (
                workflow_id,
                file_path,
                size,
                datetime.now()
            ))

    def get_workflow_stats(self) -> Dict[str, Any]:
        """Get workflow statistics.

        Returns:
            Dictionary with statistics
        """
        try:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()

            stats = {}

            # Total workflows
            cursor.execute("SELECT COUNT(*) FROM workflows")
            stats["total_workflows"] = cursor.fetchone()[0]

            # By status
            cursor.execute('''
                SELECT status, COUNT(*) FROM workflows GROUP BY status
            ''')
            stats["by_status"] = {row[0]: row[1] for row in cursor.fetchall()}

            # Recent workflows
            cursor.execute('''
                SELECT project_name, status, created_at FROM workflows
                ORDER BY created_at DESC LIMIT 10
            ''')
            stats["recent_workflows"] = [
                {"name": row[0], "status": row[1], "created_at": row[2]}
                for row in cursor.fetchall()
            ]

            # Agent performance
            cursor.execute('''
                SELECT agent_name, status, COUNT(*) FROM agent_results
                GROUP BY agent_name, status
            ''')
            agent_stats = {}
            for row in cursor.fetchall():
                agent_name, status, count = row
                if agent_name not in agent_stats:
                    agent_stats[agent_name] = {}
                agent_stats[agent_name][status] = count
            stats["agent_performance"] = agent_stats

            return stats

        except Exception as e:
            logger.error(f"Failed to get workflow stats: {e}", exc_info=True)
            return {}
        finally:
            conn.close()


# Global instance for convenience
state_store = StateStore()