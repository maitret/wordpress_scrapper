"""Upload scraped site to Google Cloud Storage."""

from __future__ import annotations

import logging
import mimetypes
from pathlib import Path
from typing import Optional

from uploaders import BaseUploader

logger = logging.getLogger(__name__)


class GCSUploader(BaseUploader):
    def __init__(
        self,
        bucket: str,
        prefix: str = "",
        credentials_file: Optional[str] = None,
        **_kwargs,
    ):
        self.bucket_name = bucket
        self.prefix = prefix.strip("/")
        self.credentials_file = credentials_file

    def upload(self, source_dir: str) -> None:
        try:
            from google.cloud import storage as gcs_storage
        except ImportError:
            raise ImportError(
                "google-cloud-storage is required for GCS uploads: "
                "pip install google-cloud-storage"
            )

        source = Path(source_dir)
        if not source.is_dir():
            raise FileNotFoundError(f"Source directory does not exist: {source_dir}")

        if self.credentials_file:
            client = gcs_storage.Client.from_service_account_json(self.credentials_file)
        else:
            client = gcs_storage.Client()

        bucket = client.bucket(self.bucket_name)

        uploaded = 0
        for file_path in source.rglob("*"):
            if not file_path.is_file():
                continue

            relative = file_path.relative_to(source).as_posix()
            blob_name = f"{self.prefix}/{relative}" if self.prefix else relative

            content_type = mimetypes.guess_type(str(file_path))[0] or "application/octet-stream"

            blob = bucket.blob(blob_name)
            logger.debug("Uploading %s → gs://%s/%s", relative, self.bucket_name, blob_name)
            blob.upload_from_filename(str(file_path), content_type=content_type)
            uploaded += 1

        logger.info("Uploaded %d files to gs://%s/%s", uploaded, self.bucket_name, self.prefix)
