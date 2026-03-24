"""Upload scraped site to a Git repository."""

from __future__ import annotations

import logging
import shutil
import tempfile
from pathlib import Path

from uploaders import BaseUploader

logger = logging.getLogger(__name__)


class GitUploader(BaseUploader):
    def __init__(
        self,
        repo_url: str,
        branch: str = "main",
        commit_message: str = "Static site update",
        **_kwargs,
    ):
        self.repo_url = repo_url
        self.branch = branch
        self.commit_message = commit_message

    def upload(self, source_dir: str) -> None:
        try:
            from git import Repo
        except ImportError:
            raise ImportError("gitpython is required for Git uploads: pip install gitpython")

        source = Path(source_dir)
        if not source.is_dir():
            raise FileNotFoundError(f"Source directory does not exist: {source_dir}")

        tmp_dir = tempfile.mkdtemp(prefix="wp_scrapper_git_")
        try:
            logger.info("Cloning %s (branch: %s)…", self.repo_url, self.branch)
            repo = Repo.clone_from(self.repo_url, tmp_dir, branch=self.branch)

            # Remove existing tracked files (except .git)
            for item in Path(tmp_dir).iterdir():
                if item.name == ".git":
                    continue
                if item.is_dir():
                    shutil.rmtree(item)
                else:
                    item.unlink()

            # Copy scraped files into repo
            for item in source.iterdir():
                dest = Path(tmp_dir) / item.name
                if item.is_dir():
                    shutil.copytree(item, dest)
                else:
                    shutil.copy2(item, dest)

            repo.git.add(A=True)

            if repo.is_dirty() or repo.untracked_files:
                repo.index.commit(self.commit_message)
                logger.info("Pushing to %s…", self.branch)
                repo.remote("origin").push(self.branch)
                logger.info("Git upload completed.")
            else:
                logger.info("No changes to push.")
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)
