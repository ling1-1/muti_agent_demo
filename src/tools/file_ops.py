from typing import Dict, Any, Optional
from pathlib import Path
import logging

logger = logging.getLogger(__name__)


class FileOps:
    """Simple file operations tool for create/append/replace."""

    def __init__(self, working_dir: Optional[str] = None, enabled: bool = True):
        self.working_dir = Path(working_dir) if working_dir else Path.cwd()
        self.working_dir.mkdir(parents=True, exist_ok=True)
        self.enabled = enabled

    def _ensure_enabled(self):
        if not self.enabled:
            raise PermissionError("file operations are disabled for this project")

    def _resolve(self, file_path: str) -> Path:
        p = Path(file_path)
        resolved = p if p.is_absolute() else (self.working_dir / p)
        resolved = resolved.resolve()
        root = self.working_dir.resolve()
        if root not in resolved.parents and resolved != root:
            raise PermissionError("file path is outside the project directory")
        return resolved

    def write_file(self, file_path: str, content: str) -> Dict[str, Any]:
        try:
            self._ensure_enabled()
            full_path = self._resolve(file_path)
            full_path.parent.mkdir(parents=True, exist_ok=True)
            full_path.write_text(content, encoding="utf-8")
            return {"success": True, "file_path": str(full_path), "mode": "overwrite"}
        except Exception as e:
            logger.error(f"write_file failed: {e}", exc_info=True)
            return {"success": False, "error": str(e), "file_path": file_path, "mode": "overwrite"}

    def append_file(self, file_path: str, content: str) -> Dict[str, Any]:
        try:
            self._ensure_enabled()
            full_path = self._resolve(file_path)
            full_path.parent.mkdir(parents=True, exist_ok=True)
            with full_path.open("a", encoding="utf-8") as f:
                f.write(content)
            return {"success": True, "file_path": str(full_path), "mode": "append"}
        except Exception as e:
            logger.error(f"append_file failed: {e}", exc_info=True)
            return {"success": False, "error": str(e), "file_path": file_path, "mode": "append"}

    def read_file(self, file_path: str) -> Dict[str, Any]:
        try:
            self._ensure_enabled()
            full_path = self._resolve(file_path)
            if not full_path.exists():
                return {"success": False, "error": "file not found", "file_path": str(full_path)}
            return {"success": True, "file_path": str(full_path), "content": full_path.read_text(encoding="utf-8")}
        except Exception as e:
            logger.error(f"read_file failed: {e}", exc_info=True)
            return {"success": False, "error": str(e), "file_path": file_path}

    def delete_file(self, file_path: str) -> Dict[str, Any]:
        try:
            self._ensure_enabled()
            full_path = self._resolve(file_path)
            if not full_path.exists():
                return {"success": False, "error": "file not found", "file_path": str(full_path)}
            full_path.unlink()
            return {"success": True, "file_path": str(full_path)}
        except Exception as e:
            logger.error(f"delete_file failed: {e}", exc_info=True)
            return {"success": False, "error": str(e), "file_path": file_path}

    def replace_in_file(self, file_path: str, search: str, replace: str, count: int = 1) -> Dict[str, Any]:
        try:
            self._ensure_enabled()
            full_path = self._resolve(file_path)
            if not full_path.exists():
                return {"success": False, "error": "file not found", "file_path": str(full_path), "mode": "replace"}
            text = full_path.read_text(encoding="utf-8")
            if search not in text:
                return {"success": False, "error": "search text not found", "file_path": str(full_path), "mode": "replace"}
            new_text = text.replace(search, replace, count)
            full_path.write_text(new_text, encoding="utf-8")
            return {"success": True, "file_path": str(full_path), "mode": "replace", "replacements": count}
        except Exception as e:
            logger.error(f"replace_in_file failed: {e}", exc_info=True)
            return {"success": False, "error": str(e), "file_path": file_path, "mode": "replace"}

    def apply_unified_diff(self, diff_text: str) -> Dict[str, Any]:
        """Apply a unified diff to one or more files."""
        try:
            self._ensure_enabled()
            files = self._parse_unified_diff(diff_text)
            results = []
            for file_entry in files:
                result = self._apply_diff_to_file(file_entry)
                results.append(result)
            success = all(r.get("success", False) for r in results) if results else False
            return {"success": success, "results": results, "mode": "patch"}
        except Exception as e:
            logger.error(f"apply_unified_diff failed: {e}", exc_info=True)
            return {"success": False, "error": str(e), "mode": "patch"}

    def _parse_unified_diff(self, diff_text: str) -> list:
        files = []
        lines = diff_text.splitlines()
        i = 0
        while i < len(lines):
            line = lines[i]
            if line.startswith("--- "):
                old_path = line[4:].strip()
                i += 1
                if i >= len(lines) or not lines[i].startswith("+++ "):
                    raise ValueError("Invalid diff: missing +++ line")
                new_path = lines[i][4:].strip()
                i += 1
                hunks = []
                while i < len(lines) and lines[i].startswith("@@"):
                    header = lines[i]
                    i += 1
                    hunk_lines = []
                    while i < len(lines) and not lines[i].startswith("@@") and not lines[i].startswith("--- "):
                        hunk_lines.append(lines[i])
                        i += 1
                    hunks.append({"header": header, "lines": hunk_lines})
                files.append({"old_path": old_path, "new_path": new_path, "hunks": hunks})
            else:
                i += 1
        return files

    def _apply_diff_to_file(self, file_entry: dict) -> Dict[str, Any]:
        old_path = file_entry.get("old_path", "")
        new_path = file_entry.get("new_path", "")
        target_path = new_path if new_path and new_path != "/dev/null" else old_path
        if target_path.startswith("a/") or target_path.startswith("b/"):
            target_path = target_path[2:]
        full_path = self._resolve(target_path)
        original = full_path.read_text(encoding="utf-8").splitlines() if full_path.exists() else []
        current = original
        for hunk in file_entry.get("hunks", []):
            current = self._apply_hunk(current, hunk)
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_text("\n".join(current) + ("\n" if current else ""), encoding="utf-8")
        return {"success": True, "file_path": str(full_path), "mode": "patch"}

    def _apply_hunk(self, lines: list, hunk: dict) -> list:
        hunk_lines = hunk.get("lines", [])
        original_seq = [l[1:] for l in hunk_lines if l.startswith(" ") or l.startswith("-")]
        new_seq = [l[1:] for l in hunk_lines if l.startswith(" ") or l.startswith("+")]

        # Try direct match
        idx = self._find_sequence(lines, original_seq)
        if idx is None:
            raise ValueError("Hunk context not found")
        return lines[:idx] + new_seq + lines[idx + len(original_seq):]

    def _find_sequence(self, lines: list, seq: list) -> Optional[int]:
        if not seq:
            return 0
        for i in range(0, len(lines) - len(seq) + 1):
            if lines[i:i + len(seq)] == seq:
                return i
        return None
