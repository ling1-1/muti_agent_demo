import subprocess
import asyncio
import json
import sys
import shutil
from typing import Dict, Any, Optional, Tuple, List, Union
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


class ClaudeCLI:
    """Interface to Claude Code CLI for executing commands."""

    def __init__(self, working_dir: Optional[str] = None, allow_file_ops: bool = True):
        self.working_dir = Path(working_dir) if working_dir else Path.cwd()
        self.working_dir.mkdir(parents=True, exist_ok=True)
        self.allow_file_ops = allow_file_ops
        self._is_windows = sys.platform == "win32"

    async def run_command(self, command: str, timeout: int = 300) -> Dict[str, Any]:
        """Run a command using Claude Code CLI.

        Args:
            command: Command to execute
            timeout: Timeout in seconds

        Returns:
            Dictionary with command results
        """
        try:
            logger.info(f"Executing command: {command} in {self.working_dir}")

            # Windows 和 Unix 使用不同的命令解析方式
            if self._is_windows:
                # Windows: 直接使用字符串命令，shell=True
                command_to_run = command
                use_shell = True
            else:
                # Unix: 解析命令参数
                import shlex
                command_to_run = shlex.split(command) if isinstance(command, str) else command
                use_shell = False

            # Execute command in thread to avoid Windows event loop limitations
            result = await asyncio.to_thread(
                self._run_command_sync, command_to_run, timeout, use_shell
            )
            stdout_text = result.get("stdout", "")
            stderr_text = result.get("stderr", "")
            exit_code = result.get("exit_code", -1)

            success = exit_code == 0

            result = {
                "success": success,
                "exit_code": exit_code,
                "stdout": stdout_text,
                "stderr": stderr_text,
                "command": command
            }

            if not success:
                result["error"] = stderr_text if stderr_text else f"Command failed with exit code {exit_code}"

            logger.info(f"Command completed with exit code {exit_code}")
            return result

        except Exception as e:
            logger.error(f"Error executing command: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "exit_code": -1,
                "stdout": "",
                "stderr": "",
                "command": command
            }

    def _run_command_sync(
        self,
        command: Union[str, List[str]],
        timeout: int,
        use_shell: bool = False
    ) -> Dict[str, Any]:
        try:
            completed = subprocess.run(
                command,
                cwd=self.working_dir,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=timeout,
                text=True,
                encoding="utf-8",
                errors="ignore",
                shell=use_shell
            )
            return {
                "exit_code": completed.returncode,
                "stdout": completed.stdout or "",
                "stderr": completed.stderr or ""
            }
        except subprocess.TimeoutExpired:
            return {
                "exit_code": -1,
                "stdout": "",
                "stderr": f"Command timed out after {timeout} seconds"
            }
        except FileNotFoundError as e:
            # 提供更友好的错误信息
            cmd_name = command[0] if isinstance(command, list) else command.split()[0]
            logger.error(f"Command not found: {cmd_name}. Error: {e}")
            return {
                "exit_code": -1,
                "stdout": "",
                "stderr": f"Command not found: {cmd_name}. Please ensure it is installed and in PATH."
            }

    async def run_claude_code(self, prompt: str, file_path: Optional[str] = None) -> Dict[str, Any]:
        """Run Claude Code with a specific prompt.

        Args:
            prompt: Prompt for Claude Code
            file_path: Optional file path to work on

        Returns:
            Dictionary with Claude Code results
        """
        try:
            # For demonstration, we'll simulate Claude Code execution
            # In production, you'd use the actual Claude Code CLI
            logger.info(f"Running Claude Code with prompt: {prompt[:100]}...")

            # Simulate code generation or command execution
            # This is a placeholder - actual integration would depend on
            # Claude Code CLI's available interface

            # For now, return a simulated response
            return {
                "success": True,
                "output": f"Simulated Claude Code execution for: {prompt}",
                "files_created": [file_path] if file_path else [],
                "commands_executed": []
            }

        except Exception as e:
            logger.error(f"Error running Claude Code: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "output": "",
                "files_created": [],
                "commands_executed": []
            }

    async def create_file(self, file_path: str, content: str) -> Dict[str, Any]:
        """Create a file with given content.

        Args:
            file_path: Path to the file (relative to working directory)
            content: File content

        Returns:
            Dictionary with creation results
        """
        try:
            if not self.allow_file_ops:
                raise PermissionError("file operations are disabled for this project")
            full_path = self.working_dir / file_path
            full_path.parent.mkdir(parents=True, exist_ok=True)

            full_path.write_text(content, encoding='utf-8')

            logger.info(f"Created file: {full_path}")
            return {
                "success": True,
                "file_path": str(full_path),
                "size": len(content)
            }

        except Exception as e:
            logger.error(f"Error creating file: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "file_path": file_path
            }

    async def execute_python_code(self, code: str, timeout: int = 30) -> Dict[str, Any]:
        """Execute Python code and capture output.

        Args:
            code: Python code to execute
            timeout: Execution timeout in seconds

        Returns:
            Dictionary with execution results
        """
        try:
            # Create temporary Python file
            import tempfile
            with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False, encoding='utf-8', errors='replace') as f:
                f.write(code)
                temp_file = f.name

            # Execute the Python file
            result = await self.run_command(f"python {temp_file}", timeout=timeout)

            # Clean up
            import os
            os.unlink(temp_file)

            return result

        except Exception as e:
            logger.error(f"Error executing Python code: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "stdout": "",
                "stderr": ""
            }


# Global instance for convenience
claude_cli = ClaudeCLI()


async def run_claude_command(command: str, timeout: int = 300) -> Dict[str, Any]:
    """Run a command using Claude CLI (convenience wrapper).

    Args:
        command: Command to execute
        timeout: Timeout in seconds

    Returns:
        Dictionary with command results
    """
    return await claude_cli.run_command(command, timeout)
