# Copyright (c) 2026, Khalid and contributors
# For license information, please see license.txt

from __future__ import annotations

import hashlib
import mimetypes
import os

import frappe
from frappe.utils import cint

from frappe_s3_integration.s3_storage.file_hooks import (
	PRIVATE_DOWNLOAD_ENDPOINT,
	build_private_file_url,
	build_s3_key,
	extract_s3_key,
)
from frappe_s3_integration.s3_storage.s3_client import S3Client, is_s3_enabled


def _get_s3_file_names(settings) -> list[str]:
	"""Return File names whose file_url points to S3 (private API, CDN, endpoint, or bucket URL)."""
	patterns = [f"{PRIVATE_DOWNLOAD_ENDPOINT}%"]
	if getattr(settings, "cdn__public_url", None):
		patterns.append(f"{settings.cdn__public_url.strip().rstrip('/')}/%")
	if getattr(settings, "endpoint_url", None) and getattr(settings, "bucket_name", None):
		patterns.append(f"{settings.endpoint_url.strip().rstrip('/')}/{settings.bucket_name.strip()}/%")
	if getattr(settings, "bucket_name", None):
		patterns.append(f"https://{settings.bucket_name.strip()}.s3%")

	like_clauses = " OR ".join(["file_url LIKE %s"] * len(patterns))
	return frappe.db.sql_list(
		f"""
		SELECT name
		FROM `tabFile`
		WHERE is_folder = 0 AND ({like_clauses})
		ORDER BY creation ASC
		""",
		tuple(patterns),
	)


@frappe.whitelist()
def migrate_existing_files() -> dict:
	"""Enqueue a background job to migrate local File records to S3."""
	frappe.has_permission("S3 Storage Settings", "write", throw=True)

	if not is_s3_enabled():
		frappe.throw(frappe._("Please enable S3 Storage and save settings before migrating files."))

	frappe.enqueue(
		"frappe_s3_integration.s3_storage.migration.run_migration_job",
		queue="long",
		timeout=3600,
		job_id="frappe_s3_integration_migrate_files",
		deduplicate=True,
	)

	return {"status": "queued", "message": frappe._("File migration to S3 has been queued in the background.")}


@frappe.whitelist()
def migrate_s3_to_local() -> dict:
	"""Enqueue a background job to migrate S3 File records back to local disk."""
	frappe.has_permission("S3 Storage Settings", "write", throw=True)

	frappe.enqueue(
		"frappe_s3_integration.s3_storage.migration.run_s3_to_local_job",
		queue="long",
		timeout=3600,
		job_id="frappe_s3_integration_migrate_s3_to_local",
		deduplicate=True,
	)

	return {"status": "queued", "message": frappe._("Rollback migration (S3 to Local) has been queued.")}


def run_migration_job(batch_size: int = 100) -> dict[str, int]:
	"""Migrate all local File records (/files/ and /private/files/) to S3 in batches."""
	if not is_s3_enabled():
		return {"total": 0, "migrated": 0, "skipped": 0, "failed": 0}

	file_names: list[str] = frappe.get_all(
		"File",
		filters={"is_folder": 0},
		or_filters=[
			["file_url", "like", "/files/%"],
			["file_url", "like", "/private/files/%"],
		],
		pluck="name",
		order_by="creation asc",
	)

	total = len(file_names)
	migrated = 0
	skipped = 0
	failed = 0

	if total == 0:
		frappe.publish_progress(100, title="Migrating Files to S3", description="No local files to migrate.")
		return {"total": 0, "migrated": 0, "skipped": 0, "failed": 0}

	s3 = S3Client()
	delete_local = cint(getattr(s3.settings, "delete_local_after_migration", 0))

	for start in range(0, total, batch_size):
		batch = file_names[start : start + batch_size]
		for idx, name in enumerate(batch, start=start + 1):
			try:
				file_doc = frappe.get_doc("File", name)
				local_path = file_doc.get_full_path()
				if not local_path or not os.path.isfile(local_path):
					skipped += 1
					continue

				if not getattr(file_doc, "content_hash", None):
					h = hashlib.sha256()
					with open(local_path, "rb") as hf:
						for chunk in iter(lambda: hf.read(65536), b""):
							h.update(chunk)
					file_doc.content_hash = h.hexdigest()

				content_type = (
					getattr(file_doc, "content_type", None)
					or mimetypes.guess_type(file_doc.file_name or "")[0]
					or "application/octet-stream"
				)
				is_public = not cint(file_doc.is_private)
				key = build_s3_key(file_doc, settings=s3.settings)

				with open(local_path, "rb") as f:
					s3.upload_stream(key=key, file_obj=f, content_type=content_type, is_public=is_public)

				new_url = s3.get_public_url(key) if is_public else build_private_file_url(file_doc.name, key)
				frappe.db.set_value("File", file_doc.name, "file_url", new_url, update_modified=False)

				if delete_local and os.path.isfile(local_path):
					os.remove(local_path)

				migrated += 1
			except Exception:
				failed += 1
				frappe.log_error(
					title=f"S3 Migration Failed: {name}",
					message=frappe.get_traceback(),
				)

			percent = int((idx / total) * 100)
			frappe.publish_progress(
				percent,
				title="Migrating Files to S3",
				description=f"Processed {idx} of {total} files ({migrated} migrated, {skipped} skipped, {failed} failed)",
			)

		frappe.db.commit()

	return {"total": total, "migrated": migrated, "skipped": skipped, "failed": failed}


