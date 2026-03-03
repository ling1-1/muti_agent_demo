import git
import os
import asyncio
from pathlib import Path
from typing import Dict, Any, Optional, List
import logging
from datetime import datetime
from config.settings import settings

logger = logging.getLogger(__name__)


class GitManager:
    """Git repository manager for version control."""

    def __init__(self, repo_path: Optional[str] = None):
        self.repo_path = Path(repo_path) if repo_path else Path(settings.git_repo_path)
        self.repo_path.mkdir(parents=True, exist_ok=True)
        self.repo = None
        self._initialize_git()

    def _initialize_git(self):
        """Initialize or open Git repository."""
        try:
            git_dir = self.repo_path / ".git"
            if git_dir.exists():
                self.repo = git.Repo(str(self.repo_path))
                logger.info(f"Opened existing repository at {self.repo_path}")
                # Check if repository has any commits
                try:
                    list(self.repo.iter_commits(max_count=1))
                    logger.info(f"Repository has existing commits")
                except Exception:
                    # No commits yet, create initial commit
                    logger.warning(f"Repository exists but has no commits, creating initial commit")
                    readme_path = self.repo_path / "README.md"
                    readme_path.write_text(f"# Project {self.repo_path.name}\n\nInitial commit.")
                    self.repo.index.add(["README.md"])
                    self.repo.index.commit("Initial commit")
                    logger.info(f"Created initial commit in existing repository at {self.repo_path}")
            else:
                self.repo = git.Repo.init(str(self.repo_path))
                # Create initial commit for empty repository
                readme_path = self.repo_path / "README.md"
                readme_path.write_text(f"# Project {self.repo_path.name}\n\nInitial commit.")
                self.repo.index.add(["README.md"])
                self.repo.index.commit("Initial commit")
                self._configure_git()
                logger.info(f"Initialized new repository with initial commit at {self.repo_path}")
        except Exception as e:
            logger.error(f"Failed to initialize Git repository: {e}", exc_info=True)
            raise

    def _configure_git(self):
        """Configure Git user settings."""
        try:
            with self.repo.config_writer() as config:
                config.set_value("user", "name", settings.git_user_name)
                config.set_value("user", "email", settings.git_user_email)
        except Exception as e:
            logger.warning(f"Could not configure Git user: {e}")

    async def create_branch(self, branch_name: str, from_branch: str = "main") -> Dict[str, Any]:
        """Create and checkout a new branch.

        Args:
            branch_name: Name of the new branch
            from_branch: Base branch (default: main)

        Returns:
            Dictionary with operation results
        """
        try:
            def _do(base_branch=from_branch):
                # Check if repository has any commits
                try:
                    has_commits = bool(list(self.repo.iter_commits(max_count=1)))
                except Exception:
                    has_commits = False

                if not has_commits:
                    # No commits yet, just create the branch without checking out base
                    new_branch = self.repo.create_head(branch_name)
                    new_branch.checkout()
                    return "initial", base_branch
                else:
                    # Repository has commits, try to checkout from base branch
                    current_branch = self.repo.active_branch.name
                    actual_base = base_branch
                    try:
                        # Check if from_branch exists
                        self.repo.git.rev_parse('--verify', base_branch)
                        self.repo.git.checkout(base_branch)
                    except Exception:
                        # from_branch doesn't exist, use current branch as base
                        logger.info(f"Branch '{base_branch}' does not exist, using current branch '{current_branch}'")
                        actual_base = current_branch

                    # Create and checkout new branch from current HEAD
                    new_branch = self.repo.create_head(branch_name)
                    new_branch.checkout()
                    return str(self.repo.head.commit), actual_base

            result = await asyncio.to_thread(_do)
            commit, actual_from_branch = result

            logger.info(f"Created and checked out branch '{branch_name}' from '{actual_from_branch}'")
            return {
                "success": True,
                "branch": branch_name,
                "from_branch": actual_from_branch,
                "commit": commit
            }
        except Exception as e:
            logger.error(f"Failed to create branch: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "branch": branch_name
            }

    async def commit_changes(self, message: str, author: Optional[str] = None) -> Dict[str, Any]:
        """Commit all changes in the repository.

        Args:
            message: Commit message
            author: Optional author override

        Returns:
            Dictionary with commit results
        """
        try:
            def _do():
                # Get list of files to add, excluding submodules and nested git repos
                import os
                files_to_add = []
                for root, dirs, files in os.walk(self.repo_path):
                    # Skip .git directories
                    if '.git' in dirs:
                        dirs.remove('.git')
                    # Skip submodules (directories containing .git)
                    for d in dirs[:]:
                        if (Path(root) / d / '.git').exists():
                            dirs.remove(d)
                    
                    for file in files:
                        filepath = Path(root) / file
                        rel_path = filepath.relative_to(self.repo_path)
                        files_to_add.append(str(rel_path))
                
                # Add files individually, ignoring errors for submodules
                if files_to_add:
                    for filepath in files_to_add:
                        try:
                            self.repo.git.add(filepath)
                        except Exception as add_error:
                            # Skip if it's a submodule or nested repo
                            if 'does not have a commit checked out' in str(add_error):
                                logger.debug(f"Skipping submodule or nested repo: {filepath}")
                                continue
                            raise
                else:
                    # Fallback to original behavior if no files found
                    try:
                        self.repo.git.add(A=True)
                    except Exception as add_error:
                        if 'does not have a commit checked out' in str(add_error):
                            logger.warning(f"Skipping nested git repos in {self.repo_path}")
                        else:
                            raise
                
                # Check if repository has any commits
                try:
                    has_head = self.repo.head.is_valid()
                except Exception:
                    has_head = False
                
                # If no commits yet, check if there are staged files
                if not has_head:
                    staged_files = [item.a_path for item in self.repo.index.diff(None)]
                    if not staged_files and not self.repo.untracked_files:
                        return {"committed": False}
                else:
                    # Repository has commits, check for changes
                    if not self.repo.index.diff("HEAD"):
                        return {"committed": False}
                
                commit_args = {}
                if author:
                    commit_args["author"] = author
                commit = self.repo.index.commit(message, **commit_args)
                return {
                    "committed": True,
                    "commit": commit
                }

            result = await asyncio.to_thread(_do)
            if not result.get("committed"):
                logger.info("No changes to commit")
                return {
                    "success": True,
                    "committed": False,
                    "message": "No changes to commit"
                }

            commit = result["commit"]
            logger.info(f"Committed changes: {message}")
            return {
                "success": True,
                "committed": True,
                "commit_hash": str(commit),
                "message": message,
                "author": str(commit.author),
                "timestamp": datetime.fromtimestamp(commit.committed_date).isoformat()
            }
        except Exception as e:
            logger.error(f"Failed to commit changes: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "message": message
            }

    async def get_status(self) -> Dict[str, Any]:
        """Get repository status.

        Returns:
            Dictionary with repository status
        """
        try:
            status = {}

            # Current branch
            status["branch"] = self.repo.active_branch.name

            # Unstaged changes
            status["unstaged"] = [item.a_path for item in self.repo.index.diff(None)]

            # Staged changes
            status["staged"] = [item.a_path for item in self.repo.index.diff("HEAD")]

            # Untracked files
            status["untracked"] = self.repo.untracked_files

            # Ahead/behind tracking
            try:
                tracking = self.repo.active_branch.tracking_branch()
                if tracking:
                    commits_ahead = list(self.repo.iter_commits(f"{tracking.name}..{self.repo.active_branch.name}"))
                    commits_behind = list(self.repo.iter_commits(f"{self.repo.active_branch.name}..{tracking.name}"))
                    status["ahead"] = len(commits_ahead)
                    status["behind"] = len(commits_behind)
                else:
                    status["ahead"] = 0
                    status["behind"] = 0
            except Exception:
                status["ahead"] = 0
                status["behind"] = 0

            # Last commit
            if self.repo.head.is_valid():
                last_commit = self.repo.head.commit
                status["last_commit"] = {
                    "hash": str(last_commit.hexsha),
                    "message": last_commit.message.strip(),
                    "author": str(last_commit.author),
                    "timestamp": datetime.fromtimestamp(last_commit.committed_date).isoformat()
                }

            logger.debug(f"Repository status: {status}")
            return {
                "success": True,
                "status": status
            }
        except Exception as e:
            logger.error(f"Failed to get repository status: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e)
            }

    async def push_changes(self, remote: str = "origin", branch: Optional[str] = None) -> Dict[str, Any]:
        """Push changes to remote repository.

        Args:
            remote: Remote name (default: origin)
            branch: Branch to push (default: current branch)

        Returns:
            Dictionary with push results
        """
        try:
            if branch is None:
                branch = self.repo.active_branch.name

            # Check if remote exists
            if remote not in [r.name for r in self.repo.remotes]:
                logger.warning(f"Remote '{remote}' does not exist")
                return {
                    "success": False,
                    "error": f"Remote '{remote}' does not exist"
                }

            # Push to remote
            push_info = self.repo.remote(remote).push(branch)

            # Check push results
            if push_info and push_info[0].flags & push_info[0].ERROR:
                error_msg = push_info[0].summary
                logger.error(f"Push failed: {error_msg}")
                return {
                    "success": False,
                    "error": error_msg
                }

            logger.info(f"Pushed branch '{branch}' to remote '{remote}'")
            return {
                "success": True,
                "remote": remote,
                "branch": branch,
                "pushed": True
            }
        except Exception as e:
            logger.error(f"Failed to push changes: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "remote": remote,
                "branch": branch
            }

    async def pull_changes(self, remote: str = "origin", branch: Optional[str] = None) -> Dict[str, Any]:
        """Pull changes from remote repository.

        Args:
            remote: Remote name (default: origin)
            branch: Branch to pull (default: current branch)

        Returns:
            Dictionary with pull results
        """
        try:
            if branch is None:
                branch = self.repo.active_branch.name

            # Check if remote exists
            if remote not in [r.name for r in self.repo.remotes]:
                logger.warning(f"Remote '{remote}' does not exist")
                return {
                    "success": False,
                    "error": f"Remote '{remote}' does not exist"
                }

            # Pull from remote
            pull_info = self.repo.remote(remote).pull(branch)

            # Check pull results
            if pull_info and pull_info[0].flags & pull_info[0].ERROR:
                error_msg = pull_info[0].summary
                logger.error(f"Pull failed: {error_msg}")
                return {
                    "success": False,
                    "error": error_msg
                }

            logger.info(f"Pulled branch '{branch}' from remote '{remote}'")
            return {
                "success": True,
                "remote": remote,
                "branch": branch,
                "pulled": True,
                "commit": str(self.repo.head.commit)
            }
        except Exception as e:
            logger.error(f"Failed to pull changes: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "remote": remote,
                "branch": branch
            }

    async def get_commit_history(self, limit: int = 20) -> Dict[str, Any]:
        """Get commit history.

        Args:
            limit: Maximum number of commits to return

        Returns:
            Dictionary with commit history
        """
        try:
            commits = []
            for commit in self.repo.iter_commits(max_count=limit):
                commits.append({
                    "hash": str(commit.hexsha),
                    "message": commit.message.strip(),
                    "author": str(commit.author),
                    "timestamp": datetime.fromtimestamp(commit.committed_date).isoformat(),
                    "parents": [str(p) for p in commit.parents]
                })

            return {
                "success": True,
                "commits": commits,
                "total": len(commits)
            }
        except Exception as e:
            logger.error(f"Failed to get commit history: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e)
            }

    async def tag_commit(self, tag_name: str, message: Optional[str] = None) -> Dict[str, Any]:
        """Tag the current commit.

        Args:
            tag_name: Tag name
            message: Optional tag message

        Returns:
            Dictionary with tagging results
        """
        try:
            tag_args = {}
            if message:
                tag_args["message"] = message

            tag = self.repo.create_tag(tag_name, **tag_args)

            logger.info(f"Created tag '{tag_name}' on commit {self.repo.head.commit}")
            return {
                "success": True,
                "tag": tag_name,
                "commit": str(self.repo.head.commit),
                "message": message
            }
        except Exception as e:
            logger.error(f"Failed to tag commit: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "tag": tag_name
            }

    async def checkout_commit(self, commit_ref: str) -> Dict[str, Any]:
        """Checkout a specific commit.

        Args:
            commit_ref: Commit hash, branch, or tag

        Returns:
            Dictionary with checkout results
        """
        try:
            self.repo.git.checkout(commit_ref)

            logger.info(f"Checked out commit/branch/tag: {commit_ref}")
            return {
                "success": True,
                "commit": commit_ref,
                "current_head": str(self.repo.head.commit)
            }
        except Exception as e:
            logger.error(f"Failed to checkout commit: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "commit": commit_ref
            }

    async def merge_branch(self, source_branch: str, target_branch: Optional[str] = None) -> Dict[str, Any]:
        """Merge source branch into target branch.

        Args:
            source_branch: Source branch to merge from
            target_branch: Target branch to merge into (default: current branch)

        Returns:
            Dictionary with merge results
        """
        try:
            def _do():
                tgt = target_branch or self.repo.active_branch.name
                self.repo.git.checkout(tgt)
                merge_result = self.repo.git.merge(source_branch)
                return tgt, merge_result, str(self.repo.head.commit)

            tgt, merge_result, commit = await asyncio.to_thread(_do)
            logger.info(f"Merged branch '{source_branch}' into '{tgt}'")
            return {
                "success": True,
                "source": source_branch,
                "target": tgt,
                "result": merge_result,
                "commit": commit
            }
        except Exception as e:
            logger.error(f"Failed to merge branch: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "source": source_branch,
                "target": target_branch
            }

    async def reset_changes(self, hard: bool = False) -> Dict[str, Any]:
        """Reset changes in repository.

        Args:
            hard: If True, discard all changes (hard reset)

        Returns:
            Dictionary with reset results
        """
        try:
            if hard:
                self.repo.git.reset("--hard")
                action = "hard reset"
            else:
                self.repo.git.reset("--soft")
                action = "soft reset"

            logger.info(f"Performed {action}")
            return {
                "success": True,
                "action": action,
                "commit": str(self.repo.head.commit)
            }
        except Exception as e:
            logger.error(f"Failed to reset changes: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "hard": hard
            }
