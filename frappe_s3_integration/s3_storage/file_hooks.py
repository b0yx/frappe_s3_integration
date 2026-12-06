# Copyright (c) 2026, Khalid and contributors
# For license information, please see license.txt

from __future__ import annotations

import hashlib
import mimetypes
import os
import re
from urllib.parse import parse_qs, quote, unquote, urlparse

import frappe
from frappe.utils import cint, now_datetime

from frappe_s3_integration.s3_storage.s3_client import S3Client, is_s3_enabled

PRIVATE_DOWNLOAD_ENDPOINT = "/api/method/frappe_s3_integration.s3_storage.api.download_private_file"
DEFAULT_PATH_TEMPLATE = "{year}/{month}/{day}/{filename}"


def _sanitize_segment(value: str, default: str = "general") -> str:
	"""Sanitize a string into a safe S3 key path segment."""
	cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", (value or "").strip())
	return cleaned.strip("_.") or default


def _parse_list(raw: str | None) -> list[str]:
	"""Parse comma-separated or newline-separated values into a clean list."""
	if not raw:
		return []
	parts = re.split(r"[,\n]+", raw)
	return [p.strip() for p in parts if p.strip()]


def build_s3_key(file_doc, settings=None, content: bytes | None = None) -> str:
	"""Build a collision-safe S3 key using root_folder and folder_path_template."""
	settings = settings or frappe.get_cached_doc("S3 Storage Settings")

	site = _sanitize_segment(getattr(frappe.local, "site", None) or "default", default="default")
	doctype = _sanitize_segment(
		(getattr(file_doc, "attached_to_doctype", None) or "general").lower(),
		default="general",
	)
	dt = now_datetime()

	content_hash = getattr(file_doc, "content_hash", None)
	if not content_hash and content is not None:
		content_hash = hashlib.sha256(content).hexdigest()
	hash8 = (content_hash or hashlib.sha256(os.urandom(16)).hexdigest())[:8]

	raw_name = os.path.basename((getattr(file_doc, "file_name", None) or "file").lstrip("/"))
	filename = _sanitize_segment(raw_name, default="file")

	template = (getattr(settings, "folder_path_template", None) or "").strip() or DEFAULT_PATH_TEMPLATE
	if "{filename}" not in template:
		template = f"{template.rstrip('/')}/{{filename}}"

	formatted_path = template.format(
		year=f"{dt.year:04d}",
		month=f"{dt.month:02d}",
		day=f"{dt.day:02d}",
		doctype=doctype,
		site=site,
		hash=hash8,
		filename=filename,
	)

	root_folder = (getattr(settings, "root_folder", None) or "").strip("/")
	full_path = f"{root_folder}/{formatted_path}" if root_folder else formatted_path
	return re.sub(r"/+", "/", full_path).strip("/")


def should_upload_to_s3(file_doc, settings, content_bytes: bytes) -> bool:
	"""Evaluate S3 Storage Settings upload rules to decide if the file should go to S3."""
	if not (cint(getattr(settings, "enable_s3_storage", 0)) or is_s3_enabled()):
		return False

	upload_scope = (getattr(settings, "upload_scope", None) or "All DocTypes").strip()
	doctype_list = set(_parse_list(getattr(settings, "doctype_list", None)))
	attached_doctype = (getattr(file_doc, "attached_to_doctype", None) or "").strip()

	if upload_scope == "Include Specific DocTypes":
		if attached_doctype not in doctype_list:
			return False
	elif upload_scope == "Exclude Specific DocTypes":
		if attached_doctype in doctype_list:
			return False

	min_size_kb = cint(getattr(settings, "min_file_size_kb", 0) or 0)
	if min_size_kb > 0 and (len(content_bytes) / 1024.0) < min_size_kb:
		return False

	ext = os.path.splitext(getattr(file_doc, "file_name", None) or "")[1].lstrip(".").lower()

	ignored_exts = {e.lstrip(".").lower() for e in _parse_list(getattr(settings, "ignored_extensions", None))}
	if ext and ext in ignored_exts:
		return False

	allowed_exts = {e.lstrip(".").lower() for e in _parse_list(getattr(settings, "allowed_extensions", None))}
	if allowed_exts and ext not in allowed_exts:
		return False

	return True


def build_private_file_url(file_name: str, key: str) -> str:
	"""Build the Frappe API URL used to serve private S3 files via pre-signed redirects."""
	return f"{PRIVATE_DOWNLOAD_ENDPOINT}?file_name={quote(str(file_name), safe='')}&key={quote(key, safe='')}"


