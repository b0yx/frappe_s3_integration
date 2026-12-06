// Copyright (c) 2026, Khalid and contributors
// For license information, please see license.txt

frappe.ui.form.on("S3 Storage Settings", {
	refresh(frm) {
		render_path_preview(frm);

		if (!frm.is_new()) {
			load_storage_stats(frm);

			frm.add_custom_button(__("Test Connection"), () => {
				frm.call("test_connection");
			});

			frm.add_custom_button(
				__("Migrate Local Files to S3"),
				() => {
					frappe.confirm(
						__(
							"This will enqueue a background job to upload all existing local files to S3 and update their File URLs. Continue?"
						),
						() => {
							frappe.call({
								method: "frappe_s3_integration.s3_storage.migration.migrate_existing_files",
								freeze: true,
								freeze_message: __("Queuing file migration..."),
								callback(r) {
									if (!r.exc) {
										frappe.msgprint({
											title: __("Migration Queued"),
											message:
												r.message?.message ||
												__("File migration has been queued in the background."),
											indicator: "green",
										});
									}
								},
							});
						}
					);
				},
				__("Actions")
			);

			frm.add_custom_button(
				__("Migrate S3 Files to Local"),
				() => {
					frappe.confirm(
						__(
							"This will download all S3-stored attachments back to Frappe local storage and update their File URLs. Continue?"
						),
						() => {
							frappe.call({
								method: "frappe_s3_integration.s3_storage.migration.migrate_s3_to_local",
								freeze: true,
								freeze_message: __("Queuing rollback migration..."),
								callback(r) {
									if (!r.exc) {
										frappe.msgprint({
											title: __("Rollback Migration Queued"),
											message:
												r.message?.message ||
												__("Rollback migration has been queued."),
											indicator: "green",
										});
									}
								},
							});
						}
					);
				},
				__("Actions")
			);

			frm.add_custom_button(
				__("Verify S3 Integrity"),
				() => {
					frappe.call({
						method: "frappe_s3_integration.s3_storage.migration.verify_s3_integrity",
						args: { delete_orphans: 0 },
						freeze: true,
						freeze_message: __("Checking S3 object integrity..."),
						callback(r) {
							if (!r.exc && r.message) {
								const res = r.message;
								const missing = (res.missing_in_s3 || []).length;
								const orphaned = (res.orphaned_in_s3 || []).length;
								frappe.msgprint({
									title: __("S3 Integrity Report"),
									message: __(
										"Checked <b>{0}</b> S3 File records.<br>Missing in S3: <b>{1}</b><br>Orphaned in S3: <b>{2}</b>",
										[res.checked_files, missing, orphaned]
									),
									indicator: missing > 0 ? "orange" : "green",
								});
							}
						},
					});
				},
				__("Actions")
			);
		}
	},

	root_folder(frm) {
		render_path_preview(frm);
	},

	folder_path_template(frm) {
		render_path_preview(frm);
	},
});

function load_storage_stats(frm) {
	frm.call("get_storage_stats").then((r) => {
		const stats = r.message || {};
		render_stats_banner(frm, stats);
	});
}

function render_stats_banner(frm, stats) {
	const s3Count = stats.s3_files_count ?? 0;
	const localCount = stats.local_files_count ?? 0;
	const s3Mb = stats.s3_space_saved_mb ?? 0;

	const html = `
		<div style="width: 100%; padding: 4px 0;">
			<div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;">
				<span style="font-weight: 600; font-size: 12px; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.04em;">
					${__("Storage Overview")}
				</span>
				<a href="#" class="s3-refresh-stats text-muted" style="font-size: 12px; text-decoration: none;">
					<i class="fa fa-refresh" style="margin-right: 4px;"></i>${__("Refresh Stats")}
				</a>
			</div>
			<div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px;">
				<div style="background: var(--card-bg); border: 1px solid var(--border-color); border-radius: 8px; padding: 12px 14px;">
					<div style="font-size: 12px; color: var(--text-muted);">${__("Files on S3")}</div>
					<div style="font-size: 20px; font-weight: 700; color: var(--text-color); margin-top: 2px;">${s3Count}</div>
				</div>
				<div style="background: var(--card-bg); border: 1px solid var(--border-color); border-radius: 8px; padding: 12px 14px;">
					<div style="font-size: 12px; color: var(--text-muted);">${__("Local Files")}</div>
					<div style="font-size: 20px; font-weight: 700; color: var(--text-color); margin-top: 2px;">${localCount}</div>
				</div>
				<div style="background: var(--card-bg); border: 1px solid var(--border-color); border-radius: 8px; padding: 12px 14px;">
					<div style="font-size: 12px; color: var(--text-muted);">${__("S3 Storage Used")}</div>
					<div style="font-size: 20px; font-weight: 700; color: var(--primary); margin-top: 2px;">${s3Mb} MB</div>
				</div>
			</div>
		</div>
	`;

	frm.dashboard.set_headline(html);
	frm.dashboard.wrapper.find(".s3-refresh-stats").on("click", (e) => {
		e.preventDefault();
		load_storage_stats(frm);
	});
}

function render_path_preview(frm) {
	const field = frm.fields_dict.path_preview;
	if (!field || !field.$wrapper) return;

	const root = (frm.doc.root_folder || "").trim().replace(/^\/+|\/+$/g, "");
	let template = (frm.doc.folder_path_template || "").trim() || "{year}/{month}/{day}/{filename}";
	if (!template.includes("{filename}")) {
		template = `${template.replace(/\/+$/g, "")}/{filename}`;
	}

	const now = new Date();
	const sampleVars = {
		"{year}": String(now.getFullYear()),
		"{month}": String(now.getMonth() + 1).padStart(2, "0"),
		"{day}": String(now.getDate()).padStart(2, "0"),
		"{doctype}": "sales_invoice",
		"{site}": frappe.boot?.sitename || "site.local",
		"{hash}": "a1b2c3d4",
		"{filename}": "invoice_001.pdf",
	};

	let rendered = template;
	for (const [token, val] of Object.entries(sampleVars)) {
		rendered = rendered.split(token).join(val);
	}

	let fullPreview = root ? `${root}/${rendered}` : rendered;
	fullPreview = fullPreview.replace(/\/+/g, "/").replace(/^\/+|\/+$/g, "");

	const safePreview = frappe.utils.escape_html(fullPreview);
	field.$wrapper.html(`
		<div style="background: var(--control-bg); border: 1px solid var(--border-color); border-radius: 6px; padding: 10px 12px; margin-top: 4px;">
			<div style="font-size: 11px; font-weight: 600; color: var(--text-muted); text-transform: uppercase; margin-bottom: 4px;">
				${__("Live S3 Key Preview")}
			</div>
			<code style="font-size: 13px; color: var(--text-color); word-break: break-all;">${safePreview}</code>
			<div style="font-size: 11px; color: var(--text-muted); margin-top: 6px;">
				${__("Placeholders:")} <code>{year}</code>, <code>{month}</code>, <code>{day}</code>, <code>{doctype}</code>, <code>{site}</code>, <code>{hash}</code>, <code>{filename}</code>
			</div>
		</div>
	`);
}
