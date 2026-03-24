"""Upload scraped site to Amazon S3."""

from __future__ import annotations

import logging
import mimetypes
from pathlib import Path
from typing import Optional

from uploaders import BaseUploader

logger = logging.getLogger(__name__)


class S3Uploader(BaseUploader):
    def __init__(
        self,
        bucket: str,
        prefix: str = "",
        region: str = "us-east-1",
        aws_access_key_id: Optional[str] = None,
        aws_secret_access_key: Optional[str] = None,
        **_kwargs,
    ):
        self.bucket = bucket
        self.prefix = prefix.strip("/")
        self.region = region
        self.aws_access_key_id = aws_access_key_id
        self.aws_secret_access_key = aws_secret_access_key

    def upload(self, source_dir: str) -> None:
        try:
            import boto3
        except ImportError:
            raise ImportError("boto3 is required for S3 uploads: pip install boto3")

        source = Path(source_dir)
        if not source.is_dir():
            raise FileNotFoundError(f"Source directory does not exist: {source_dir}")

        session_kwargs: dict = {"region_name": self.region}
        if self.aws_access_key_id and self.aws_secret_access_key:
            session_kwargs["aws_access_key_id"] = self.aws_access_key_id
            session_kwargs["aws_secret_access_key"] = self.aws_secret_access_key

        session = boto3.Session(**session_kwargs)
        s3 = session.client("s3")

        uploaded = 0
        for file_path in source.rglob("*"):
            if not file_path.is_file():
                continue

            relative = file_path.relative_to(source).as_posix()
            key = f"{self.prefix}/{relative}" if self.prefix else relative

            content_type = mimetypes.guess_type(str(file_path))[0] or "application/octet-stream"

            logger.debug("Uploading %s → s3://%s/%s", relative, self.bucket, key)
            s3.upload_file(
                str(file_path),
                self.bucket,
                key,
                ExtraArgs={"ContentType": content_type},
            )
            uploaded += 1

        logger.info("Uploaded %d files to s3://%s/%s", uploaded, self.bucket, self.prefix)
