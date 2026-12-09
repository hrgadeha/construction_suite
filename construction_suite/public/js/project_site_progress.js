// Copyright (c) 2026, Hardik Gadesha and contributors
// For license information, please see license.txt

// Project › Site Progress tab: KPIs, planned vs actual, coring points, attention list and latest report.

frappe.ui.form.on("Project", {
	refresh(frm) {
		add_site_progress_buttons(frm);
	},
	custom_contract_code: set_project_code_preview,
	custom_package: set_project_code_preview,
});

// Render from the global form-refresh event, not the Project "refresh" handler chain:
// form handlers run one after another, so an error in any earlier app's handler would skip this one.
$(document)
	.off("form-refresh.site_progress")
	.on("form-refresh.site_progress", (event, frm) => {
		if (frm && frm.doctype === "Project") {
			render_site_overview(frm);
		}
	});

function set_project_code_preview(frm) {
	const parts = [frm.doc.custom_contract_code, frm.doc.custom_package]
		.map((part) => (part || "").trim().toUpperCase())
		.filter(Boolean);
	frm.set_value("custom_project_code", frm.doc.custom_contract_code ? parts.join("-") : "");
}

function add_site_progress_buttons(frm) {
	if (frm.is_new()) {
		return;
	}
	frm.add_custom_button(__("Daily Progress"), () =>
		frappe.new_doc("Daily Progress Report", { project: frm.doc.name })
	);
	frm.add_custom_button(__("Print Weekly Update"), () => {
		// the report prints itself once its data has loaded (see progress_summary.js)
		sessionStorage.setItem("progress_summary_print", "1");
		frappe.set_route("query-report", "Progress Summary", {
			project: frm.doc.name,
			from_date: frappe.datetime.week_start(),
			to_date: frappe.datetime.week_end(),
		});
	});
	frm.add_custom_button(
		__("Progress Summary"),
		() => frappe.set_route("query-report", "Progress Summary", { project: frm.doc.name }),
		__("View")
	);
	frm.add_custom_button(
		__("Tasks (WBS)"),
		() => frappe.set_route("Tree", "Task", { project: frm.doc.name }),
		__("View")
	);
	frm.add_custom_button(
		__("Daily Progress Reports"),
		() => frappe.set_route("List", "Daily Progress Report", { project: frm.doc.name }),
		__("View")
	);
}

function render_site_overview(frm) {
	const field = frm.fields_dict.custom_site_overview;
	if (!field) {
		return;
	}
	if (frm.is_new()) {
		field.$wrapper.empty();
		return;
	}
	const project = frm.doc.name;
	inject_site_overview_style();
	field.$wrapper.html(`<div class="sp-loading text-muted">${__("Loading site progress...")}</div>`);

	frappe
		.call({
			method: "construction_suite.construction_suite.api.site_progress.get_project_site_overview",
			args: { project },
		})
		.then(({ message }) => {
			if (frm.doc.name !== project) {
				return; // user moved to another project while this loaded
			}
			if (!message) {
				field.$wrapper.empty();
				return;
			}
			field.$wrapper.html(build_site_overview_html(message));
			bind_wbs_actions(frm, field.$wrapper, message);
			try {
				draw_site_progress_chart(field.$wrapper, message);
			} catch (error) {
				console.error(error);
				field.$wrapper.find(".sp-chart").html(`<div class="text-muted">${__("Chart could not be drawn.")}</div>`);
			}
		})
		.catch((error) => {
			console.error(error);
			field.$wrapper.html(
				`<div class="text-danger">${__("Site progress could not be loaded.")} ${sp_esc(error && error.message)}</div>`
			);
		});
}

const sp_esc = (value) => frappe.utils.escape_html(value === null || value === undefined ? "" : String(value));
const sp_qty = (value) => format_number(flt(value), null, flt(value) % 1 ? 1 : 0);
const sp_date = (value) => (value ? frappe.datetime.str_to_user(value) : "–");
const sp_user = (user) => (user ? sp_esc(frappe.user.full_name(user)) : "–");

