# Frappe S3 Integration

> **S3-compatible attachment storage for Frappe v16 & ERPNext with zero core modifications.**

[![CI](https://github.com/b0yx/frappe_s3_integration/actions/workflows/ci.yml/badge.svg)](https://github.com/b0yx/frappe_s3_integration/actions/workflows/ci.yml)
[![Frappe v16](https://img.shields.io/badge/Frappe-v16-blue.svg)](https://frappeframework.com)
[![Python 3.14+](https://img.shields.io/badge/Python-3.14%2B-3776AB.svg)](https://www.python.org)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](license.txt)

---

## Problem vs. Solution

| Challenge in ERPNext / Frappe | How `frappe_s3_integration` Solves It |
| :--- | :--- |
| **VPS Disk Bloat** — Invoices, HR docs, and product images quickly fill expensive SSD storage. | Offloads attachments directly to **AWS S3**, **Cloudflare R2**, **MinIO**, or **Backblaze B2** via native Frappe hooks. |
| **Slow, Massive Backups** — `bench backup --with-files` grows to tens of gigabytes. | Keeps your Frappe server lean; database backups stay fast and lightweight. |
| **Cloud Egress Costs** — Traditional S3 egress fees add up fast. | First-class **Cloudflare R2** & **Custom CDN** support enables zero-egress public delivery. |
| **Security & Migration Risk** — Exposing private HR/Finance files or getting locked into a vendor. | Private files require Frappe permission checks + short-lived **pre-signed URLs**, with **two-way migration** (Local ↔ S3). |

---

## Architecture & Security Flow

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant Frappe as Frappe (File & API)
    participant S3 as S3 / Cloudflare R2 / MinIO

    Note over User,S3: Private File Download Flow
    User->>Frappe: GET /api/method/...download_private_file?file_name=...
    Frappe->>Frappe: file_doc.has_permission("read")
    alt Unauthorized
        Frappe-->>User: 403 PermissionError
    else Authorized
        Frappe->>Frappe: Check cache / generate pre-signed URL (TTL)
        opt Audit Logging Enabled
            Frappe->>Frappe: Insert Activity Log entry
        end
        Frappe-->>User: 302 Redirect to Pre-Signed URL
        User->>S3: GET object (expires automatically)
        S3-->>User: File Stream
    end
```

### Upload Lifecycle
1. `hooks.py` registers `write_file` and `delete_file_data_content` — **zero Frappe core edits**.
2. `should_upload_to_s3()` evaluates DocType include/exclude lists, minimum file size (KB), and allowed/ignored extensions.
3. `build_s3_key()` formats collision-safe keys using `Root Folder` and `Folder Path Template` (e.g., `erp-attachments/2026/12/06/invoice_001.pdf`).
4. Files ≥ 8 MB stream via `TransferConfig` multipart upload; transient errors trigger adaptive retries and optional `fallback_to_local_on_error`.

---

## Key Features

- **Tabbed Admin Dashboard (`S3 Storage Settings`)**:
  - **Storage Overview Banner**: Live counts of **Files on S3**, **Local Files**, and **S3 Storage Used (MB)** with **Refresh Stats**.
  - **Connection**: Supports AWS S3, Cloudflare R2, MinIO, Backblaze B2, CDN domains, and **Test Connection**.
  - **Path & Organization**: Dynamic placeholders (`{year}`, `{month}`, `{day}`, `{doctype}`, `{site}`, `{hash}`, `{filename}`) with a **Live S3 Key Preview** and server-side validation.
  - **Upload Rules**: Scope by DocType (`All`, `Include`, `Exclude`), minimum file size (KB), and allowed/ignored extensions.
  - **Safety & Retention**: Soft-delete retention (`delete_from_s3_on_delete`), local error fallback, `AES256` / `aws:kms` Server-Side Encryption, `inline` vs. `attachment` disposition, and `Activity Log` access auditing.
- **Two-Way Background Migration & Integrity Check**:
  - **Local → S3** and **S3 → Local** batched background jobs (`long` queue) with real-time `frappe.publish_progress`.
  - Optional local copy cleanup after verified upload + hourly scheduled auto-migration.
  - **Verify S3 Integrity** tool to detect missing S3 objects or clean up orphaned keys.
- **DevOps Ready**: Override credentials cleanly via `site_config.json` (`s3_storage`) or `FRAPPE_S3_*` environment variables.

---

## Installation

```bash
cd $PATH_TO_YOUR_BENCH
bench get-app https://github.com/b0yx/frappe_s3_integration.git
bench --site your-site.local install-app frappe_s3_integration
bench --site your-site.local migrate
```

---

## Provider Configuration

Open **S3 Storage Settings** in Frappe Desk (`Awesome Bar -> S3 Storage Settings`):

| Setting | AWS S3 | Cloudflare R2 | MinIO |
| :--- | :--- | :--- | :--- |
| **Enable S3 Storage** | Checked | Checked | Checked |
| **Bucket Name** | `my-erp-bucket` | `my-r2-bucket` | `frappe-files` |
| **Region** | `us-east-1` | `auto` | `us-east-1` |
| **Endpoint URL** | *(blank)* | `https://<ACCOUNT_ID>.r2.cloudflarestorage.com` | `https://minio.example.com` |
| **CDN / Public URL** | *(optional CloudFront)* | `https://files.example.com` | *(optional)* |
| **Presigned URL Expiry** | `3600` | `3600` | `3600` |

### `site_config.json` / Environment Variable Overrides

```json
{
  "s3_storage": {
    "enabled": "1",
    "bucket_name": "my-prod-bucket",
    "region": "us-east-1",
    "access_key_id": "...",
    "secret_access_key": "..."
  }
}
```

Supported env vars: `FRAPPE_S3_ENABLED`, `FRAPPE_S3_BUCKET`, `FRAPPE_S3_REGION`, `FRAPPE_S3_ENDPOINT_URL`, `FRAPPE_S3_CDN_URL`, `FRAPPE_S3_ACCESS_KEY_ID`, `FRAPPE_S3_SECRET_ACCESS_KEY`.

---

## Running Tests

The integration test suite uses [`moto`](https://docs.getmoto.org/) (`mock_aws`) to mock S3 locally—**no real AWS or R2 account required**:

```bash
# Install moto in your bench virtualenv
./env/bin/pip install "moto>=5.0.0"

# Run the full test suite (15 integration tests)
bench --site site.local run-tests --app frappe_s3_integration --module frappe_s3_integration.tests.test_s3_storage
```

---

## License

[MIT](license.txt)