def run_s3_to_local_job(batch_size: int = 100) -> dict[str, int]:
	"""Migrate S3-stored File records back to Frappe's local filesystem."""
	s3 = S3Client()
	file_names = _get_s3_file_names(s3.settings)

	total = len(file_names)
	migrated = 0
	skipped = 0
	failed = 0

	if total == 0:
		frappe.publish_progress(100, title="Migrating S3 to Local", description="No S3 files to migrate.")
		return {"total": 0, "migrated": 0, "skipped": 0, "failed": 0}

	for start in range(0, total, batch_size):
		batch = file_names[start : start + batch_size]
		for idx, name in enumerate(batch, start=start + 1):
			try:
				file_doc = frappe.get_doc("File", name)
				key = extract_s3_key(file_doc.file_url, s3_client=s3)
				if not key:
					skipped += 1
					continue

				content = s3.download_bytes(key)
				file_doc._content = content
				result = file_doc.save_file_on_filesystem()
				frappe.db.set_value("File", file_doc.name, "file_url", result["file_url"], update_modified=False)
				migrated += 1
			except Exception:
				failed += 1
				frappe.log_error(
					title=f"S3 Rollback Migration Failed: {name}",
					message=frappe.get_traceback(),
				)

			percent = int((idx / total) * 100)
			frappe.publish_progress(
				percent,
				title="Migrating S3 to Local",
				description=f"Processed {idx} of {total} files ({migrated} restored, {skipped} skipped, {failed} failed)",
			)

		frappe.db.commit()

	return {"total": total, "migrated": migrated, "skipped": skipped, "failed": failed}


@frappe.whitelist()
def verify_s3_integrity(delete_orphans: int | bool = False) -> dict:
	"""Check for missing S3 objects referenced by File records and orphaned S3 objects."""
	frappe.has_permission("S3 Storage Settings", "write", throw=True)

	s3 = S3Client()
	file_names = _get_s3_file_names(s3.settings)

	referenced_keys: set[str] = set()
	missing_in_s3: list[dict[str, str]] = []

	for name in file_names:
		file_doc = frappe.get_doc("File", name)
		key = extract_s3_key(file_doc.file_url, s3_client=s3)
		if not key:
			continue
		referenced_keys.add(key)
		if not s3.object_exists(key):
			missing_in_s3.append({"name": file_doc.name, "file_name": file_doc.file_name, "key": key})

	prefix = (getattr(s3.settings, "root_folder", None) or "").strip("/")
	all_s3_keys = s3.list_objects(prefix=prefix)
	orphaned_in_s3 = [k for k in all_s3_keys if k not in referenced_keys]

	deleted_orphans = 0
	if cint(delete_orphans):
		for key in orphaned_in_s3:
			s3.delete_object(key)
			deleted_orphans += 1

	return {
		"checked_files": len(file_names),
		"missing_in_s3": missing_in_s3,
		"orphaned_in_s3": orphaned_in_s3,
		"deleted_orphans": deleted_orphans,
	}


def scheduled_auto_migrate() -> None:
	"""Hourly scheduler hook: migrate any local files to S3 if auto_migrate_local_files is enabled."""
	if not is_s3_enabled():
		return
	if not cint(frappe.db.get_single_value("S3 Storage Settings", "auto_migrate_local_files")):
		return
	run_migration_job()
