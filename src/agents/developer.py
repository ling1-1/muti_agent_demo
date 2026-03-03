import logging
from typing import Dict, Any, Optional
from pathlib import Path
import anthropic
from src.agents.base_agent import BaseAgent
from src.tools.claude_cli import ClaudeCLI
from src.tools.llm_client import BaseLLMClient
from src.tools.file_ops import FileOps
from config.settings import settings
from config.prompts import DEVELOPER_SYSTEM_PROMPT, DEVELOPER_USER_TEMPLATE


class DeveloperAgent(BaseAgent):
    """Developer agent for implementing tasks using Claude API and CLI."""

    def __init__(
        self,
        project_path: Optional[str] = None,
        llm_client: Optional[BaseLLMClient] = None,
        allow_file_ops: bool = True
    ):
        super().__init__(
            name="developer",
            description="Implements tasks using Claude API for code generation and CLI for execution",
            llm_client=llm_client
        )
        # Fall back to default Anthropic client if no client provided
        if not self.llm_client:
            self.client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        else:
            self.client = None

        self.cli = ClaudeCLI(working_dir=project_path, allow_file_ops=allow_file_ops)
        self.project_path = project_path
        self.file_ops = FileOps(working_dir=project_path, enabled=allow_file_ops)

    async def execute(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """Implement a task using hybrid approach.

        Args:
            input_data: Dictionary containing:
                - task_description: Description of the task
                - task_details: Detailed task requirements
                - current_context: Current project context
                - existing_code: Existing code to build upon
                - task_id: Task identifier

        Returns:
            Dictionary containing implementation results
        """
        task_description = input_data.get("task_description", "")
        task_details = input_data.get("task_details", "")
        current_context = input_data.get("current_context", "")
        existing_code = input_data.get("existing_code", "")
        task_id = input_data.get("task_id", "")

        # Step 1: Generate code using Claude API
        generated_code = await self._generate_code(
            task_description, task_details, current_context, existing_code
        )

        if not generated_code.get("success", False):
            return {
                "status": "failed",
                "error": "Failed to generate code",
                "generation_error": generated_code.get("error", "Unknown error")
            }

        # Step 2: Create files FIRST (most important)
        files = generated_code.get("files", [])
        self.logger.info(f"Creating {len(files)} files for task {task_id}")
        file_creation_result = await self._create_files(files, task_id)
        
        # Step 3: If no files were created from JSON, try to create files from code blocks
        files_created = file_creation_result.get("files_created", [])
        if not files_created:
            self.logger.warning(f"No files parsed from JSON for task {task_id}, trying code blocks fallback")
            # Try to extract files from regular code blocks (not JSON)
            code_blocks = generated_code.get("code", [])
            fallback_files = self._extract_files_from_code_blocks(code_blocks, task_id)
            if fallback_files:
                self.logger.info(f"Extracted {len(fallback_files)} files from code blocks")
                fallback_result = await self._create_files(fallback_files, task_id)
                files_created.extend(fallback_result.get("files_created", []))

        # If we created temp task_* files that actually contain JSON file specs, repair them
        repaired = self._repair_task_json_files(files_created)
        if repaired:
            files_created.extend([p for p in repaired if p not in files_created])
        
        # Step 4: Execute any remaining code blocks (optional, for testing)
        # Filter out blocks that were already converted to files
        code_blocks_to_execute = [
            block for block in generated_code.get("code", [])
            if isinstance(block, dict) and block.get("language", "").lower() not in ("json", "file")
        ]
        if code_blocks_to_execute:
            execution_result = await self._execute_code(code_blocks_to_execute)
        else:
            execution_result = {"success": True, "results": [], "message": "No code to execute"}

        # Step 5: If still no files were created but we have response text, save it as a fallback
        if not files_created and generated_code.get("response_text"):
            self.logger.warning(f"No files created for task {task_id}, saving raw response as fallback")
            try:
                fallback_path = f"task_{task_id}_response.txt"
                fallback_result = self.file_ops.write_file(
                    fallback_path,
                    f"Task: {task_description}\n\n{generated_code.get('response_text', '')}"
                )
                if fallback_result.get("success"):
                    files_created.append(fallback_result["file_path"])
                    self.logger.info(f"Saved fallback response to {fallback_path}")
            except Exception as e:
                self.logger.error(f"Failed to save fallback: {e}")
        
        return {
            "status": "completed",
            "task_description": task_description,
            "generated_code": generated_code,
            "execution_result": execution_result,
            "file_creation_result": file_creation_result,
            "files_created": files_created,
            "execution_successful": execution_result.get("success", False),
            "llm_system": DEVELOPER_SYSTEM_PROMPT,
            "llm_prompt": DEVELOPER_USER_TEMPLATE.format(
                task_description=task_description,
                task_details=task_details,
                current_context=current_context,
                existing_code=existing_code
            ),
            "llm_response": generated_code.get("response_text", "")
        }

    async def _generate_code(self, task_description: str, task_details: str,
                            current_context: str, existing_code: str) -> Dict[str, Any]:
        """Generate code using Claude API.

        Args:
            task_description: Task description
            task_details: Task details
            current_context: Current context
            existing_code: Existing code

        Returns:
            Dictionary with generated code
        """
        try:
            # Prepare the prompt
            user_prompt = DEVELOPER_USER_TEMPLATE.format(
                task_description=task_description,
                task_details=task_details,
                current_context=current_context,
                existing_code=existing_code
            )

            # Call LLM using unified client or fallback
            if self.llm_client:
                # Use unified LLM client
                response = await self.llm_client.create_message(
                    messages=[{"role": "user", "content": user_prompt}],
                    system=DEVELOPER_SYSTEM_PROMPT
                )
                response_text = response["content"]
            else:
                # Fall back to direct Anthropic API call
                message = self.client.messages.create(
                    model=settings.anthropic_model,
                    max_tokens=settings.anthropic_max_tokens,
                    temperature=settings.anthropic_temperature,
                    system=DEVELOPER_SYSTEM_PROMPT,
                    messages=[
                        {"role": "user", "content": user_prompt}
                    ]
                )
                response_text = message.content[0].text

            # Parse the response to extract code blocks
            code_blocks = self._extract_code_blocks(response_text)
            files = self._parse_files_from_response(response_text)

            return {
                "success": True,
                "response_text": response_text,
                "code": code_blocks,
                "files": files,
                "explanation": self._extract_explanation(response_text)
            }

        except Exception as e:
            self.logger.error(f"Error generating code: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "code": [],
                "files": []
            }

    async def _execute_code(self, code_blocks: list) -> Dict[str, Any]:
        """Execute generated code using CLI.

        Args:
            code_blocks: List of code blocks to execute

        Returns:
            Dictionary with execution results
        """
        results = []
        all_success = True

        for i, code_block in enumerate(code_blocks):
            if isinstance(code_block, dict):
                code = code_block.get("code", "")
                language = code_block.get("language", "python")
                filename = code_block.get("filename", f"temp_{i}.py")
            else:
                code = code_block
                language = "python"
                filename = f"temp_{i}.py"

            if language.lower() == "python":
                # Check if this looks like JSON content (starts with { or [)
                # If so, don't execute it - it should have been parsed as files
                code_stripped = code.strip()
                if code_stripped.startswith(('{', '[')):
                    self.logger.warning(f"Skipping code block {i}: looks like JSON, not Python")
                    results.append({
                        "block_index": i,
                        "language": "json",
                        "action": "skipped_json",
                        "success": True,
                        "message": "JSON content should be parsed as files, not executed"
                    })
                else:
                    # Execute Python code
                    result = await self.cli.execute_python_code(code)
                    result["block_index"] = i
                    result["language"] = language
                    results.append(result)

                    if not result.get("success", False):
                        all_success = False

            elif language.lower() in ["bash", "shell"]:
                # Execute shell command
                result = await self.cli.run_command(code)
                result["block_index"] = i
                result["language"] = language
                results.append(result)

                if not result.get("success", False):
                    all_success = False

            elif language.lower() == "json":
                # JSON blocks are file definitions, already parsed by _parse_files_from_response
                # Skip execution here, files will be created by _create_files
                results.append({
                    "block_index": i,
                    "language": language,
                    "action": "skipped_json_definition",
                    "success": True,
                    "message": "JSON file definition skipped - files will be created by _create_files"
                })

            else:
                # Unsupported language, just save to file
                file_result = await self.cli.create_file(filename, code)
                results.append({
                    "block_index": i,
                    "language": language,
                    "action": "file_created",
                    "success": file_result.get("success", False),
                    "file_path": file_result.get("file_path", ""),
                    "error": file_result.get("error", "")
                })

                if not file_result.get("success", False):
                    all_success = False

        return {
            "success": all_success,
            "results": results,
            "total_blocks": len(code_blocks),
            "successful_blocks": sum(1 for r in results if r.get("success", False))
        }

    async def _create_files(self, files: list, task_id: str) -> Dict[str, Any]:
        """Create files specified in the generated code.

        Args:
            files: List of file specifications
            task_id: Task identifier for organization

        Returns:
            Dictionary with file creation results
        """
        created_files = []
        errors = []
        logger = logging.getLogger(__name__)
        
        logger.info(f"Creating files for task {task_id}, file count: {len(files)}")
        logger.info(f"Working directory: {self.project_path}")

        for file_spec in files:
            if isinstance(file_spec, dict):
                filepath = file_spec.get("path", "")
                content = file_spec.get("content", "")
                mode = file_spec.get("mode", "overwrite")
                search = file_spec.get("search", "")
                replace = file_spec.get("replace", "")
                patch = file_spec.get("patch") or file_spec.get("diff")
            else:
                # Assume it's a tuple or list
                filepath = file_spec[0] if len(file_spec) > 0 else ""
                content = file_spec[1] if len(file_spec) > 1 else ""
                mode = "overwrite"
                search = ""
                replace = ""
                patch = ""

            if not filepath:
                logger.warning(f"Skipping file with empty path in task {task_id}")
                continue

            try:
                logger.info(f"Creating file: {filepath} (mode: {mode}, content length: {len(content) if content else 0})")
                
                # Create directory structure if needed
                if mode == "patch" and patch:
                    result = self.file_ops.apply_unified_diff(patch)
                elif mode == "append":
                    result = self.file_ops.append_file(filepath, content)
                elif mode == "replace":
                    result = self.file_ops.replace_in_file(filepath, search, replace, count=1)
                else:
                    result = self.file_ops.write_file(filepath, content)
                    
                if result.get("success", False):
                    created_files.append(result["file_path"])
                    logger.info(f"Successfully created file: {result['file_path']}")
                else:
                    error_msg = f"Failed to create {filepath}: {result.get('error', 'Unknown error')}"
                    errors.append(error_msg)
                    logger.error(error_msg)
            except Exception as e:
                error_msg = f"Error creating {filepath}: {str(e)}"
                errors.append(error_msg)
                logger.error(error_msg, exc_info=True)

        result_summary = {
            "success": len(errors) == 0,
            "files_created": created_files,
            "errors": errors,
            "total_files": len(files),
            "successful_files": len(created_files)
        }
        logger.info(f"File creation completed for task {task_id}: {result_summary}")
        return result_summary

    def _extract_code_blocks(self, text: str) -> list:
        """Extract code blocks from response text.

        Args:
            text: Response text from Claude

        Returns:
            List of code blocks
        """
        import re
        code_blocks = []

        # Pattern for code blocks with language specification
        # Support optional whitespace/newline after language tag
        pattern = r'```(\w+)?\s*\n(.*?)```'
        matches = re.findall(pattern, text, re.DOTALL)

        for match in matches:
            language = match[0] if match[0] else "text"
            code = match[1].strip()
            
            # Skip JSON blocks - they should be parsed as file definitions by _parse_files_from_response
            if language.lower() in ('json', 'json5'):
                logging.getLogger(__name__).debug(f"Skipping JSON code block, will be parsed as file definitions")
                continue
                
            code_blocks.append({
                "language": language,
                "code": code
            })

        # If no code blocks found, check for indented code
        if not code_blocks:
            lines = text.split('\n')
            current_block = []
            in_code = False

            for line in lines:
                if line.startswith('    ') or line.startswith('\t'):
                    current_block.append(line.lstrip())
                    in_code = True
                elif in_code and current_block:
                    code_blocks.append({
                        "language": "python",  # Assume Python for indented code
                        "code": '\n'.join(current_block)
                    })
                    current_block = []
                    in_code = False
                elif in_code:
                    current_block.append(line)

            if current_block:
                code_blocks.append({
                    "language": "python",
                    "code": '\n'.join(current_block)
                })

        return code_blocks

    def _parse_files_from_response(self, text: str) -> list:
        """Parse file specifications from response text.

        Args:
            text: Response text

        Returns:
            List of file specifications
        """
        import json
        import re

        files = []
        logger = logging.getLogger(__name__)

        # First, try to find JSON code blocks
        # Pattern matches ```json (or json5) followed by any content until ```
        json_pattern = r'```(?:json|JSON|Json|json5|JSON5|Json5)\s*([\s\S]*?)\s*```'
        json_matches = re.findall(json_pattern, text)
        logger.info(f"Found {len(json_matches)} JSON code blocks in response")
        
        # Debug: log first 1000 chars of response to see what we're parsing
        preview = text[:1000].replace('\n', '\\n')
        logger.info(f"Response text preview (first 1000 chars): {preview}...")

        if not json_matches:
            # Fallback 1: Try to find JSON without language specifier (just ```)
            generic_pattern = r'```\s*([\s\S]*?)\s*```'
            generic_matches = re.findall(generic_pattern, text)
            for match in generic_matches:
                match_stripped = match.strip()
                if match_stripped.startswith(('{', '[')):
                    json_matches.append(match_stripped)
                    logger.info("Found JSON-like content in generic code block")
            
            # Fallback 2: Try to extract JSON from the full response
            if not json_matches:
                candidate = self._escape_newlines_in_json_strings(text)
                extracted = self._extract_complete_json(candidate)
                if extracted:
                    json_matches = [extracted]
                    logger.info("No fenced JSON found; extracted JSON from full response text")

        for i, json_str in enumerate(json_matches):
            try:
                # Clean up the JSON string
                json_str = self._prepare_json_block(json_str)
                if not json_str:
                    continue

                # Try to find and extract complete JSON object
                # Look for the outermost braces or brackets
                json_str_clean = self._extract_complete_json(json_str)
                if not json_str_clean:
                    logger.warning(f"JSON block {i+1} appears incomplete or malformed")
                    # Try to extract files from malformed JSON text anyway
                    extracted = self._extract_files_from_malformed_json(json_str)
                    if extracted:
                        files.extend(extracted)
                        logger.info(f"Extracted {len(extracted)} files from malformed JSON block {i+1}")
                    continue
                    
                data = json.loads(json_str_clean)
                logger.info(f"Parsed JSON block {i+1}, type: {type(data).__name__}")
                
                # Handle {"files": [...]} format
                if isinstance(data, dict) and "files" in data:
                    file_list = data["files"]
                    logger.info(f"Found 'files' key with {len(file_list)} items")
                    for item in file_list:
                        if isinstance(item, dict) and "path" in item:
                            # Process content field - it might be a JSON string that needs unescaping
                            content = item.get("content", "")
                            if isinstance(content, str):
                                # Try to unescape if it looks like escaped JSON
                                if content.startswith('"') and content.endswith('"'):
                                    try:
                                        content = json.loads(content)
                                    except:
                                        pass
                                # Handle escaped newlines and quotes
                                content = content.replace('\\n', '\n').replace('\\"', '"').replace('\\\\', '\\')
                            elif isinstance(content, list):
                                content = "\n".join(str(line) for line in content)
                            
                            processed_item = {
                                "path": item["path"],
                                "mode": item.get("mode", "overwrite"),
                                "content": content
                            }
                            files.append(processed_item)
                            logger.info(f"Added file from dict format: {item['path']} (content length: {len(str(content))})")
                # Handle direct array format
                elif isinstance(data, list):
                    logger.info(f"JSON is a list with {len(data)} items")
                    for item in data:
                        if isinstance(item, dict) and "path" in item:
                            # Process content field
                            content = item.get("content", "")
                            if isinstance(content, str):
                                if content.startswith('"') and content.endswith('"'):
                                    try:
                                        content = json.loads(content)
                                    except:
                                        pass
                                content = content.replace('\\n', '\n').replace('\\"', '"').replace('\\\\', '\\')
                            elif isinstance(content, list):
                                content = "\n".join(str(line) for line in content)
                            
                            processed_item = {
                                "path": item["path"],
                                "mode": item.get("mode", "overwrite"),
                                "content": content
                            }
                            files.append(processed_item)
                            logger.info(f"Added file from list format: {item['path']}")
                        elif isinstance(item, dict) and "filepath" in item:
                            # Handle alternative key name
                            content = item.get("content", "")
                            if isinstance(content, str):
                                if content.startswith('"') and content.endswith('"'):
                                    try:
                                        content = json.loads(content)
                                    except:
                                        pass
                                content = content.replace('\\n', '\n').replace('\\"', '"').replace('\\\\', '\\')
                            elif isinstance(content, list):
                                content = "\n".join(str(line) for line in content)
                            
                            files.append({
                                "path": item["filepath"],
                                "mode": item.get("mode", "overwrite"),
                                "content": content
                            })
                            logger.info(f"Added file with 'filepath' key: {item['filepath']}")
            except json.JSONDecodeError as e:
                logger.warning(f"Failed to parse JSON block {i+1}: {e}")
                # Try to extract files from malformed JSON text
                extracted = self._extract_files_from_malformed_json(json_str)
                if extracted:
                    files.extend(extracted)
                    logger.info(f"Extracted {len(extracted)} files from malformed JSON block {i+1}")
                continue
            except Exception as e:
                logger.error(f"Unexpected error parsing JSON block {i+1}: {e}")
                continue

        # If files found in JSON blocks, return them
        if files:
            logger.info(f"Total files parsed from JSON: {len(files)}")
            return files

        # Fallback: try to extract files from malformed JSON anywhere in the text
        extracted = self._extract_files_from_malformed_json(text)
        if extracted:
            logger.info(f"Extracted {len(extracted)} files from malformed JSON in full response")
            return extracted

        # Fallback: Look for file declarations in text format
        lines = text.split('\n')
        current_file = None
        current_content = []

        for line in lines:
            stripped = line.strip()

            # Look for file declarations like "File: path" or "file: path"
            if stripped.lower().startswith("file:"):
                # Save previous file
                if current_file and current_content:
                    files.append({
                        "path": current_file,
                        "content": '\n'.join(current_content)
                    })

                # Start new file
                current_file = stripped.split(":", 1)[1].strip()
                current_content = []
            elif current_file is not None:
                current_content.append(line)

        # Save the last file
        if current_file and current_content:
            files.append({
                "path": current_file,
                "content": '\n'.join(current_content)
            })

        logger.info(f"Total files parsed from text fallback: {len(files)}")
        return files

    def _extract_complete_json(self, text: str) -> Optional[str]:
        """Try to extract a complete JSON object/array from text.
        
        Returns the complete JSON string or None if incomplete.
        """
        text = text.strip()
        if not text:
            return None
            
        # Find the first opening brace or bracket
        start_idx = -1
        for i, char in enumerate(text):
            if char in '{[':
                start_idx = i
                break
        
        if start_idx == -1:
            return None
            
        # Track brace/bracket balance to find the matching close
        open_char = text[start_idx]
        close_char = '}' if open_char == '{' else ']'
        
        balance = 1
        in_string = False
        escaped = False
        
        for i in range(start_idx + 1, len(text)):
            char = text[i]
            
            if escaped:
                escaped = False
                continue
                
            if char == '\\':
                escaped = True
                continue
                
            if char == '"' and not in_string:
                in_string = True
            elif char == '"' and in_string:
                in_string = False
            elif not in_string:
                if char == open_char:
                    balance += 1
                elif char == close_char:
                    balance -= 1
                    if balance == 0:
                        # Found complete JSON
                        return text[start_idx:i+1]
        
        # Incomplete JSON
        return None

    def _extract_files_from_malformed_json(self, text: str) -> list:
        """Try to extract file information from malformed/incomplete JSON.
        
        Uses regex patterns to find file path and content even when JSON is broken.
        """
        files = []
        
        # Pattern to match file entries with path and content
        # Match: "path": "something" with optional content
        file_pattern = r'"path"\s*:\s*"([^"]+)"'
        
        import re
        path_matches = list(re.finditer(file_pattern, text))
        
        for i, match in enumerate(path_matches):
            filepath = match.group(1)
            content = ""
            
            # Try to find content after this path
            start_pos = match.end()
            
            # Look for "content": "..." pattern after the path
            content_pattern = r'"content"\s*:\s*"'
            content_match = re.search(content_pattern, text[start_pos:])
            
            if content_match:
                content_start = start_pos + content_match.end()
                # Extract content until we find the closing quote at brace level
                brace_depth = 0
                content_chars = []
                escaped = False
                
                for j in range(content_start, min(content_start + 10000, len(text))):
                    char = text[j]
                    
                    if escaped:
                        content_chars.append(char)
                        escaped = False
                        continue
                        
                    if char == '\\':
                        content_chars.append(char)
                        escaped = True
                        continue
                        
                    if char == '"' and brace_depth == 0:
                        # End of content string
                        content = ''.join(content_chars)
                        break
                    elif char == '{':
                        brace_depth += 1
                        content_chars.append(char)
                    elif char == '}':
                        brace_depth -= 1
                        content_chars.append(char)
                    else:
                        content_chars.append(char)
            
            if content:
                content = content.replace('\\n', '\n').replace('\\"', '"').replace('\\\\', '\\')

            if filepath:
                files.append({
                    "path": filepath,
                    "content": content,
                    "mode": "overwrite"
                })
                logging.getLogger(__name__).info(f"Extracted file from malformed JSON: {filepath} (content length: {len(content)})")
        
        return files

    def _prepare_json_block(self, json_str: str) -> str:
        """Normalize a JSON block for parsing."""
        import json

        if not json_str:
            return ""
        json_str = json_str.strip()

        # If the whole block is a quoted JSON string, unescape it once
        if json_str.startswith('"') and json_str.endswith('"'):
            try:
                unescaped = json.loads(json_str)
                if isinstance(unescaped, str):
                    json_str = unescaped
            except Exception:
                pass

        # Escape raw newlines inside JSON strings to keep JSON valid
        json_str = self._escape_newlines_in_json_strings(json_str)
        return json_str

    def _escape_newlines_in_json_strings(self, text: str) -> str:
        """Escape raw newlines inside JSON string literals."""
        if not text:
            return text

        out = []
        in_string = False
        escaped = False

        for ch in text:
            if escaped:
                out.append(ch)
                escaped = False
                continue

            if ch == "\\":
                out.append(ch)
                escaped = True
                continue

            if ch == '"':
                in_string = not in_string
                out.append(ch)
                continue

            if in_string and ch == "\n":
                out.append("\\n")
                continue
            if in_string and ch == "\r":
                out.append("\\r")
                continue

            out.append(ch)

        return "".join(out)

    def _extract_files_from_code_blocks(self, code_blocks: list, task_id: str) -> list:
        """Extract file definitions from code blocks when JSON parsing fails.
        
        This is a fallback mechanism that looks for filename hints in or around code blocks
        and creates file definitions from them.
        
        Args:
            code_blocks: List of code blocks extracted from response
            task_id: Task identifier for generating default filenames
            
        Returns:
            List of file specifications
        """
        files = []
        logger = logging.getLogger(__name__)
        
        for i, block in enumerate(code_blocks):
            if not isinstance(block, dict):
                continue
                
            language = block.get("language", "").lower()
            code = block.get("code", "")
            
            # Skip JSON blocks - they should have been handled already
            if language in ("json", "json5"):
                continue

            # If the block itself looks like JSON file specs, parse it instead of dumping to task_*.*
            if code and code.lstrip().startswith(("{", "[")) and ('"path"' in code or '"files"' in code):
                parsed = self._parse_files_from_response(code)
                if parsed:
                    files.extend(parsed)
                    logger.info(f"Parsed {len(parsed)} files from JSON-like {language} code block")
                    continue
            
            # Determine filename based on language
            filename = None
            if language == "python":
                filename = f"task_{task_id}_{i}.py"
            elif language in ("javascript", "js"):
                filename = f"task_{task_id}_{i}.js"
            elif language == "typescript":
                filename = f"task_{task_id}_{i}.ts"
            elif language == "html":
                filename = f"task_{task_id}_{i}.html"
            elif language == "css":
                filename = f"task_{task_id}_{i}.css"
            elif language in ("bash", "shell", "sh"):
                filename = f"task_{task_id}_{i}.sh"
            elif language == "markdown":
                filename = f"task_{task_id}_{i}.md"
            else:
                filename = f"task_{task_id}_{i}.txt"
            
            if filename and code:
                files.append({
                    "path": filename,
                    "content": code,
                    "mode": "overwrite"
                })
                logger.info(f"Extracted file from {language} code block: {filename} ({len(code)} chars)")
        
        return files

    def _repair_task_json_files(self, files_created: list) -> list:
        """If temp task_* files contain JSON-like file specs, parse and materialize them."""
        repaired_files = []
        logger = logging.getLogger(__name__)

        for file_path in list(files_created):
            if not file_path:
                continue
            name = Path(file_path).name
            if not name.startswith("task_"):
                continue

            read_result = self.file_ops.read_file(file_path)
            if not read_result.get("success"):
                continue

            content = read_result.get("content", "")
            if '"path"' not in content or '"content"' not in content:
                continue

            parsed = self._parse_files_from_response(content)
            if not parsed:
                continue

            logger.info(f"Repairing temp file with JSON specs: {file_path} ({len(parsed)} files)")
            result = self._create_files_sync(parsed)
            if result.get("files_created"):
                repaired_files.extend(result.get("files_created", []))
                # Remove the temp file to avoid confusion
                del_result = self.file_ops.delete_file(file_path)
                if del_result.get("success"):
                    try:
                        files_created.remove(file_path)
                    except ValueError:
                        pass

        return repaired_files

    def _create_files_sync(self, files: list) -> Dict[str, Any]:
        """Synchronous helper for file creation used in repair path."""
        created_files = []
        errors = []
        logger = logging.getLogger(__name__)

        for file_spec in files:
            if isinstance(file_spec, dict):
                filepath = file_spec.get("path", "")
                content = file_spec.get("content", "")
                mode = file_spec.get("mode", "overwrite")
                search = file_spec.get("search", "")
                replace = file_spec.get("replace", "")
                patch = file_spec.get("patch") or file_spec.get("diff")
            else:
                filepath = file_spec[0] if len(file_spec) > 0 else ""
                content = file_spec[1] if len(file_spec) > 1 else ""
                mode = "overwrite"
                search = ""
                replace = ""
                patch = ""

            if not filepath:
                continue

            try:
                if mode == "patch" and patch:
                    result = self.file_ops.apply_unified_diff(patch)
                elif mode == "append":
                    result = self.file_ops.append_file(filepath, content)
                elif mode == "replace":
                    result = self.file_ops.replace_in_file(filepath, search, replace, count=1)
                else:
                    result = self.file_ops.write_file(filepath, content)

                if result.get("success", False):
                    created_files.append(result["file_path"])
                else:
                    errors.append(result.get("error", "Unknown error"))
            except Exception as e:
                errors.append(str(e))
                logger.error(f"Error creating {filepath}: {e}", exc_info=True)

        return {
            "success": len(errors) == 0,
            "files_created": created_files,
            "errors": errors,
            "total_files": len(files),
            "successful_files": len(created_files)
        }

    def _extract_explanation(self, text: str) -> str:
        """Extract explanation text (non-code parts).

        Args:
            text: Full response text

        Returns:
            Explanation text
        """
        import re

        # Remove code blocks
        text_no_code = re.sub(r'```.*?```', '', text, flags=re.DOTALL)

        # Remove file declarations
        lines = text_no_code.split('\n')
        explanation_lines = []

        for line in lines:
            if not line.strip():
                continue
            if line.lower().startswith("file:"):
                continue
            explanation_lines.append(line.strip())

        return '\n'.join(explanation_lines)
