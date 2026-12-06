# Copyright (c) 2026, Khalid and contributors
# For license information, please see license.txt

from __future__ import annotations

from unittest.mock import patch

import boto3
import frappe
from botocore.exceptions import ClientError
from frappe.tests import IntegrationTestCase
from moto import mock_aws

from frappe_s3_integration.s3_storage.api import download_private_file
from frappe_s3_integration.s3_storage.file_hooks import build_s3_key, extract_s3_key
from frappe_s3_integration.s3_storage.s3_client import S3Client


class TestS3Storage(IntegrationTestCase):
	TEST_BUCKET = "test-frappe-bucket"
	TEST_REGION = "us-east-1"

	def setUp(self) -> None:
		super().setUp()
		self.mock = mock_aws()
		self.mock.start()
		self.addCleanup(self.mock.stop)

		self.s3_raw = boto3.client("s3", region_name=self.TEST_REGION)
		self.s3_raw.create_bucket(Bucket=self.TEST_BUCKET)

		self._configure_settings(enable_s3_storage=1)

	def tearDown(self) -> None:
		frappe.set_user("Administrator")
		self._configure_settings(enable_s3_storage=0)
		super().tearDown()

	def _configure_settings(
		self,
		enable_s3_storage: int = 1,
		endpoint_url: str = "",
		cdn_url: str = "",
		presigned_url_expiry: int = 300,
		root_folder: str = "",
		folder_path_template: str = "{year}/{month}/{day}/{filename}",
		upload_scope: str = "All DocTypes",
		doctype_list: str = "",
		min_file_size_kb: int = 0,
		allowed_extensions: str = "",
		ignored_extensions: str = "",
		delete_from_s3_on_delete: int = 1,
		fallback_to_local_on_error: int = 1,
		delete_local_after_migration: int = 0,
		auto_migrate_local_files: int = 0,
		encryption_type: str = "None",
		kms_key_id: str = "",
		private_file_disposition: str = "inline",
		enable_access_audit_log: int = 0,
	) -> None:
		settings = frappe.get_doc("S3 Storage Settings")
		settings.enable_s3_storage = enable_s3_storage
		settings.bucket_name = self.TEST_BUCKET
		settings.region = self.TEST_REGION
		settings.endpoint_url = endpoint_url
		settings.access_key_id = "test-access-key"
		settings.secret_access_key = "test-secret-key"
		settings.cdn__public_url = cdn_url
		settings.presigned_url_expiry = presigned_url_expiry
		settings.root_folder = root_folder
		settings.folder_path_template = folder_path_template
		settings.upload_scope = upload_scope
		settings.doctype_list = doctype_list
		settings.min_file_size_kb = min_file_size_kb
		settings.allowed_extensions = allowed_extensions
		settings.ignored_extensions = ignored_extensions
		settings.delete_from_s3_on_delete = delete_from_s3_on_delete
		settings.fallback_to_local_on_error = fallback_to_local_on_error
		settings.delete_local_after_migration = delete_local_after_migration
		settings.auto_migrate_local_files = auto_migrate_local_files
		settings.encryption_type = encryption_type
		settings.kms_key_id = kms_key_id
		settings.private_file_disposition = private_file_disposition
		settings.enable_access_audit_log = enable_access_audit_log
		settings.save(ignore_permissions=True)
		frappe.clear_cache(doctype="S3 Storage Settings")

	def _create_file(
		self,
		file_name: str,
		content: bytes,
		is_private: int = 0,
		attached_to_doctype: str | None = None,
		attached_to_name: str | None = None,
	):
		file_doc = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": file_name,
				"content": content,
				"is_private": is_private,
				"attached_to_doctype": attached_to_doctype,
				"attached_to_name": attached_to_name,
			}
		)
		file_doc.insert(ignore_permissions=True)
		return file_doc

	def test_public_file_upload(self) -> None:
		content = b"hello public s3 world"
		file_doc = self._create_file(
			file_name="public_doc.txt",
			content=content,
			is_private=0,
			attached_to_doctype="User",
			attached_to_name="Administrator",
		)

		expected_prefix = f"https://{self.TEST_BUCKET}.s3.{self.TEST_REGION}.amazonaws.com/"
		self.assertTrue(file_doc.file_url.startswith(expected_prefix), file_doc.file_url)

		key = extract_s3_key(file_doc.file_url, S3Client())
		self.assertIsNotNone(key)

		obj = self.s3_raw.get_object(Bucket=self.TEST_BUCKET, Key=key)
		self.assertEqual(obj["Body"].read(), content)

		acl = self.s3_raw.get_object_acl(Bucket=self.TEST_BUCKET, Key=key)
		grants = [g["Permission"] for g in acl["Grants"]]
		self.assertIn("READ", grants)

	def test_private_file_upload(self) -> None:
		content = b"top secret private payload"
		file_doc = self._create_file(
			file_name="secret_report.pdf",
			content=content,
			is_private=1,
			attached_to_doctype="User",
			attached_to_name="Administrator",
		)

		self.assertTrue(
			file_doc.file_url.startswith(
				"/api/method/frappe_s3_integration.s3_storage.api.download_private_file?file_name="
			),
			file_doc.file_url,
		)

		key = extract_s3_key(file_doc.file_url, S3Client())
		self.assertIsNotNone(key)

		obj = self.s3_raw.get_object(Bucket=self.TEST_BUCKET, Key=key)
		self.assertEqual(obj["Body"].read(), content)

	def test_custom_path_templates(self) -> None:
		self._configure_settings(
			root_folder="/erp-attachments/",
			folder_path_template="{site}/{doctype}/{year}/{month}/{day}/{hash}_{filename}",
		)
		dummy = frappe._dict(
			attached_to_doctype="Sales Invoice",
			file_name="My Invoice (2026).pdf",
			content_hash="abcdef1234567890",
		)
		key = build_s3_key(dummy, content=b"data")
		pattern = r"^erp-attachments/[A-Za-z0-9._-]+/sales_invoice/\d{4}/\d{2}/\d{2}/abcdef12_My_Invoice_2026_.pdf$"
		self.assertRegex(key, pattern)

		# Omitting {filename} automatically appends /{filename}
		self._configure_settings(
			root_folder="backups",
			folder_path_template="{year}/{month}/",
		)
		key_auto = build_s3_key(dummy, content=b"data")
		self.assertRegex(key_auto, r"^backups/\d{4}/\d{2}/My_Invoice_2026_.pdf$")

	def test_invalid_template_validation(self) -> None:
		settings = frappe.get_doc("S3 Storage Settings")
		settings.folder_path_template = "{year}/{unknown_placeholder}/{filename}"
		with self.assertRaises(frappe.ValidationError):
			settings.save(ignore_permissions=True)

		settings.folder_path_template = "{year}/../{filename}"
		with self.assertRaises(frappe.ValidationError):
			settings.save(ignore_permissions=True)

		settings.folder_path_template = "{year}/{filename}"
		settings.root_folder = "../escape"
		with self.assertRaises(frappe.ValidationError):
			settings.save(ignore_permissions=True)

	def test_upload_rules_doctype_scope(self) -> None:
		self._configure_settings(
			upload_scope="Include Specific DocTypes",
			doctype_list="User, Sales Invoice",
		)
		included_doc = self._create_file(
			file_name="included.txt",
			content=b"go to s3",
			attached_to_doctype="User",
			attached_to_name="Administrator",
		)
		excluded_doc = self._create_file(
			file_name="not_included.txt",
			content=b"stay local",
			attached_to_doctype="ToDo",
			attached_to_name="TODO-001",
		)
		self.assertTrue(included_doc.file_url.startswith("https://"))
		self.assertTrue(excluded_doc.file_url.startswith("/files/"))
		excluded_doc.delete(ignore_permissions=True)

		self._configure_settings(
			upload_scope="Exclude Specific DocTypes",
			doctype_list="ToDo",
		)
		blocked_doc = self._create_file(
			file_name="blocked.txt",
			content=b"stay local 2",
			attached_to_doctype="ToDo",
			attached_to_name="TODO-002",
		)
		allowed_doc = self._create_file(
			file_name="allowed.txt",
			content=b"go to s3 2",
			attached_to_doctype="User",
			attached_to_name="Administrator",
		)
		self.assertTrue(blocked_doc.file_url.startswith("/files/"))
		self.assertTrue(allowed_doc.file_url.startswith("https://"))
		blocked_doc.delete(ignore_permissions=True)

	def test_upload_rules_size_and_extensions(self) -> None:
		self._configure_settings(
			min_file_size_kb=1,
			allowed_extensions="csv, txt",
			ignored_extensions="svg, ico",
		)

		small_csv = self._create_file(file_name="tiny.csv", content=b"tiny")
		self.assertTrue(small_csv.file_url.startswith("/files/"))
		small_csv.delete(ignore_permissions=True)

		large_bin = self._create_file(file_name="large.bin", content=b"x" * 2048)
		self.assertTrue(large_bin.file_url.startswith("/files/"))
		large_bin.delete(ignore_permissions=True)

		large_csv = self._create_file(file_name="large.CSV", content=b"x" * 2048)
		self.assertTrue(large_csv.file_url.startswith("https://"))

		self._configure_settings(ignored_extensions="svg")
		svg_doc = self._create_file(file_name="icon.svg", content=b"<svg></svg>")
		self.assertTrue(svg_doc.file_url.startswith("/files/"))
		svg_doc.delete(ignore_permissions=True)

	def test_presigned_url_and_custom_cdn_behavior(self) -> None:
		s3 = S3Client()
		key = "site.local/general/2026/12/12345678_sample.txt"
		s3.upload_bytes(key=key, content=b"presigned content", content_type="text/plain", is_public=False)

		presigned = s3.generate_presigned_url(key, expiry=120)
		self.assertIn(self.TEST_BUCKET, presigned)
		self.assertIn("X-Amz-Signature", presigned)

		self._configure_settings(
			enable_s3_storage=1,
			endpoint_url="https://account-id.r2.cloudflarestorage.com",
			cdn_url="https://cdn.example.com",
		)
		r2_client = S3Client()
		with patch.object(r2_client.client, "put_object") as mock_put:
			r2_client.upload_bytes(key=key, content=b"r2 bytes", content_type="text/plain", is_public=True)
			mock_put.assert_called_once()
			_, kwargs = mock_put.call_args
			self.assertNotIn("ACL", kwargs)

		self.assertEqual(r2_client.get_public_url(key), f"https://cdn.example.com/{key}")

	def test_private_file_permission_enforcement(self) -> None:
		file_doc = self._create_file(
			file_name="restricted.txt",
			content=b"restricted",
			is_private=1,
			attached_to_doctype="User",
			attached_to_name="Administrator",
		)

		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			download_private_file(file_doc.name)

		frappe.set_user("Administrator")
		download_private_file(file_doc.name)
		self.assertEqual(frappe.local.response.get("type"), "redirect")
		self.assertIn(self.TEST_BUCKET, frappe.local.response.get("location", ""))
		self.assertIn("X-Amz-Signature", frappe.local.response.get("location", ""))

	def test_deletion_sync_and_retention_flag(self) -> None:
		pub_doc = self._create_file(file_name="del_pub.txt", content=b"pub", is_private=0)
		priv_doc = self._create_file(file_name="del_priv.txt", content=b"priv", is_private=1)

		s3 = S3Client()
		pub_key = extract_s3_key(pub_doc.file_url, s3)
		priv_key = extract_s3_key(priv_doc.file_url, s3)

		pub_doc.delete(ignore_permissions=True)
		priv_doc.delete(ignore_permissions=True)
		frappe.db.after_commit.run()

		for key in (pub_key, priv_key):
			with self.assertRaises(ClientError):
				self.s3_raw.head_object(Bucket=self.TEST_BUCKET, Key=key)

		# Verify delete_from_s3_on_delete = 0 preserves S3 object
		self._configure_settings(delete_from_s3_on_delete=0)
		retained_doc = self._create_file(file_name="retained.txt", content=b"keep me", is_private=0)
		retained_key = extract_s3_key(retained_doc.file_url, S3Client())
		retained_doc.delete(ignore_permissions=True)
		frappe.db.after_commit.run()

		head = self.s3_raw.head_object(Bucket=self.TEST_BUCKET, Key=retained_key)
		self.assertEqual(head["ContentLength"], 7)

	def test_fallback_to_local_on_s3_error(self) -> None:
		self._configure_settings(fallback_to_local_on_error=1)
		with patch.object(S3Client, "upload_bytes", side_effect=RuntimeError("Simulated S3 timeout")):
			fallback_doc = self._create_file(file_name="fallback_err.txt", content=b"safe local")
			self.assertTrue(fallback_doc.file_url.startswith("/files/"))
			fallback_doc.delete(ignore_permissions=True)

		self._configure_settings(fallback_to_local_on_error=0)
		with patch.object(S3Client, "upload_bytes", side_effect=RuntimeError("Simulated S3 timeout")):
			with self.assertRaises(frappe.ValidationError):
				self._create_file(file_name="fail_hard.txt", content=b"should fail")

	def test_get_storage_stats(self) -> None:
		settings = frappe.get_doc("S3 Storage Settings")
		before = settings.get_storage_stats()

		s3_doc = self._create_file(file_name="stats_s3.bin", content=b"a" * 1024 * 512, is_private=0)
		self._configure_settings(enable_s3_storage=0)
		local_doc = self._create_file(file_name="stats_local.txt", content=b"local", is_private=0)

		settings.reload()
		after = settings.get_storage_stats()
		self.assertEqual(after["s3_files_count"], before["s3_files_count"] + 1)
		self.assertEqual(after["local_files_count"], before["local_files_count"] + 1)
		self.assertGreaterEqual(after["s3_space_saved_mb"], before["s3_space_saved_mb"] + 0.5)

		local_doc.delete(ignore_permissions=True)
		s3_doc.delete(ignore_permissions=True)

	def test_sse_encryption_and_presigned_caching(self) -> None:
		self._configure_settings(encryption_type="AES256 (SSE-S3)")
		s3 = S3Client()
		key = "2026/12/06/encrypted.txt"

		with patch.object(s3.client, "put_object") as mock_put:
			s3.upload_bytes(key=key, content=b"encrypted", content_type="text/plain", is_public=False)
			_, kwargs = mock_put.call_args
			self.assertEqual(kwargs.get("ServerSideEncryption"), "AES256")

		s3.upload_bytes(key=key, content=b"encrypted", content_type="text/plain", is_public=False)
		url1 = s3.generate_presigned_url(key, expiry=300, disposition="attachment", filename="doc.txt")
		self.assertIn("response-content-disposition=attachment", url1)

		with patch.object(s3.client, "generate_presigned_url", side_effect=AssertionError("Should use cache")):
			url2 = s3.generate_presigned_url(key, expiry=300, disposition="attachment", filename="doc.txt")
		self.assertEqual(url1, url2)

	def test_private_file_disposition_and_audit_log(self) -> None:
		self._configure_settings(enable_access_audit_log=1, private_file_disposition="inline")
		file_doc = self._create_file(file_name="audited.txt", content=b"audit me", is_private=1)

		before_count = frappe.db.count(
			"Activity Log",
			filters={"reference_doctype": "File", "reference_name": file_doc.name},
		)
		download_private_file(file_doc.name, download=1)
		self.assertIn("response-content-disposition=attachment", frappe.local.response.get("location", ""))

		after_count = frappe.db.count(
			"Activity Log",
			filters={"reference_doctype": "File", "reference_name": file_doc.name},
		)
		self.assertEqual(after_count, before_count + 1)

	def test_site_config_credential_override(self) -> None:
		with patch.dict(frappe.conf, {"s3_storage": {"bucket_name": self.TEST_BUCKET, "region": "us-west-2"}}):
			s3 = S3Client()
			self.assertEqual(s3.bucket_name, self.TEST_BUCKET)
			self.assertEqual(s3.region, "us-west-2")

	def test_two_way_migration_and_integrity_check(self) -> None:
		import os

		from frappe_s3_integration.s3_storage.migration import (
			run_migration_job,
			run_s3_to_local_job,
			verify_s3_integrity,
		)

		self._configure_settings(enable_s3_storage=0, root_folder="mig-test")
		local_doc = self._create_file(file_name="migrate_me.txt", content=b"migrate content", is_private=0)
		local_path = local_doc.get_full_path()
		self.assertTrue(os.path.isfile(local_path))

		self._configure_settings(enable_s3_storage=1, root_folder="mig-test", delete_local_after_migration=1)
		res = run_migration_job()
		self.assertGreaterEqual(res["migrated"], 1)
		self.assertFalse(os.path.isfile(local_path))

		local_doc.reload()
		self.assertTrue(local_doc.file_url.startswith("https://"))
		migrated_key = extract_s3_key(local_doc.file_url, S3Client())

		# Add an orphan object and verify integrity check
		orphan_key = "mig-test/orphan_extra.txt"
		self.s3_raw.put_object(Bucket=self.TEST_BUCKET, Key=orphan_key, Body=b"orphan")

		report = verify_s3_integrity(delete_orphans=False)
		missing_keys = [m["key"] for m in report["missing_in_s3"]]
		self.assertNotIn(migrated_key, missing_keys)
		self.assertIn(orphan_key, report["orphaned_in_s3"])

		cleanup_report = verify_s3_integrity(delete_orphans=True)
		self.assertGreaterEqual(cleanup_report["deleted_orphans"], 1)

		# Rollback S3 -> Local
		rollback_res = run_s3_to_local_job()
		self.assertGreaterEqual(rollback_res["migrated"], 1)
		local_doc.reload()
		self.assertTrue(local_doc.file_url.startswith("/files/"))
		local_doc.delete(ignore_permissions=True)
