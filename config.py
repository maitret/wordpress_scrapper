from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field, field_validator, model_validator


DEFAULT_CDN_PATTERNS: list[str] = [
    "cdnjs.cloudflare.com",
    "cdn.jsdelivr.net",
    "ajax.googleapis.com",
    "fonts.googleapis.com",
    "fonts.gstatic.com",
    "unpkg.com",
    "stackpath.bootstrapcdn.com",
    "maxcdn.bootstrapcdn.com",
    "cdn.bootcss.com",
    "code.jquery.com",
    "use.fontawesome.com",
    "kit.fontawesome.com",
    "cdn.datatables.net",
    "cdn.jsdelivr.net",
    "polyfill.io",
    "cdn.ampproject.org",
    "www.google-analytics.com",
    "www.googletagmanager.com",
    "connect.facebook.net",
    "platform.twitter.com",
]

DEFAULT_EXCLUDE_PATTERNS: list[str] = [
    r"/wp-admin/",
    r"/wp-login\.php",
    r"/wp-json/",
    r"/wp-cron\.php",
    r"/xmlrpc\.php",
    r"/feed/?$",
    r"/comments/feed",
    r"\?s=",
    r"\?p=\d+",
    r"/trackback/?$",
    r"/embed/?$",
    r"\?replytocom=",
    r"\?share=",
    r"/wp-content/plugins/.*/readme\.txt",
]

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 WP_Scrapper/1.0"
)


class UploadGitConfig(BaseModel):
    repo_url: str
    branch: str = "main"
    commit_message: str = "Static site update"


class UploadS3Config(BaseModel):
    bucket: str
    prefix: str = ""
    region: str = "us-east-1"
    aws_access_key_id: Optional[str] = None
    aws_secret_access_key: Optional[str] = None


class UploadGCSConfig(BaseModel):
    bucket: str
    prefix: str = ""
    credentials_file: Optional[str] = None


class UploadAzureConfig(BaseModel):
    container: str
    connection_string: Optional[str] = None
    account_name: Optional[str] = None
    account_key: Optional[str] = None


class ScrapeConfig(BaseModel):
    """Main configuration model for WP_Scrapper."""

    # Required
    url: str

    # Output
    output_dir: str = "./webs"

    # URL Rewriting
    new_domain: Optional[str] = None
    use_relative_paths: bool = True

    # Crawling
    max_depth: int = Field(default=0, ge=0, description="0 = infinite")
    concurrency: int = Field(default=1, ge=1, le=20)
    delay: float = Field(default=1.0, ge=0.0)
    user_agent: str = DEFAULT_USER_AGENT

    # Filters
    exclude_patterns: list[str] = Field(default_factory=lambda: list(DEFAULT_EXCLUDE_PATTERNS))
    cdn_patterns: list[str] = Field(default_factory=lambda: list(DEFAULT_CDN_PATTERNS))

    # Download toggles
    download_images: bool = True
    download_css: bool = True
    download_js: bool = True
    download_fonts: bool = True

    # Authentication
    auth_method: Optional[str] = Field(default=None, pattern=r"^(login|cookies)$")
    wp_username: Optional[str] = None
    wp_password: Optional[str] = None
    cookies_file: Optional[str] = None

    # JS Rendering
    use_playwright: bool = False

    # Image optimization
    optimize_images: bool = False
    image_quality: int = Field(default=85, ge=1, le=100)
    convert_to_webp: bool = False

    # Upload
    upload_to: Optional[str] = Field(default=None, pattern=r"^(git|s3|gcs|azure)$")
    upload_config: Optional[dict] = None

    @field_validator("url")
    @classmethod
    def validate_url(cls, v: str) -> str:
        v = v.strip().rstrip("/")
        if not v.startswith(("http://", "https://")):
            raise ValueError("URL must start with http:// or https://")
        return v

    @model_validator(mode="after")
    def validate_auth(self) -> "ScrapeConfig":
        if self.auth_method == "login":
            if not self.wp_username or not self.wp_password:
                raise ValueError("wp_username and wp_password required when auth_method='login'")
        elif self.auth_method == "cookies":
            if not self.cookies_file:
                raise ValueError("cookies_file required when auth_method='cookies'")
        return self

    @model_validator(mode="after")
    def validate_upload(self) -> "ScrapeConfig":
        if self.upload_to and not self.upload_config:
            raise ValueError(f"upload_config required when upload_to='{self.upload_to}'")
        return self

    def get_upload_config(self):
        if not self.upload_to or not self.upload_config:
            return None
        mapping = {
            "git": UploadGitConfig,
            "s3": UploadS3Config,
            "gcs": UploadGCSConfig,
            "azure": UploadAzureConfig,
        }
        return mapping[self.upload_to](**self.upload_config)

    @classmethod
    def from_json_file(cls, path: str) -> "ScrapeConfig":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(**data)

    def merge_cli_args(self, **kwargs) -> "ScrapeConfig":
        """Return new config with non-None CLI args overriding current values."""
        data = self.model_dump()
        for key, value in kwargs.items():
            if value is not None:
                data[key] = value
        return ScrapeConfig(**data)
