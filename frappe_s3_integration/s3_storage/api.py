# Copyright (c) 2026, Khalid and contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe.utils import cint

from frappe_s3_integration.s3_storage.file_hooks import extract_s3_key
from frappe_s3_integration.s3_storage.s3_client import S3Client


def _log_private_file_access(file_doc) -> None:
	"""Create an Activity Log entry for private file access."""
	try:
		frappe.get_doc(
			{
				"doctype": "Activity Log",
				"user": frappe.session.user,
				"subject": f"Downloaded private S3 file: {file_doc.file_name}",
				"reference_doctype": "File",
				"reference_name": file_doc.name,
				"status": "Success",
				"ip_address": getattr(frappe.local, "request_ip", None),
			}
		).insert(ignore_permissions=True)
	except Exception:
		frappe.log_error(title="S3 Private File Audit Log Failed", message=frappe.get_traceback())


@frappe.whitelist()
def download_private_file(
	file_name: str,
	key: str | None = None,
	download: str | int | None = None,
) -> None:
	"""Authorize read access on a File document and redirect to a short-lived S3 pre-signed URL."""
	if not file_name:
		frappe.throw(frappe._("Missing required parameter: file_name"), frappe.ValidationError)

	file_doc = frappe.get_doc("File", file_name)
	if not file_doc.has_permission("read"):
		frappe.throw(frappe._("You do not have permission to access this file."), frappe.PermissionError)

	s3 = S3Client()
	stored_key = extract_s3_key(file_doc.file_url, s3_client=s3)
	target_key = stored_key or key

	if key and stored_key and key != stored_key:
		frappe.throw(frappe._("Invalid file key for the requested File record."), frappe.PermissionError)

	if not target_key:
		frappe.throw(frappe._("No S3 object key associated with this file."), frappe.DoesNotExistError)

	disposition = "attachment" if cint(download) else (
		getattr(s3.settings, "private_file_disposition", None) or "inline"
	)
	presigned_url = s3.generate_presigned_url(
		target_key,
		disposition=disposition,
		filename=file_doc.file_name,
	)

	if cint(getattr(s3.settings, "enable_access_audit_log", 0)):
		_log_private_file_access(file_doc)

	frappe.local.response["type"] = "redirect"
	frappe.local.response["location"] = presigned_url
