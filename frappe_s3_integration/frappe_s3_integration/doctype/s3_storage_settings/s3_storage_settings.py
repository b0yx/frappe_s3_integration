# Copyright (c) 2026, Khalid and contributors
# For license information, please see license.txt

from __future__ import annotations

import string

import boto3
import frappe
from botocore.exceptions import ClientError
from frappe.model.document import Document

SUPPORTED_PATH_PLACEHOLDERS = frozenset({"year", "month", "day", "doctype", "site", "hash", "filename"})
PRIVATE_API_PREFIX = "/api/method/frappe_s3_integration.s3_storage.api.download_private_file"


class S3StorageSettings(Document):
	def validate(self) -> None:
		self.validate_path_settings()

	def validate_path_settings(self) -> None:
		"""Reject path traversal or unknown placeholders in root_folder and folder_path_template."""
		root_folder = (self.root_folder or "").strip()
		if ".." in root_folder.split("/") or ".." in root_folder:
			frappe.throw(frappe._("Root Folder cannot contain path traversal ('..')."))

		template = (self.folder_path_template or "").strip()
		if not template:
			return

		if ".." in template.split("/") or ".." in template:
			frappe.throw(frappe._("Folder Path Template cannot contain path traversal ('..')."))

		try:
			parsed = list(string.Formatter().parse(template))
		except ValueError as e:
			frappe.throw(frappe._("Invalid Folder Path Template syntax: {0}").format(e))

		for _, field_name, _, _ in parsed:
			if field_name is not None and field_name not in SUPPORTED_PATH_PLACEHOLDERS:
				frappe.throw(
					frappe._(
						"Unsupported placeholder '{{{0}}}' in Folder Path Template. "
						"Supported placeholders: {1}"
					).format(field_name, ", ".join(sorted(SUPPORTED_PATH_PLACEHOLDERS)))
				)

	@frappe.whitelist()
	def test_connection(self):
		if not self.bucket_name or not self.access_key_id:
			frappe.throw("يرجى إدخال اسم الـ Bucket ومفاتيح الوصول أولاً.")

		client = boto3.client(
			"s3",
			aws_access_key_id=self.access_key_id,
			aws_secret_access_key=self.get_password("secret_access_key"),
			region_name=self.region or "auto",
			endpoint_url=self.endpoint_url or None,
		)

		try:
			client.head_bucket(Bucket=self.bucket_name)
			frappe.msgprint("تم الاتصال بنجاح بـ S3 Bucket!", indicator="green", alert=True)
		except ClientError as e:
			frappe.throw(f"فشل الاتصال: {e.response['Error']['Message']}")

	@frappe.whitelist()
	def get_storage_stats(self) -> dict[str, int | float]:
		"""Return counts of S3 vs local files and total S3 storage size in MB."""
		frappe.has_permission("S3 Storage Settings", "read", throw=True)

		local_files_count = frappe.db.sql(
			"""
			SELECT COUNT(*)
			FROM `tabFile`
			WHERE is_folder = 0
				AND (file_url LIKE '/files/%' OR file_url LIKE '/private/files/%')
			"""
		)[0][0]

		s3_url_patterns = [f"{PRIVATE_API_PREFIX}%"]
		if self.cdn__public_url:
			s3_url_patterns.append(f"{self.cdn__public_url.strip().rstrip('/')}/%")
		if self.endpoint_url and self.bucket_name:
			s3_url_patterns.append(
				f"{self.endpoint_url.strip().rstrip('/')}/{self.bucket_name.strip()}/%"
			)
		if self.bucket_name:
			s3_url_patterns.append(f"https://{self.bucket_name.strip()}.s3%")

		like_clauses = " OR ".join(["file_url LIKE %s"] * len(s3_url_patterns))
		row = frappe.db.sql(
			f"""
			SELECT COUNT(*) AS cnt, COALESCE(SUM(file_size), 0) AS total_bytes
			FROM `tabFile`
			WHERE is_folder = 0 AND ({like_clauses})
			""",
			tuple(s3_url_patterns),
			as_dict=True,
		)[0]

		s3_files_count = int(row["cnt"] or 0)
		s3_space_saved_mb = round(float(row["total_bytes"] or 0) / (1024 * 1024), 2)

		return {
			"s3_files_count": s3_files_count,
			"local_files_count": int(local_files_count or 0),
			"s3_space_saved_mb": s3_space_saved_mb,
		}
