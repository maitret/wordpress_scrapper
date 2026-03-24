"""Upload scraped site to Azure Blob Storage."""

from __future__ import annotations

import logging
import mimetypes
from pathlib import Path
from typing import Optional

from uploaders import BaseUploader

logger = logging.getLogger(__name__)


class AzureUploader(BaseUploader):
    def __init__(
        self,
        container: str,
        connection_string: Optional[str] = None,
        account_name: Optional[str] = None,
        account_key: Optional[str] = None,
        **_kwargs,
    ):
        self.container_name = container
        self.connection_string = connection_string
        self.account_name = account_name
        self.account_key = account_key

    def upload(self, source_dir: str) -> None:
        try:
            from azure.storage.blob import BlobServiceClient, ContentSettings
        except ImportError:
            raise ImportError(
                "azure-storage-blob is required for Azure uploads: "
                "pip install azure-storage-blob"
            )

        source = Path(source_dir)
        if not source.is_dir():
            raise FileNotFoundError(f"Source directory does not exist: {source_dir}")

        if self.connection_string:
            client = BlobServiceClient.from_connection_string(self.connection_string)
        elif self.account_name and self.account_key:
            client = BlobServiceClient(
                account_url=f"https://{self.account_name}.blob.core.windows.net",
                credential=self.account_key,
            )
        else:
            raise ValueError(
                "Azure upload requires either connection_string or "
                "account_name + account_key"
            )

        container_client = client.get_container_client(self.container_name)

        uploaded = 0
        for file_path in source.rglob("*"):
            if not file_path.is_file():
                continue

            relative = file_path.relative_to(source).as_posix()
            content_type = mimetypes.guess_type(str(file_path))[0] or "application/octet-stream"

            logger.debug("Uploading %s → %s/%s", relative, self.container_name, relative)
            with open(file_path, "rb") as data:
                container_client.upload_blob(
                    name=relative,
                    data=data,
                    content_settings=ContentSettings(content_type=content_type),
                    overwrite=True,
                )
            uploaded += 1

        logger.info(
            "Uploaded %d files to Azure container '%s'", uploaded, self.container_name
        )