def extract_s3_key(file_url: str | None, s3_client: S3Client | None = None) -> str | None:
	"""Extract the S3 object key from either a private API URL or a public/CDN URL."""
	if not file_url:
		return None

	if file_url.startswith("/files/") or file_url.startswith("/private/files/"):
		return None

	parsed = urlparse(file_url)

	if PRIVATE_DOWNLOAD_ENDPOINT in parsed.path:
		qs = parse_qs(parsed.query)
		keys = qs.get("key")
		if keys and keys[0]:
			return unquote(keys[0])
		return None

	if parsed.scheme in ("http", "https"):
		path = unquote(parsed.path).lstrip("/")
		if not path:
			return None

		if s3_client:
			host = (parsed.netloc or "").lower()
			if s3_client.cdn_url:
				cdn_parsed = urlparse(s3_client.cdn_url)
				if host != (cdn_parsed.netloc or "").lower():
					return None
				cdn_path = cdn_parsed.path.strip("/")
				if cdn_path and path.startswith(f"{cdn_path}/"):
					return path[len(cdn_path) + 1 :]
				return path

			if s3_client.endpoint_url:
				ep_parsed = urlparse(s3_client.endpoint_url)
				if host != (ep_parsed.netloc or "").lower():
					return None
				if path.startswith(f"{s3_client.bucket_name}/"):
					return path[len(s3_client.bucket_name) + 1 :]
				return path

			if not host.startswith(f"{s3_client.bucket_name.lower()}.s3"):
				return None

		return path

	return None


def upload_to_s3(file_doc) -> dict:
	"""Frappe `write_file` hook: upload file content to S3 or fall back to local disk."""
	settings = frappe.get_cached_doc("S3 Storage Settings")

	content = getattr(file_doc, "_content", None)
	if content is None:
		content = file_doc.get_content()
	if isinstance(content, str):
		content = content.encode("utf-8")

	if not should_upload_to_s3(file_doc, settings, content):
		return file_doc.save_file_on_filesystem()

	content_type = (
		getattr(file_doc, "content_type", None)
		or mimetypes.guess_type(file_doc.file_name or "")[0]
		or "application/octet-stream"
	)
	is_public = not cint(file_doc.is_private)
	key = build_s3_key(file_doc, settings=settings, content=content)

	try:
		s3 = S3Client(settings=settings)
		s3.upload_bytes(key=key, content=content, content_type=content_type, is_public=is_public)
	except Exception as exc:
		if cint(getattr(settings, "fallback_to_local_on_error", 1)):
			frappe.log_error(
				title="S3 Upload Failed - Falling Back to Local",
				message=frappe.get_traceback(),
			)
			return file_doc.save_file_on_filesystem()
		frappe.log_error(title="S3 Upload Failed", message=frappe.get_traceback())
		frappe.throw(frappe._("Failed to upload file to S3: {0}").format(exc), frappe.ValidationError)

	if is_public:
		file_doc.file_url = s3.get_public_url(key)
	else:
		if not file_doc.name:
			file_doc.set_new_name()
		file_doc.file_url = build_private_file_url(file_doc.name or "", key)

	return {"file_name": file_doc.file_name, "file_url": file_doc.file_url}


def delete_from_s3(file_doc, only_thumbnail: bool = False) -> None:
	"""Frappe `delete_file_data_content` hook: delete S3 object or local file safely."""
	file_url = getattr(file_doc, "file_url", None) or ""
	thumbnail_url = getattr(file_doc, "thumbnail_url", None) or ""

	if only_thumbnail:
		if thumbnail_url.startswith(("/files/", "/private/files/")):
			file_doc.delete_file_from_filesystem(only_thumbnail=True)

		# Frappe clears content_hash on remote File records, so on_trash calls
		# delete_file_data_content(only_thumbnail=True). Delete from S3 if no other File shares the URL.
		if getattr(file_doc, "content_hash", None) or file_url.startswith(("/files/", "/private/files/")):
			return
		if frappe.db.exists("File", {"file_url": file_url, "name": ("!=", file_doc.name)}):
			return

	if file_url.startswith(("/files/", "/private/files/")):
		file_doc.delete_file_from_filesystem(only_thumbnail=False)
		return

	if not is_s3_enabled():
		return

	settings = frappe.get_cached_doc("S3 Storage Settings")
	if not cint(getattr(settings, "delete_from_s3_on_delete", 1)):
		return

	try:
		s3 = S3Client(settings=settings)
		key = extract_s3_key(file_url, s3_client=s3)
		if key:
			s3.delete_object(key)
		if thumbnail_url and not thumbnail_url.startswith(("/files/", "/private/files/")):
			thumb_key = extract_s3_key(thumbnail_url, s3_client=s3)
			if thumb_key and thumb_key != key:
				s3.delete_object(thumb_key)
	except Exception:
		frappe.log_error(
			title="S3 File Deletion Failed",
			message=frappe.get_traceback(),
		)
