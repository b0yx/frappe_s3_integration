# Copyright (c) 2026, Khalid and contributors
# For license information, please see license.txt

from __future__ import annotations

import os
from io import BytesIO
from typing import IO

import boto3
import frappe
from boto3.s3.transfer import TransferConfig
from botocore.config import Config
from botocore.exceptions import ClientError

MULTIPART_THRESHOLD = 8 * 1024 * 1024  # 8 MB


def _get_conf_override(conf_key: str, env_key: str) -> str | None:
	"""Read an optional override from site_config.json (`s3_storage`) or environment variables."""
	s3_conf = frappe.conf.get("s3_storage") or {}
	if isinstance(s3_conf, dict) and s3_conf.get(conf_key):
		return str(s3_conf[conf_key]).strip()
	env_val = os.environ.get(env_key)
	return env_val.strip() if env_val else None


def is_s3_enabled() -> bool:
	"""Return True if S3 Storage Settings is enabled (or overridden in site_config/env)."""
	conf_enabled = _get_conf_override("enabled", "FRAPPE_S3_ENABLED")
	if conf_enabled is not None:
		return conf_enabled.lower() in ("1", "true", "yes")
	return bool(frappe.db.get_single_value("S3 Storage Settings", "enable_s3_storage"))


class S3Client:
	"""Production S3 client wrapping boto3 with retries, streaming multipart, SSE, and URL caching."""

	DEFAULT_PRESIGNED_EXPIRY = 3600

	def __init__(self, settings=None) -> None:
		self.settings = settings or frappe.get_cached_doc("S3 Storage Settings")

		self.bucket_name: str = (
			_get_conf_override("bucket_name", "FRAPPE_S3_BUCKET")
			or (self.settings.bucket_name or "").strip()
		)
		self.region: str = (
			_get_conf_override("region", "FRAPPE_S3_REGION")
			or (self.settings.region or "").strip()
			or "auto"
		)
		self.endpoint_url: str | None = (
			_get_conf_override("endpoint_url", "FRAPPE_S3_ENDPOINT_URL")
			or (self.settings.endpoint_url or "").strip()
			or None
		)
		self.cdn_url: str | None = (
			_get_conf_override("cdn_url", "FRAPPE_S3_CDN_URL")
			or (self.settings.cdn__public_url or "").strip()
			or None
		)
		self.presigned_url_expiry: int = (
			int(self.settings.presigned_url_expiry)
			if self.settings.presigned_url_expiry
			else self.DEFAULT_PRESIGNED_EXPIRY
		)

		if not self.bucket_name:
			frappe.throw(frappe._("S3 Bucket Name is not configured in S3 Storage Settings."))

		access_key = (
			_get_conf_override("access_key_id", "FRAPPE_S3_ACCESS_KEY_ID")
			or self.settings.access_key_id
		)
		secret_key = (
			_get_conf_override("secret_access_key", "FRAPPE_S3_SECRET_ACCESS_KEY")
			or self.settings.get_password("secret_access_key", raise_exception=False)
		)

		self.client = boto3.client(
			"s3",
			aws_access_key_id=access_key,
			aws_secret_access_key=secret_key,
			region_name=self.region,
			endpoint_url=self.endpoint_url,
			config=Config(
				signature_version="s3v4",
				retries={"max_attempts": 3, "mode": "adaptive"},
			),
		)
		self.transfer_config = TransferConfig(
			multipart_threshold=MULTIPART_THRESHOLD,
			multipart_chunksize=MULTIPART_THRESHOLD,
		)

	def _build_upload_extra_args(
		self,
		content_type: str | None = None,
		is_public: bool = False,
	) -> dict:
		"""Build boto3 ExtraArgs for ContentType, ACL, and Server-Side Encryption."""
		extra: dict = {}
		if content_type:
			extra["ContentType"] = content_type

		# AWS S3 supports object-level ACLs; R2/MinIO manage public access at bucket/CDN level.
		if is_public and not self.endpoint_url:
			extra["ACL"] = "public-read"

		encryption = (getattr(self.settings, "encryption_type", None) or "None").strip()
		if encryption == "AES256 (SSE-S3)":
			extra["ServerSideEncryption"] = "AES256"
		elif encryption == "aws:kms (SSE-KMS)":
			extra["ServerSideEncryption"] = "aws:kms"
			kms_key = (getattr(self.settings, "kms_key_id", None) or "").strip()
			if kms_key:
				extra["SSEKMSKeyId"] = kms_key

		return extra

	def upload_bytes(
		self,
		key: str,
		content: bytes,
		content_type: str | None = None,
		is_public: bool = False,
	) -> str:
		"""Upload raw bytes to S3 (streaming via multipart for large payloads) and return the key."""
		if len(content) >= MULTIPART_THRESHOLD:
			return self.upload_stream(
				key=key,
				file_obj=BytesIO(content),
				content_type=content_type,
				is_public=is_public,
			)

		extra = self._build_upload_extra_args(content_type=content_type, is_public=is_public)
		self.client.put_object(Bucket=self.bucket_name, Key=key, Body=content, **extra)
		return key

	def upload_stream(
		self,
		key: str,
		file_obj: IO[bytes],
		content_type: str | None = None,
		is_public: bool = False,
	) -> str:
		"""Stream a file-like object to S3 using TransferConfig multipart uploads."""
		extra = self._build_upload_extra_args(content_type=content_type, is_public=is_public)
		self.client.upload_fileobj(
			file_obj,
			self.bucket_name,
			key,
			ExtraArgs=extra or None,
			Config=self.transfer_config,
		)
		return key

	def download_bytes(self, key: str) -> bytes:
		"""Download an object's bytes from S3."""
		buf = BytesIO()
		self.client.download_fileobj(self.bucket_name, key, buf)
		return buf.getvalue()

	def object_exists(self, key: str) -> bool:
		"""Return True if the object key exists in S3."""
		if not key:
			return False
		try:
			self.client.head_object(Bucket=self.bucket_name, Key=key)
			return True
		except ClientError:
			return False

	def list_objects(self, prefix: str = "") -> list[str]:
		"""List all object keys in the bucket under the given prefix."""
		keys: list[str] = []
		paginator = self.client.get_paginator("list_objects_v2")
		paginate_kwargs: dict = {"Bucket": self.bucket_name}
		if prefix:
			paginate_kwargs["Prefix"] = prefix
		for page in paginator.paginate(**paginate_kwargs):
			for obj in page.get("Contents") or []:
				keys.append(obj["Key"])
		return keys

	def delete_object(self, key: str) -> None:
		"""Delete an object from S3 by its key."""
		if not key:
			return
		self.client.delete_object(Bucket=self.bucket_name, Key=key)

	def generate_presigned_url(
		self,
		key: str,
		expiry: int | None = None,
		disposition: str | None = None,
		filename: str | None = None,
		use_cache: bool = True,
	) -> str:
		"""Generate (and optionally cache) a temporary pre-signed GET URL for a private S3 object."""
		ttl = int(expiry) if expiry is not None else self.presigned_url_expiry
		disp = disposition or getattr(self.settings, "private_file_disposition", None) or "inline"

		cache_key = f"s3_presigned:{self.bucket_name}:{key}:{ttl}:{disp}:{filename or ''}"
		if use_cache and ttl > 60:
			cached = frappe.cache.get_value(cache_key)
			if cached:
				return cached

		params: dict = {"Bucket": self.bucket_name, "Key": key}
		if disp in ("inline", "attachment"):
			if disp == "attachment" and filename:
				safe_name = filename.replace('"', "")
				params["ResponseContentDisposition"] = f'attachment; filename="{safe_name}"'
			else:
				params["ResponseContentDisposition"] = disp

		url = self.client.generate_presigned_url(
			"get_object",
			Params=params,
			ExpiresIn=ttl,
		)

		if use_cache and ttl > 60:
			frappe.cache.set_value(cache_key, url, expires_in_sec=max(ttl - 30, 1))

		return url

	def get_public_url(self, key: str) -> str:
		"""Return the direct public or CDN URL for a public S3 object."""
		clean_key = key.lstrip("/")
		if self.cdn_url:
			return f"{self.cdn_url.rstrip('/')}/{clean_key}"
		if self.endpoint_url:
			return f"{self.endpoint_url.rstrip('/')}/{self.bucket_name}/{clean_key}"
		if self.region and self.region != "auto":
			return f"https://{self.bucket_name}.s3.{self.region}.amazonaws.com/{clean_key}"
		return f"https://{self.bucket_name}.s3.amazonaws.com/{clean_key}"