function build_site_overview_html(data) {
	const p = data.project;
	const k = data.kpis;
	const uom = sp_esc(p.uom || "");
	const header = [
		p.project_type ? `<b>${sp_esc(p.project_type)}</b>` : "",
		sp_esc(p.work_sub_type),
		(p.obstructions || []).map(sp_esc).join(", "),
	]
		.filter(Boolean)
		.join(" · ");
	const team = [
		p.site_team ? `${__("Team")}: ${sp_esc(p.site_team)}` : "",
		p.site_supervisor ? `${__("Supervisor")}: ${sp_user(p.site_supervisor)}` : "",
		p.project_engineer ? `${__("PE")}: ${sp_user(p.project_engineer)}` : "",
	]
		.filter(Boolean)
		.join(" · ");

	const against = flt(k.against_plan);
	const against_class = against > 0 ? "sp-good" : against < 0 ? "sp-bad" : "";
	const against_text = `${against > 0 ? "+" : ""}${sp_qty(against)} ${uom}`;
	const elapsed_pct = k.total_days ? Math.round((k.elapsed_days / k.total_days) * 100) : null;
	const last = data.last_report;
	const last_class = !last ? "sp-bad" : last.state === "Approved" ? "sp-good" : "sp-warn";

	return `
	<div class="sp">
		<div class="sp-head">
			<div>${header || ""}${p.customer ? ` <span class="text-muted">· ${__("Customer")}:</span> <b>${sp_esc(p.customer)}</b>` : ""}</div>
			<div class="text-muted">${team}</div>
		</div>

		<div class="sp-kpis">
			${sp_kpi(__("Done"), `${sp_qty(k.done_qty)} <small>${__("of")} ${sp_qty(k.contract_qty)} ${uom}</small>`, `${sp_qty(k.remaining_qty)} ${__("remaining")}`)}
			${sp_kpi(
				__("Progress by quantity"),
				`${flt(k.percent_by_qty, 1)}%`,
				`<div class="sp-bar"><div style="width:${Math.min(flt(k.percent_by_qty), 100)}%"></div></div>`
			)}
			${sp_kpi(
				__("Against plan"),
				`<span class="${against_class}">${against_text}</span>`,
				`${__("Planned by today")}: ${sp_qty(k.planned_by_today)} · ${__("Actual")}: ${sp_qty(k.done_qty)}`
			)}
			${sp_kpi(
				__("Time elapsed"),
				k.total_days ? `${k.elapsed_days} <small>${__("of")} ${k.total_days} ${__("days")}</small>` : "–",
				k.total_days ? `${sp_date(p.expected_start_date)} → ${sp_date(p.expected_end_date)} (${elapsed_pct}%)` : ""
			)}
			${sp_kpi(
				__("Last daily report"),
				last ? frappe.datetime.str_to_user(last.report_date) : __("None"),
				last ? `<span class="${last_class}">${sp_esc(__(last.state))}</span>` : "",
				last ? `#Form/Daily Progress Report/${encodeURIComponent(last.name)}` : null
			)}
			${sp_kpi(
				__("Open QA holds"),
				`<span class="${k.open_qa_holds ? "sp-bad" : ""}">${k.open_qa_holds}</span>`,
				(k.qa_hold_points || [])
					.map((q) => `${sp_esc(q.subject)}${q.since ? `, ${__("since")} ${sp_date(q.since)}` : ""}`)
					.join("; ")
			)}
		</div>

		<div class="sp-grid-2">
			<div class="sp-card">
				<div class="sp-card-title">${__("Planned vs actual")} <span class="text-muted">(${uom})</span></div>
				<div class="sp-chart"></div>
				${data.chart ? "" : `<div class="text-muted">${__("Set Expected Start and End Date to see the plan line.")}</div>`}
			</div>
			<div class="sp-card">
				<div class="sp-card-title">${__("Points")}</div>
				${sp_build_points_html(data.points)}
			</div>
		</div>

		<div class="sp-grid-2">
			<div class="sp-card">
				<div class="sp-card-title">${__("Needs attention")}</div>
				${sp_build_attention_html(data.attention)}
			</div>
			<div class="sp-card">
				<div class="sp-card-title">${__("Latest site report")}
					${data.latest_report ? `<a class="sp-link" href="/app/daily-progress-report/${encodeURIComponent(data.latest_report.name)}">${__("Open")}</a>` : ""}
				</div>
				${sp_build_latest_report_html(data.latest_report)}
			</div>
		</div>

		<div class="sp-grid-3">
			<div class="sp-card">
				<div class="sp-card-title">${__("This week")}</div>
				<div class="sp-mini">
					<div><div class="text-muted">${uom || __("Qty")}</div><div class="sp-mini-v">${sp_qty(data.this_week.qty)}</div></div>
					<div><div class="text-muted">${__("Man-days")}</div><div class="sp-mini-v">${data.this_week.man_days}</div></div>
					<div><div class="text-muted">${__("Reports")}</div><div class="sp-mini-v">${data.this_week.reports} <small>${__("of")} ${data.this_week.working_days} ${__("days")}</small></div></div>
				</div>
			</div>
			<div class="sp-card">
				<div class="sp-card-title">${__("Other packages under {0}", [sp_esc(p.project_code.split("-")[0])])}</div>
				${sp_build_packages_html(data.other_packages)}
			</div>
			<div class="sp-card">
				<div class="sp-card-title">${__("Costing")}</div>
				${sp_build_costing_html(data.costing)}
			</div>
		</div>

		${sp_build_wbs_html(data, uom)}
	</div>`;
}

function sp_kpi(label, value, sub, href) {
	const inner = `<div class="sp-kpi-label">${label}</div><div class="sp-kpi-value">${value}</div><div class="sp-kpi-sub">${sub || ""}</div>`;
	return href ? `<a class="sp-kpi" href="${href}">${inner}</a>` : `<div class="sp-kpi">${inner}</div>`;
}

function sp_build_points_html(points) {
	if (!(points || []).length) {
		return `<div class="text-muted">${__("No sub-tasks yet. Open the main work task and use Add Sub-tasks in Bulk.")}</div>`;
	}
	const labels = { done: __("done"), qa_hold: __("QA hold"), working: __("working"), target: __("target"), open: "" };
	const counts = {};
	const chips = points
		.map((pt) => {
			counts[pt.state] = (counts[pt.state] || 0) + 1;
			return `<a class="sp-point sp-${pt.state}" href="/app/task/${encodeURIComponent(pt.name)}" title="${sp_esc(pt.wbs_code)} · ${sp_qty(pt.done)}/${sp_qty(pt.planned)}">
				<div>${sp_esc(pt.subject)}</div>${labels[pt.state] ? `<small>${labels[pt.state]}</small>` : ""}</a>`;
		})
		.join("");
	const legend = [
		["done", __("Completed")],
		["qa_hold", __("QA hold")],
		["working", __("In progress")],
		["target", __("This week's target")],
		["open", __("Not started")],
	]
		.filter(([key]) => counts[key])
		.map(([key, label]) => `<span><i class="sp-dot sp-${key}"></i>${label} ${counts[key]}</span>`)
		.join("");
	return `<div class="sp-points">${chips}</div><div class="sp-legend">${legend}</div>`;
}

function sp_build_attention_html(items) {
	if (!(items || []).length) {
		return `<div class="text-muted">${__("Nothing needs attention.")}</div>`;
	}
	const rows = items
		.map((it) => {
			const item = it.doctype
				? `<a href="/app/${frappe.router.slug(it.doctype)}/${encodeURIComponent(it.name)}">${sp_esc(it.item)}</a>`
				: sp_esc(it.item);
			const tag = it.tag ? `<span class="sp-tag sp-tag-${it.tag_color || "gray"}">${sp_esc(it.tag)}</span> ` : "";
			return `<tr><td>${item}</td><td>${tag}${sp_esc(it.reason)}</td><td>${sp_date(it.since)}</td><td>${sp_user(it.owner)}</td></tr>`;
		})
		.join("");
	return `<table class="sp-table"><thead><tr><th>${__("Item")}</th><th>${__("Reason")}</th><th>${__("Since")}</th><th>${__("Owner")}</th></tr></thead><tbody>${rows}</tbody></table>`;
}

function sp_build_latest_report_html(r) {
	if (!r) {
		return `<div class="text-muted">${__("No daily report yet.")}</div>`;
	}
	const work = (r.work_done || [])
		.map((w) => `${sp_esc(w.item)}: ${sp_qty(w.qty)} ${sp_esc(w.uom || "")}${w.status !== "In Progress" ? ` (${sp_esc(__(w.status))})` : ""}`)
		.join("<br>");
	const cell = (label, value) => `<div><div class="text-muted">${label}</div><div>${value || "–"}</div></div>`;
	const photos = (r.photos || []).length
		? `<div class="sp-photos">${r.photos
				.map(
					(ph) =>
						`<a href="${sp_esc(ph.url)}" target="_blank"><img src="${sp_esc(ph.url)}" alt="${sp_esc(ph.caption || ph.stage)}"><span>${sp_esc(__(ph.stage || ""))}</span></a>`
				)
				.join("")}</div>`
		: "";
	return `
		<div class="text-muted" style="margin-bottom:6px">${sp_date(r.report_date)} · ${sp_esc(__(r.state))}</div>
		<div class="sp-report">
			${cell(__("Work done"), work)}
			${cell(__("Weather"), sp_esc(r.weather))}
			${cell(__("Manpower"), r.manpower ? `${r.manpower} ${__("on site")}` : "")}
			${cell(__("Machinery"), (r.machinery || []).map(sp_esc).join(", "))}
			${cell(__("Delay"), r.delay_hours ? `${sp_qty(r.delay_hours)} h${r.delay_causes.length ? ", " + r.delay_causes.map(sp_esc).join(", ") : ""}` : __("None"))}
			${cell(__("Safety"), `${r.toolbox ? __("Toolbox {0} attended", [r.toolbox]) + ", " : ""}${sp_esc(r.incidents || "")}`)}
		</div>
		${r.next_target ? cell(__("Next target"), sp_esc(r.next_target)) : ""}
		${photos}`;
}

function sp_build_packages_html(packages) {
	if (!(packages || []).length) {
		return `<div class="text-muted">${__("No other packages.")}</div>`;
	}
	return packages
		.map(
			(pkg) =>
				`<div class="sp-pkg"><a href="/app/project/${encodeURIComponent(pkg.name)}">${sp_esc(pkg.custom_project_code || pkg.name)} · ${sp_esc(pkg.project_name)}</a><span>${flt(pkg.percent_complete, 1)}%</span></div>`
		)
		.join("");
}

function sp_build_costing_html(c) {
	const money = (value) => (value ? format_currency(value, c.currency) : "–");
	return `<div class="sp-mini sp-mini-col">
		<div><span class="text-muted">${__("Contract value")}</span><b>${money(c.contract_value)}</b></div>
		<div><span class="text-muted">${__("Estimated cost (BOQ)")}</span><b>${money(c.estimated_costing)}</b></div>
		<div><span class="text-muted">${__("Cost to date")}</span><b>${money(c.cost_to_date)}</b></div>
		<div><span class="text-muted">${__("Billed to date")}</span><b>${money(c.billed)}</b></div>
	</div>`;
}

function draw_site_progress_chart($wrapper, data) {
	const chart = data.chart;
	const el = $wrapper.find(".sp-chart").get(0);
	if (!chart || !el) {
		return;
	}
	const today_index = chart.labels.indexOf(chart.today_label);
	new frappe.Chart(el, {
		type: "line",
		height: 240,
		// the draw-in animation can leave every point at 0 when the tab is built off-screen
		animate: 0,
		data: {
			labels: chart.labels,
			datasets: [
				{ name: __("Planned"), values: chart.planned, chartType: "line" },
				{ name: __("Actual to date (approved reports)"), values: carry_forward(chart.actual), chartType: "line" },
			],
			yMarkers: [],
			xMarkers: today_index >= 0 ? [{ label: __("Today"), value: chart.labels[today_index] }] : [],
		},
		colors: ["#9fb3c8", "#c2185b"],
		lineOptions: { hideDots: 0, regionFill: 0, dotSize: 3 },
		axisOptions: { xIsSeries: 1, xAxisMode: "tick", yAxisMode: "span" },
		tooltipOptions: { formatTooltipY: (value) => sp_qty(value) },
	});
}

function sp_build_wbs_html(data, uom) {
	const rows = data.wbs || [];
	const main = rows.filter((t) => !t.parent_task).length;
	const subs = rows.filter((t) => t.parent_task).length;
	const groups = rows.filter((t) => t.is_group && t.status !== "Completed");
	const status_class = {
		Completed: "sp-tag-green",
		"Pending Review": "sp-tag-red",
		Working: "sp-tag-blue",
		Overdue: "sp-tag-orange",
	};
	const body = rows
		.map((t) => {
			const planned = flt(t.custom_planned_qty);
			const pct = planned ? Math.min(Math.round((flt(t.custom_done_qty) / planned) * 1000) / 10, 100) : flt(t.progress, 1);
			const status = t.status === "Pending Review" ? __("QA hold") : __(t.status);
			return `<tr class="${t.parent_task ? "sp-wbs-sub" : "sp-wbs-main"}">
				<td class="sp-mono">${sp_esc(t.custom_wbs_code)}</td>
				<td><a href="/app/task/${encodeURIComponent(t.name)}">${sp_esc(t.subject)}</a></td>
				<td>${t.is_group ? __("Yes") : __("No")}</td>
				<td>${sp_esc(t.type)}</td>
				<td>${sp_esc(t.custom_casing_diameter)}</td>
				<td>${sp_esc(t.custom_progress_uom)}</td>
				<td class="sp-num">${planned ? sp_qty(planned) : "–"}</td>
				<td class="sp-num">${planned ? sp_qty(t.custom_done_qty) : "–"}</td>
				<td class="sp-num">${pct}%</td>
				<td><span class="sp-tag ${status_class[t.status] || "sp-tag-gray"}">${sp_esc(status)}</span></td>
			</tr>`;
		})
		.join("");
	return `
		<div class="sp-card">
			<div class="sp-card-title">${__("Tasks (WBS)")}
				<span class="sp-actions">
					<button class="btn btn-xs btn-default sp-wbs-bulk" ${groups.length || rows.length ? "" : "disabled"}>${__("Add sub-tasks in bulk")}</button>
					<button class="btn btn-xs btn-primary sp-wbs-new">${__("+ Add Task")}</button>
				</span>
			</div>
			<div class="sp-kpis sp-wbs-kpis">
				${sp_kpi(__("Main tasks"), main, "")}
				${sp_kpi(__("Points (sub-tasks)"), subs, "")}
				${sp_kpi(__("Done"), `${sp_qty(data.kpis.done_qty)} <small>${__("of")} ${sp_qty(data.kpis.contract_qty)} ${uom}</small>`, "")}
				${sp_kpi(__("Project progress (by quantity)"), `${flt(data.kpis.percent_by_qty, 1)}%`, "")}
			</div>
			${
				rows.length
					? `<div class="sp-wbs-wrap"><table class="sp-table sp-wbs">
				<thead><tr><th>${__("WBS Code")}</th><th>${__("Task / Sub-task")}</th><th>${__("Group")}</th><th>${__("Obstruction")}</th>
				<th>${__("Casing Ø")}</th><th>${__("Unit")}</th><th class="sp-num">${__("Planned")}</th><th class="sp-num">${__("Done")}</th>
				<th class="sp-num">%</th><th>${__("Status")}</th></tr></thead><tbody>${body}</tbody></table></div>`
					: `<div class="text-muted">${__("No tasks yet.")}</div>`
			}
		</div>`;
}

function bind_wbs_actions(frm, $wrapper, data) {
	$wrapper.find(".sp-wbs-new").on("click", () => frappe.new_doc("Task", { project: frm.doc.name }));
	$wrapper.find(".sp-wbs-bulk").on("click", () => {
		// pick the parent task, then reuse the Task form's bulk dialog (bulk_sub_tasks.js)
		const candidates = (data.wbs || []).filter((t) => !t.parent_task && flt(t.custom_planned_qty));
		const picker = new frappe.ui.Dialog({
			title: __("Add sub-tasks under"),
			fields: [
				{
					fieldname: "parent_task",
					fieldtype: "Link",
					options: "Task",
					label: __("Parent Task"),
					reqd: 1,
					default: candidates.length === 1 ? candidates[0].name : undefined,
					get_query: () => ({ filters: { project: frm.doc.name, parent_task: ["is", "not set"] } }),
				},
			],
			primary_action_label: __("Next"),
			primary_action({ parent_task }) {
				picker.hide();
				frappe.db.get_doc("Task", parent_task).then((task) =>
					open_bulk_sub_task_dialog(task, () => render_site_overview(frm))
				);
			},
		});
		picker.show();
	});
}

function carry_forward(values) {
	// future points have no actual yet: hold the latest figure instead of dropping to zero
	let last = 0;
	return values.map((value) => (value === null || value === undefined ? last : (last = value)));
}

function inject_site_overview_style() {
	if (document.getElementById("site-progress-style")) {
		return;
	}
	const css = `
	.sp { display: flex; flex-direction: column; gap: 14px; }
	.sp-head { display: flex; justify-content: space-between; flex-wrap: wrap; gap: 6px; font-size: var(--text-sm); }
	.sp-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 10px; }
	.sp-kpi, .sp-card { border: 1px solid var(--border-color); border-radius: var(--border-radius-lg); background: var(--card-bg); padding: 12px 14px; }
	a.sp-kpi { color: inherit; text-decoration: none; }
	a.sp-kpi:hover { border-color: var(--gray-500); }
	.sp-kpi-label { color: var(--text-muted); font-size: var(--text-sm); }
	.sp-kpi-value { font-size: 22px; font-weight: 700; color: var(--heading-color); line-height: 1.4; }
	.sp-kpi-value small { font-size: var(--text-sm); font-weight: 400; color: var(--text-muted); }
	.sp-kpi-sub { color: var(--text-muted); font-size: var(--text-xs); min-height: 14px; }
	.sp-bar { height: 6px; background: var(--gray-200); border-radius: 3px; margin-top: 6px; }
	.sp-bar > div { height: 6px; background: var(--blue-600); border-radius: 3px; }
	.sp-good { color: var(--green-600); }
	.sp-bad { color: var(--red-600); }
	.sp-warn { color: var(--orange-600); }
	.sp-grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(380px, 1fr)); gap: 14px; }
	.sp-grid-3 { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 14px; }
	.sp-card-title { font-weight: 600; margin-bottom: 10px; color: var(--heading-color); display: flex; gap: 6px; align-items: baseline; }
	.sp-link { margin-left: auto; font-weight: 400; font-size: var(--text-sm); }
	.sp-points { display: flex; flex-wrap: wrap; gap: 6px; }
	.sp-point { min-width: 62px; padding: 8px 6px; border-radius: var(--border-radius); text-align: center; font-weight: 600;
		font-size: var(--text-sm); background: var(--gray-100); color: var(--text-muted); text-decoration: none; border: 2px solid transparent; }
	.sp-point small { display: block; font-weight: 400; font-size: 10px; }
	.sp-point:hover { text-decoration: none; border-color: var(--gray-400); }
	.sp-point.sp-done { background: var(--green-50); color: var(--green-700); }
	.sp-point.sp-qa_hold { background: var(--red-50); color: var(--red-700); }
	.sp-point.sp-working { background: var(--blue-50); color: var(--blue-700); }
	.sp-point.sp-target { background: var(--card-bg); color: var(--blue-700); border-color: var(--blue-600); }
	.sp-legend { display: flex; gap: 14px; flex-wrap: wrap; margin-top: 10px; font-size: var(--text-sm); color: var(--text-muted); }
	.sp-dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 4px; background: var(--gray-300); }
	.sp-dot.sp-done { background: var(--green-500); } .sp-dot.sp-qa_hold { background: var(--red-500); }
	.sp-dot.sp-working { background: var(--blue-400); } .sp-dot.sp-target { background: var(--blue-600); }
	.sp-table { width: 100%; font-size: var(--text-sm); }
	.sp-table th { color: var(--text-muted); font-weight: 400; padding: 4px 6px; border-bottom: 1px solid var(--border-color); }
	.sp-table td { padding: 6px; border-bottom: 1px solid var(--border-color); vertical-align: top; }
	.sp-tag { display: inline-block; padding: 1px 8px; border-radius: 10px; font-size: var(--text-xs); }
	.sp-tag-red { background: var(--red-50); color: var(--red-700); }
	.sp-tag-orange { background: var(--orange-50); color: var(--orange-700); }
	.sp-tag-gray { background: var(--gray-100); color: var(--gray-700); }
	.sp-tag-green { background: var(--green-50); color: var(--green-700); }
	.sp-tag-blue { background: var(--blue-50); color: var(--blue-700); }
	.sp-actions { margin-left: auto; display: flex; gap: 6px; }
	.sp-wbs-kpis { margin-bottom: 12px; }
	.sp-wbs-wrap { max-height: 520px; overflow: auto; }
	.sp-wbs th { position: sticky; top: 0; background: var(--card-bg); }
	.sp-wbs .sp-num, .sp-table th.sp-num { text-align: right; }
	.sp-wbs .sp-mono { font-family: var(--font-family-monospace, monospace); font-size: var(--text-xs); white-space: nowrap; }
	.sp-wbs tr.sp-wbs-main td { font-weight: 600; }
	.sp-wbs tr.sp-wbs-sub td:nth-child(1), .sp-wbs tr.sp-wbs-sub td:nth-child(2) { padding-left: 22px; }
	.sp-report { display: grid; grid-template-columns: 1fr 1fr; gap: 10px 18px; font-size: var(--text-sm); margin-bottom: 10px; }
	.sp-photos { display: flex; gap: 8px; margin-top: 10px; }
	.sp-photos a { flex: 1; position: relative; }
	.sp-photos img { width: 100%; height: 90px; object-fit: cover; border-radius: var(--border-radius); }
	.sp-photos span { position: absolute; left: 6px; bottom: 4px; color: #fff; font-size: 10px; text-shadow: 0 1px 2px #000; }
	.sp-mini { display: flex; justify-content: space-between; gap: 10px; font-size: var(--text-sm); }
	.sp-mini-v { font-size: 20px; font-weight: 700; color: var(--heading-color); }
	.sp-mini-v small { font-size: var(--text-xs); font-weight: 400; color: var(--text-muted); }
	.sp-mini-col { flex-direction: column; gap: 6px; }
	.sp-mini-col > div { display: flex; justify-content: space-between; }
	.sp-pkg { display: flex; justify-content: space-between; font-size: var(--text-sm); padding: 4px 0; }
	`;
	$("<style id='site-progress-style'>").text(css).appendTo("head");
}
