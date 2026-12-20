(() => {
	const route = "asysia-inventory";
	const gray = "#8695a5", green = "#198456", orange = "#df811b", red = "#d7444d";
	// Keep the legend, chart and table keyed to the same categories even when one is absent.
	const abc = { A: "#075459", B: "#0a938d", C: "#73d1bf", N: gray };
	const scales = {
		order_status: { Overdue: red, "Due today": orange, Upcoming: green },
		abc_company: abc, abc_warehouse: abc,
		xyz: { X: green, Y: orange, Z: red, N: gray },
		risk: { critical: red, high: orange, low: green, "no demand": gray, unknown: gray },
		activity: { active: green, slow: orange, nonmoving: red, "insufficient history": gray },
	};
	const rank = (field, key) => {
		const i = Object.keys(scales[field] || {}).indexOf(key);
		return i === -1 ? 99 : i;
	};
	const hints = {
		sequence: "Remaining quantities follow this allocation sequence, even if the table is sorted.",
		abc_company: "Item consumption value ranked across visible warehouses.",
		abc_warehouse: "Consumption value ranked within the warehouse.",
		xyz: "Demand variability including zero periods. N means no recorded demand.",
		cv: "Population standard deviation divided by mean demand, including zeros.",
		adi: "Observed periods divided by periods with demand.",
		positive_cv_squared: "Population variance of positive demand totals divided by their squared mean.",
		strategy: "Advisory only. Based on warehouse ABC and selected XYZ period.",
		turnover: "Net consumption cost divided by average inventory value over the selected period.",
		annual_turnover: "Period turnover multiplied by 365 and divided by inclusive days.",
		coverage_days: "Nonnegative on-hand divided by daily gross demand.",
		protected_qty: "Reservations plus safety stock and demand over the protected window.",
		transferable: "Source capacity before any allocation, rounded down for whole stock units.",
		remaining_surplus: "Source capacity after this and all earlier allocations.",
		remaining_shortage: "Unrounded destination gap after this and all earlier allocations.",
		shortage_qty: "Original analytical gap before transfers. Can be fractional.",
		residual_qty: "Analytical shortage after internal coverage, before rounding.",
		qty: "Suggested stock units. Whole-unit recommendations round the initial gap up once.",
		inventory_value: "Suggested quantity multiplied by the source inventory valuation rate.",
		estimated_cost: "Latest permitted positive net receipt price per stock unit in this window times suggested units.",
		avoidance_value: "Estimated gross procurement displaced at receipt cost. Excludes transfer costs.",
		required_by: "First projected depletion or safety shortfall after earlier transfers.",
		order_status: "Compared with the site calculation date, including historical simulations.",
		order_by: "Required date less configured lead days. Past dates indicate urgency.",
		stockout_date: "Projected depletion before suggested actions, including dated supply when available.",
		min_order_qty: "Item minimum shown for review. Suggested quantities are unchanged.",
		incoming_qty: "Authorized scheduled receipts within the planning horizon.",
	};
	const precision = (key, fallback) => {
		const value = frappe.boot?.sysdefaults?.[key];
		return /^([0-9]|10)$/.test(String(value)) ? Number(value) : fallback;
	};
	const n = (value, digits = 2) => value == null ? "—" :
		value.toLocaleString(undefined, { maximumFractionDigits: digits });
	const total = (rows, key) => rows.some(r => r[key] == null) ? null :
		rows.reduce((sum, r) => sum + r[key], 0);
	const median = values => {
		const sorted = values.filter(v => v != null).sort((a, b) => a - b);
		const mid = Math.floor(sorted.length / 2);
		return sorted.length ? (sorted[mid] + sorted[sorted.length - 1 - mid]) / 2 : null;
	};
	const element = (parent, tag, cls = "", text) => {
		const el = document.createElement(tag);
		el.className = cls;
		if (text != null) el.textContent = text;
		parent.append(el);
		return el;
	};
	const button = (parent, cls, label, action) => {
		const el = element(parent, "button", cls, label);
		el.type = "button";
		el.addEventListener("click", action);
		return el;
	};
	const csvCell = value => {
		let s = String(value ?? "");
		if (typeof value === "string" && /^[\s\p{Cc}\p{Cf}]*[=+@\-＝＋－＠\t\r\n]/u.test(s)) s = "'" + s;
		return '"' + s.replaceAll('"', '""') + '"';
	};
	const columns = {
		sequence: "Allocation #", source_on_hand: "Source on hand", protected_qty: "Protected qty", transferable: "Initial surplus",
		remaining_surplus: "Surplus left", remaining_shortage: "Gap left", inventory_value: "Est. inventory value",
		avoidance_value: "Est. gross avoidance", required_by: "Required by", order_by: "Order by",
		order_status: "Order status", calculated_on: "Calculated on",
		net_unit_price: "Net price / stock unit", price_source: "Price evidence",
		internal_qty: "Transfer coverage", residual_qty: "Residual gap", min_order_qty: "MOQ",
		procurement_lead_days: "Lead days", estimated_cost: "Est. cost", priority: "Priority",
		explanation: "Explanation", breakdown: "Warehouse breakdown", warehouses: "Warehouses",
		strategy: "Advisory strategy", period_count: "XYZ periods",
		item_code: "Item", item_name: "Item name", item_group: "Item group", warehouse: "Warehouse",
		stock_uom: "UOM", actual_qty: "On hand", stock_value: "Inventory value", opening_qty: "Opening qty",
		opening_source: "Opening evidence", opening_value: "Opening value", average_qty: "Average qty",
		average_value: "Average value", gross_qty: "Gross demand", gross_value: "Gross consumption",
		net_qty: "Net demand", net_value: "Net consumption", turnover: "Turns", annual_turnover: "Annual turns",
		coverage_days: "Coverage (days)", days_inventory: "Inventory days", abc_company: "ABC · scope",
		abc_warehouse: "ABC · warehouse", xyz: "XYZ", cv: "CV", adi: "ADI", positive_cv_squared: "Size CV²",
		demand_pattern: "Demand pattern", demand_days: "Demand days", activity: "Activity",
		inactive_days_observed: "Idle days", last_demand: "Last demand", daily_demand: "Demand / day",
		target_qty: "Target qty", excess_qty: "Excess qty", excess_value: "Excess value",
		risk: "Risk", shortage_qty: "Shortage", stockout_date: "Stockout date", action: "Suggested action",
		protected_reservations: "Reserved", available_qty: "Available", incoming_qty: "Incoming",
		safety_stock: "Safety stock", lead_time_days: "Lead days", can_donate: "Can donate",
		can_receive: "Can receive", source: "Source", target: "Destination", qty: "Suggested qty",
	};
	const views = {
		positions: ["Item & warehouse", "item_code warehouse item_name actual_qty stock_uom stock_value abc_company abc_warehouse xyz demand_pattern risk stockout_date activity turnover annual_turnover coverage_days days_inventory gross_qty gross_value net_qty net_value opening_qty opening_value opening_source average_qty average_value daily_demand demand_days cv adi positive_cv_squared period_count strategy item_group"],
		excess: ["Excess", "item_code warehouse item_name excess_qty stock_uom excess_value target_qty available_qty protected_reservations can_donate activity"],
		slow: ["Slow & nonmoving", "item_code warehouse item_name activity inactive_days_observed last_demand actual_qty stock_uom stock_value excess_value"],
		risk: ["Stockout risk", "item_code warehouse item_name risk stockout_date shortage_qty stock_uom available_qty protected_reservations safety_stock procurement_lead_days daily_demand incoming_qty can_receive action"],
		transfers: ["Transfers", "item_code source target item_name qty stock_uom sequence priority required_by source_on_hand protected_qty transferable shortage_qty remaining_surplus remaining_shortage inventory_value avoidance_value explanation"],
		procurement: ["Purchases", "item_code warehouse item_name qty stock_uom order_status order_by priority required_by stockout_date actual_qty protected_reservations incoming_qty shortage_qty internal_qty residual_qty min_order_qty procurement_lead_days estimated_cost net_unit_price price_source calculated_on explanation"],
		consolidated: ["By item", "item_code item_name qty stock_uom warehouses breakdown estimated_cost order_status order_by calculated_on"],
	};
	const tables = data => ({
		positions: data.positions, excess: data.positions.filter(p => p.excess_qty > 0),
		slow: data.positions.filter(p => ["slow", "nonmoving"].includes(p.activity)),
		risk: data.positions.filter(p => ["critical", "high"].includes(p.risk)),
		transfers: data.transfers, procurement: data.procurement, consolidated: data.consolidated || [],
	});
	const fieldsFor = view => views[view][1].split(" ");
	const columnWidth = k => {
		if (k === "item_code") return 150;
		if (["breakdown", "strategy", "explanation", "action"].includes(k)) return 310;
		if (["warehouse", "source", "target", "item_name"].includes(k)) return 205;
		if (moneyFields.has(k)) return 188;
		return Math.min(196, Math.max(100, 48 + columns[k].length * 7));
	};
	const compare = new Intl.Collator(undefined, { numeric: true, sensitivity: "base" });
	const moneyFields = new Set(["net_unit_price", "inventory_value", "estimated_cost", "avoidance_value", "stock_value", "excess_value", "gross_value", "net_value", "average_value", "opening_value"]);
	const match = (row, filter) => !filter || Object.entries(filter).every(([k, v]) => row[k] === v);

	class Dashboard {
		constructor(wrapper) {
			this.page = frappe.ui.make_app_page({
				parent: wrapper, title: __("ASYSIA Advanced Inventory Analysis"), single_column: true,
			});
			this.version = 0;
			this.pageSize = 25;
			this.hidden = new Map();
			this.charts = [];
			this.controls = {};
			this.page.set_primary_action(__("Refresh"), () => this.refresh(), "refresh");
			if (frappe.user.has_role("System Manager")) {
				this.page.add_inner_button(__("Settings"), () =>
					frappe.set_route("Form", "ASYSIA Inventory Settings", "ASYSIA Inventory Settings"));
			}
			const root = element(this.page.main[0], "div", "asy-inventory");
			const filters = element(root, "div", "asy-filters");
			this.body = element(root, "div", "asy-content");
			this.body.setAttribute("aria-live", "polite");
			const today = frappe.datetime.get_today();
			const field = (name, label, options, value, query) => {
				const host = element(filters, "div", "asy-field");
				const df = {
					fieldname: name, label: __(label), fieldtype: name === "period" ? "Select" : options ? "Link" : "Date",
					options, default: value, get_query: query, reqd: ["company", "start", "end"].includes(name),
					change: () => {
						if (name === "company") this.controls.warehouse?.set_value("");
						if (name === "item_group") this.controls.item_code?.set_value("");
						if (this.active) this.clear(__("Filters changed. Refresh to apply."));
					},
				};
				const ctrl = frappe.ui.form.make_control({ parent: $(host), df, render_input: true });
				this.controls[name] = ctrl;
				if (value) ctrl.set_input(value);
			};
			field("company", "Company", "Company", frappe.defaults.get_user_default("Company"));
			field("warehouse", "Warehouse", "Warehouse", null, () =>
				({ filters: { company: this.controls.company.get_value(), is_group: 0 } }));
			field("item_group", "Item group", "Item Group");
			field("item_code", "Item", "Item", null, () => {
				const group = this.controls.item_group.get_value();
				return { filters: { is_stock_item: 1, ...(group ? { item_group: group } : {}) } };
			});
			field("start", "Analysis start", null, frappe.datetime.add_days(today, -179));
			field("end", "Analysis end", null, today);
			field("period", "XYZ period", "Daily\nWeekly\nMonthly", "Daily");
			$(wrapper).on("hide", () => { this.active = false; this.clear(""); });
		}

		clear(message) {
			this.version++;
			this.closeDialog();
			for (const chart of this.charts) chart?.destroy?.();
			this.charts = [];
			this.data = this.rows = this.details = this.args = this.filter = null;
			this.body.replaceChildren();
			if (message) element(this.body, "div", "asy-state", message);
		}

		async refresh() {
			this.active = true;
			const args = Object.fromEntries(Object.entries(this.controls)
				.map(([key, ctrl]) => [key, ctrl.get_value()]).filter(([, value]) => value));
			args.period = (args.period || "daily").toLowerCase();
			if (!args.company || !args.start || !args.end) {
				this.clear(__("Select a company and analysis dates, then refresh."));
				return;
			}
			this.clear(__("Calculating inventory and replenishment needs…"));
			const version = this.version;
			try {
				const { message } = await frappe.call({ method: "asysia_inventory.api.dashboard", args: { ...args } });
				if (version !== this.version) return;
				if (!message.positions.length) {
					this.clear(__("No visible inventory positions match these filters."));
					return;
				}
				this.args = args;
				this.data = message;
				this.rows = tables(message);
				this.body.replaceChildren();
				this.draw();
			} catch (error) {
				if (version === this.version) this.clear(__("Unable to load inventory. Check access and filters, then refresh."));
			}
		}

		money(value) {
			return value == null ? "—" : this.currency.format(value);
		}

		draw() {
			const d = this.data;
			this.qtyDigits = precision("float_precision", 3);
			const digits = precision("currency_precision", null);
			const fraction = digits == null ? {} : { minimumFractionDigits: digits, maximumFractionDigits: digits };
			this.currency = /^[A-Z]{3}$/.test(d.currency)
				? new Intl.NumberFormat(undefined, { style: "currency", currency: d.currency, ...fraction })
				: { format: v => n(v) + " " + d.currency };
			const meta = element(this.body, "div", "asy-meta");
			element(meta, "span", d.current ? "asy-live" : "asy-past",
				d.current ? __("Current planning") : __("Historical simulation"));
			element(meta, "strong", "", d.company + " · " + d.currency);
			element(meta, "span", "", d.start + " – " + d.end);
			element(meta, "span", "asy-stamp", __("Calculated") + " " + String(d.as_of ?? "").split(".")[0] + " · " + __("site time"));
			const note = d.current
				? __("Live Bin balances, reservations and visible scheduled receipts. Today is a partial day.")
				: __("Ledger closes with current item settings. Reservations and orders are excluded. Suggestions are simulated.");
			element(this.body, "p", "asy-note", note);
			if (d.warnings.length) element(this.body, "div", "asy-warning", d.warnings.join(" · "));
			const info = element(this.body, "details", "asy-method");
			element(info, "summary", "", __("Scope and assumptions"));
			element(info, "p", "", __("All totals and rankings use visible positions in the selected scope. Item group is exact. A dash means unavailable. Turnover uses total net consumption over total average value. Coverage is the median of defined position coverage. Constant daily demand and immediate transfers are assumed. No documents are created."));
			element(info, "p", "", __("Target / planning / critical / high (days)") + " · " +
				[d.policy.coverage, d.policy.horizon, d.policy.critical, d.policy.high].join(" / ") +
				" · " + __("Lead time and safety stock still apply."));
			element(info, "p", "asy-note", __("XYZ and ADI use calendar periods, including partial boundaries and zeros. Replenishment and turnover always use daily history. Fractional gaps are analytical estimates. Suggested quantities follow the stock UOM."));
			element(info, "p", "asy-note", __("Redistribution uses source valuation. Procurement estimates use visible net purchase receipt prices within the window. Gross purchase avoidance is potential spend displaced before transfer costs. It is not realized savings."));
			this.cards();
			const heading = element(this.body, "div", "asy-heading");
			element(heading, "h3", "", __("Inventory breakdown"));
			element(heading, "span", "", __("Select a category or matrix cell to inspect positions"));
			const charts = element(this.body, "div", "asy-charts");
			this.details = element(this.body, "section", "asy-details");
			this.open("positions", null, false);
			this.plots(charts);
		}

		cards() {
			const grid = element(this.body, "div", "asy-cards");
			const { positions: rows, excess, risk, slow, transfers, procurement } = this.rows;
			const card = (name, value, detail, view, tone = "") => {
				const el = button(grid, "asy-card " + tone, "", () => this.open(view));
				element(el, "span", "", __(name));
				element(el, "strong", "", value);
				element(el, "small", "", detail);
			};
			const byUnit = (lines, field) => {
				const quantities = new Map();
				for (const p of lines) quantities.set(p.stock_uom, (quantities.get(p.stock_uom) || 0) + p[field]);
				return [...quantities].map(([unit, qty]) => n(qty, this.qtyDigits) + " " + unit).join(" · ");
			};
			const inventory = total(rows, "stock_value"), excessValue = total(rows, "excess_value");
			const average = total(rows, "average_value"), net = total(rows, "net_value");
			const critical = risk.filter(r => r.risk === "critical").length;
			const idle = slow.filter(r => r.activity === "nonmoving").length;
			card("Inventory value", this.money(inventory), n(rows.length) + " " + __("positions"), "positions", "asy-primary");
			const share = inventory > 0 && excessValue != null ? n(100 * excessValue / inventory) + "%" : "—";
			card("Excess value", this.money(excessValue), share + " " + __("of inventory") + " · " +
				(byUnit(excess, "excess_qty") || __("No measured surplus")), "excess");
			const turns = average > 0 && net != null && net >= 0 ? net / average : null;
			const days = 1 + (Date.parse(this.data.end) - Date.parse(this.data.start)) / 86400000;
			const multiple = value => value == null ? "—" : n(value) + "×";
			card("Aggregate turnover", multiple(turns),
				__("Annualized") + " " + multiple(turns == null ? null : turns * 365 / days) +
				" · " + __("Position median") + " " + multiple(median(rows.map(p => p.turnover))), "positions");
			card("Median coverage", n(median(rows.map(p => p.coverage_days))), __("Days of forward demand"), "positions");
			card("Stockout risk", n(risk.length), n(critical) + " " + __("critical") + " · " + n(risk.length - critical) + " " + __("high"), "risk", "asy-alert");
			card("Inactive inventory", n(slow.length), n(slow.length - idle) + " " + __("slow") + " · " + n(idle) + " " + __("nonmoving"), "slow");
			card("Internal transfers", n(transfers.length), __("Suggested movements"), "transfers");
			card("Residual purchases", n(procurement.length), __("After internal transfers"), "procurement");
			card("Est. redistribution value", this.money(total(transfers, "inventory_value")), __("At source valuation"), "transfers");
			card("Potential purchases avoided", byUnit(transfers, "qty") || "—", __("Stock units by UOM"), "transfers");
			card("Est. gross purchase avoidance", this.money(total(transfers, "avoidance_value")), __("Before costs · not realized savings"), "transfers");
			card("Est. residual purchase value", this.money(total(procurement, "estimated_cost")), __("At observed receipt prices"), "consolidated");
		}

		plots(grid) {
			const rows = this.rows.positions;
			const byItem = [...new Map(rows.map(p => [p.item_code, p])).values()];
			const plot = (title, field, source, valueKey = null, type = "bar") => {
				const panel = element(grid, "section", "asy-plot");
				element(panel, "h4", "", __(title));
				const grouped = new Map();
				for (const r of source) {
					const label = r[field];
					if (!grouped.has(label)) grouped.set(label, []);
					grouped.get(label).push(r);
				}
				const series = [...grouped].map(([key, group]) =>
					({ key, value: valueKey ? total(group, valueKey) : group.length }));
				series.sort((a, b) => valueKey ? b.value - a.value :
					rank(field, a.key) - rank(field, b.key) || compare.compare(a.key, b.key));
				const color = key => scales[field]?.[key] || (scales[field] ? gray : "#087f8c");
				const denominator = valueKey ? total(series, "value") : source.length;
				const percent = value => denominator > 0 && value != null ? n(100 * value / denominator, 1) + "%" : "—";
				const chart = element(panel, "div", "asy-plot-body");
				const visible = series.filter(s => s.value != null).slice(0, 12);
				const version = this.version;
				const drill = key => {
					if (version === this.version) this.open("positions", { [field]: key });
				};
				// Use short static axis identifiers for warehouse names. Full names stay in text nodes.
				const labels = visible.map((s, i) => valueKey ? "W" + (i + 1) : __(s.key || "Unknown"));
				if (visible.some(s => s.value !== 0)) {
					const config = {
						type, height: 194, animate: 0, colors: visible.map(s => color(s.key)), isNavigable: true,
						fieldtype: valueKey ? "Currency" : "Int", currency: this.data.currency,
						data: { labels, datasets: [{ name: valueKey ? this.data.currency : __(field === "abc_company" ? "Items" : "Positions"),
							values: visible.map(s => s.value) }] },
					};
					try {
						const native = frappe.ui.chart;
						const modern = native?.is_classic && !native.is_classic(config);
						const options = modern ? {
							type, height: config.height, fieldtype: config.fieldtype, currency: config.currency,
							data: visible.map((s, i) => ({ label: labels[i], value: s.value, index: i })),
							...(type === "donut"
								? { category: "label", value: "value", centerLabel: __("Total"), order: "rows",
									colors: Object.fromEntries(labels.map((label, i) => [label, config.colors[i]])) }
								: { x: "label", y: "value", seriesConfig: { value: { color: "#087f8c", label: config.data.datasets[0].name } } }),
							onSelect: event => {
								const record = event.row ?? event.rows?.[0];
								if (record && visible[record.index]) drill(visible[record.index].key);
							},
						} : config;
						const handle = native ? native(chart, options) : new frappe.Chart(chart, options);
						this.charts.push(handle);
						chart.addEventListener("data-select", e => {
							if (visible[e.index]) drill(visible[e.index].key);
						});
					} catch {
						chart.replaceChildren();
						element(chart, "p", "asy-note", __("Chart unavailable. Use the categories below."));
					}
				} else {
					element(chart, "p", "asy-note", __("No measurable values"));
				}
				const legend = element(panel, "div", "asy-legend");
				for (const s of series) {
					const i = visible.indexOf(s);
					const label = (valueKey && i >= 0 ? labels[i] + " · " : "") + (s.key ?? __("Unknown"));
					const el = button(legend, "", label, () => drill(s.key));
					const amount = valueKey ? this.money(s.value) : n(s.value);
					el.style.setProperty("--series", color(s.key));
					el.title = label + " · " + amount + " · " + percent(s.value);
					element(el, "b", "", amount + " · " + percent(s.value));
				}
			};
			plot("ABC · items in scope", "abc_company", byItem, null, "donut");
			plot("XYZ · " + (this.data.period || "daily") + " variability", "xyz", rows, null, "donut");
			const matrix = element(grid, "section", "asy-plot");
			element(matrix, "h4", "", __("ABC × XYZ · warehouse positions"));
			const cells = element(matrix, "div", "asy-matrix");
			const axes = ["A", "B", "C", "N"];
			if (rows.some(p => p.abc_warehouse == null)) axes.push(null);
			const xs = ["X", "Y", "Z", "N"];
			if (rows.some(p => p.xyz == null)) xs.push(null);
			cells.style.setProperty("--cols", xs.length);
			for (const label of ["ABC / XYZ", ...xs.map(x => x ?? "?")]) element(cells, "b", "", label);
			for (const a of axes) {
				element(cells, "b", "", a ?? "?");
				for (const x of xs) {
					const filter = { abc_warehouse: a, xyz: x };
					const count = rows.filter(p => match(p, filter)).length;
					const cell = button(cells, "", n(count), () => this.open("positions", filter));
					cell.disabled = !count;
					cell.title = (a ?? "?") + (x ?? "?") + " · " + n(100 * count / rows.length, 1) +
						"% · " + (rows.find(p => match(p, filter))?.strategy || __("No advisory strategy"));
					cell.style.setProperty("--weight", String(0.08 + 0.62 * Math.sqrt(count / rows.length)));
					cell.setAttribute("aria-label", (a ?? "?") + (x ?? "?") + " · " + count);
				}
			}
			element(matrix, "p", "asy-note", __("N indicates zero consumption. ? indicates unknown cost or insufficient demand periods."));
			plot("Demand patterns · ADI and CV²", "demand_pattern", rows);
			plot("Stockout risk · positions", "risk", rows, null, "donut");
			plot("Inventory activity · positions", "activity", rows, null, "donut");
			plot("Inventory value by warehouse · top 12", "warehouse", rows, "stock_value");
			plot("Excess value by warehouse · top 12", "warehouse", rows, "excess_value");
		}

		closeDialog() {
			if (!this.dialog) return;
			const dialog = this.dialog;
			this.dialog = null;
			this.body.append(this.details);
			dialog.close();
			dialog.remove();
			this.expand.textContent = __("Full screen");
		}

		toggleDialog() {
			if (this.dialog) return this.closeDialog();
			const dialog = element(document.body, "dialog", "asy-inventory asy-expanded");
			this.dialog = dialog;
			dialog.setAttribute("aria-label", __("Inventory details"));
			dialog.append(this.details);
			dialog.addEventListener("cancel", e => { e.preventDefault(); this.closeDialog(); });
			this.expand.textContent = __("Exit full screen");
			dialog.showModal();
		}

		fields() {
			return fieldsFor(this.view).filter(k => !this.hidden.get(this.view)?.has(k));
		}

		configure(tools) {
			const choices = element(tools, "details", "asy-choices");
			element(choices, "summary", "btn btn-default btn-sm", __("Columns"));
			const list = element(choices, "div", "asy-column-list");
			if (!this.hidden.has(this.view)) this.hidden.set(this.view, new Set());
			const hidden = this.hidden.get(this.view);
			for (const k of fieldsFor(this.view)) {
				const label = element(list, "label");
				const choice = element(label, "input");
				choice.type = "checkbox";
				choice.disabled = k === "item_code" || k === "stock_uom";
				choice.checked = !hidden.has(k);
				element(label, "span", "", __(columns[k]));
				choice.addEventListener("change", () => {
					if (choice.checked) hidden.delete(k);
					else hidden.add(k);
					if (hidden.has(this.sort)) { this.sort = "item_code"; this.direction = 1; }
					this.offset = 0;
					this.table();
				});
			}
			const size = element(tools, "select", "form-control input-sm asy-size");
			size.setAttribute("aria-label", __("Rows per page"));
			for (const count of [10, 25, 50, 100]) {
				const option = element(size, "option", "", count + " " + __("rows"));
				option.value = count;
				option.selected = count === this.pageSize;
			}
			size.addEventListener("change", () => {
				this.pageSize = Number(size.value);
				this.offset = 0;
				this.table();
			});
		}

		open(view, filter = null, scroll = true) {
			this.view = view;
			this.filter = filter;
			this.query = "";
			this.offset = 0;
			this.sort = view === "transfers" && this.fields().includes("sequence") ? "sequence" : fieldsFor(view)[0];
			this.direction = 1;
			const section = this.details;
			section.replaceChildren();
			const head = element(section, "div", "asy-heading");
			element(head, "h3", "", __("Position details"));
			this.expand = button(head, "btn btn-default btn-sm",
				__(this.dialog ? "Exit full screen" : "Full screen"), () => this.toggleDialog());
			if (this.data.can_export) {
				const download = button(head, "btn btn-default btn-sm", __("Export CSV"), () => this.export(download));
			}
			const tabs = element(section, "div", "asy-tabs");
			for (const [id, [label]] of Object.entries(views)) {
				const tab = button(tabs, "", __(label) + " · " + n(this.rows[id].length), () => this.open(id));
				tab.setAttribute("aria-pressed", String(id === view));
			}
			const tools = element(section, "div", "asy-tools");
			const search = element(tools, "input", "form-control input-sm");
			search.type = "search";
			search.placeholder = __("Search this table");
			search.setAttribute("aria-label", search.placeholder);
			search.addEventListener("input", () => {
				this.query = search.value.toLocaleLowerCase().trim();
				this.offset = 0;
				this.table();
			});
			if (filter) {
				const label = Object.entries(filter).map(([k, v]) => __(columns[k]) + " = " + (v ?? "?")).join(" · ");
				button(tools, "btn btn-default btn-sm", label + " ×", () => this.open(view));
			}
			this.configure(tools);
			button(tools, "btn btn-default btn-sm", __("Reset drill-down"), () => this.open(view, null, false));
			if (["transfers", "procurement", "consolidated"].includes(view)) {
				element(section, "p", "asy-note", __("Gaps are estimates. Suggested quantities respect whole-unit rules. A dash means unavailable. Receipt costs are estimates, not quotes."));
			}
			this.results = element(section, "div");
			this.table();
			if (scroll) section.scrollIntoView({ block: "start" });
		}

		selected(rows) {
			const fields = this.fields();
			const key = this.sort;
			return rows[this.view].filter(row => match(row, this.filter) && (!this.query ||
				fields.some(k => String(row[k] ?? "").toLocaleLowerCase().includes(this.query))
			)).sort((a, b) => {
				if (a[key] == null || b[key] == null) return Number(a[key] == null) - Number(b[key] == null);
				const order = typeof a[key] === "number" ? a[key] - b[key] : compare.compare(a[key], b[key]);
				return this.direction * order;
			});
		}

		table() {
			const rows = this.selected(this.rows);
			this.results.replaceChildren();
			if (!rows.length) {
				element(this.results, "div", "asy-state", __("No matching rows"));
				return;
			}
			const pageSize = this.pageSize;
			const fields = this.fields();
			const box = element(this.results, "div", "asy-scroll");
			const table = element(box, "table", "asy-table");
			table.style.setProperty("width", fields.reduce((sum, k) => sum + columnWidth(k), 0) + "px");
			const header = element(element(table, "thead"), "tr");
			for (const k of fields) {
				const th = element(header, "th");
				th.style.setProperty("width", columnWidth(k) + "px");
				th.setAttribute("scope", "col");
				th.title = __(hints[k] || columns[k]);
				const active = this.sort === k;
				th.setAttribute("aria-sort", active ? (this.direction > 0 ? "ascending" : "descending") : "none");
				button(th, "", __(columns[k]) + (active ? (this.direction > 0 ? " ↑" : " ↓") : ""), () => {
					this.direction = active ? -this.direction : 1;
					this.sort = k;
					this.offset = 0;
					const x = box.scrollLeft;
					this.table();
					this.results.firstChild.scrollLeft = x;
				});
			}
			const body = element(table, "tbody");
			for (const row of rows.slice(this.offset, this.offset + pageSize)) {
				const tr = element(body, "tr");
				for (const k of fields) {
					const value = row[k];
					const whole = k === "qty" && row.must_be_whole_number;
					const text = value == null ? "—" : moneyFields.has(k) ? this.money(value)
						: typeof value === "number" ? n(value, whole && Number.isInteger(value) ? 0 : Math.max(k === "qty" ? 0 : 3, this.qtyDigits))
						: typeof value === "boolean" ? __(value ? "Yes" : "No") : value;
					const cell = element(tr, "td", typeof value === "number" ? "asy-number" : "");
					cell.setAttribute("data-column", k);
					cell.title = value == null ? __("Unavailable") : String(value);
					if (k === "item_code") {
						button(cell, "asy-link", text, () => {
							this.closeDialog();
							frappe.set_route("Form", "Item", value);
						});
					} else {
						const color = (k === "priority" ? scales.risk : scales[k])?.[value];
						const label = element(cell, "span", color ? "asy-badge" : "", text);
						if (color) label.style.setProperty("--series", color);
					}
				}
			}
			const footer = element(this.results, "div", "asy-footer");
			const move = by => { this.offset += by; this.table(); };
			button(footer, "btn btn-default btn-sm", __("Previous"), () => move(-pageSize)).disabled = !this.offset;
			element(footer, "span", "", (this.offset + 1) + "–" + Math.min(rows.length, this.offset + pageSize) + " / " + n(rows.length));
			button(footer, "btn btn-default btn-sm", __("Next"), () => move(pageSize)).disabled = this.offset + pageSize >= rows.length;
		}

		async export(btn) {
			btn.disabled = true;
			const version = this.version;
			try {
				const { message } = await frappe.call({
					method: "asysia_inventory.api.dashboard", args: { ...this.args, exporting: 1 },
				});
				if (version !== this.version || !btn.isConnected) return;
				if (!message.can_export) {
					this.clear(__("Export unavailable. Refresh to check your access."));
					return;
				}
				const fields = this.fields();
				const lines = [["Company", "Currency", "From", "To", "Mode", "XYZ period", ...fields.map(k => __(columns[k]))]];
				for (const row of this.selected(tables(message))) {
					lines.push([message.company, message.currency, message.start, message.end,
						message.current ? "Current" : "Simulation", message.period, ...fields.map(k => row[k])]);
				}
				const csv = lines.map(line => line.map(csvCell).join(",")).join("\r\n");
				const url = URL.createObjectURL(new Blob(["\ufeff", csv], { type: "text/csv;charset=utf-8" }));
				const link = document.createElement("a");
				link.href = url;
				link.download = "asysia-" + this.view + "-" + message.end + ".csv";
				link.click();
				setTimeout(() => URL.revokeObjectURL(url), 1000);
			} catch {
				if (version === this.version) this.clear(__("Export failed. Refresh to check your access."));
			} finally {
				btn.disabled = false;
			}
		}
	}

	frappe.pages[route].on_page_load = wrapper => { wrapper.inventory = new Dashboard(wrapper); };
	frappe.pages[route].on_page_show = wrapper => wrapper.inventory.refresh();
})();
