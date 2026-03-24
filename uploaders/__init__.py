"""Uploaders package — push scraped sites to remote storage."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path


class BaseUploader(ABC):
    """Base class for all uploaders."""

    @abstractmethod
    def upload(self, source_dir: str) -> None:
        """Upload the contents of *source_dir* to the remote destination."""


def get_uploader(target: str, config: dict) -> BaseUploader:
    """Factory that returns the right uploader instance."""
    if target == "git":
        from uploaders.git_uploader import GitUploader
        return GitUploader(**config)
    elif target == "s3":
        from uploaders.s3_uploader import S3Uploader
        return S3Uploader(**config)
    elif target == "gcs":
        from uploaders.gcs_uploader import GCSUploader
        return GCSUploader(**config)
    elif target == "azure":
        from uploaders.azure_uploader import AzureUploader
        return AzureUploader(**config)
    else:
        raise ValueError(f"Unknown upload target: {target}")
