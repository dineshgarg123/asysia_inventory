// Dependency-free Desk boundary harness. Real Frappe rendering requires browser verification.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");
const source = fs.readFileSync(path.resolve(__dirname,
	"../asysia_advanced_inventory_analysis/page/asysia_inventory/asysia_inventory.js"), "utf8");

class Element {
	constructor(tag) {
		this.tag = tag;
		this.children = [];
		this.events = {};
		this.style = { setProperty(name, value) { this[name] = value; } };
		this.isConnected = true;
	}
	append(node) {
		node.remove();
		node.parent = this;
		this.children.push(node);
	}
	remove() {
		if (this.parent) this.parent.children = this.parent.children.filter(c => c !== this);
		this.parent = null;
	}
	showModal() { this.open = true; }
	close() { this.open = false; }
	get firstChild() { return this.children[0]; }
	replaceChildren() { this.children = []; }
	addEventListener(name, fn) { this.events[name] = fn; }
	setAttribute(name, val) { this[name] = val; }
	scrollIntoView() {}
	click() { return this.events.click?.(); }
	all(tag) { return [...(this.tag === tag ? [this] : []), ...this.children.flatMap(n => n.all(tag))]; }
}

function sample() {
	return {
		company: "Company", currency: "USD", current: true, policy: {}, warnings: [], can_export: true,
		start: "2026-01-01", end: "2026-01-31", transfers: [], procurement: [],
		positions: Array.from({ length: 28 }, (_, i) => ({
			item_code: i ? "Item " + i : '=1+"2"', stock_uom: "kg", warehouse: "W",
			actual_qty: i, stock_value: i * 10, excess_value: 10, excess_qty: 1, net_value: 3,
			average_value: 4, coverage_days: 10, abc_company: "A", abc_warehouse: "A",
			xyz: i ? "Z" : "N", demand_pattern: "lumpy", risk: "high", activity: "slow",
		})),
	};
}

function desk() {
	const wrapper = {};
	const page = { main: [new Element("main")], set_primary_action() {} };
	const calls = [], charts = [], files = [];
	const frappe = {
		pages: { "asysia-inventory": wrapper },
		ui: {
			make_app_page: () => page,
			form: { make_control: ({ df }) => ({
				df, get_value() { return this.value; }, set_input(v) { this.value = v; }, set_value(v) { this.value = v; },
			}) },
			chart: (el, config) => {
				const handle = { el, config, destroy() { this.destroyed = true; } };
				charts.push(handle);
				return handle;
			},
		},
		user: { has_role: () => false }, defaults: { get_user_default: () => "Company" },
		datetime: { get_today: () => "2026-01-31", add_days: () => "2026-01-01" },
		call: async request => { calls.push(request); return { message: sample() }; },
	};
	vm.runInNewContext(source, {
		document: { body: new Element("body"), createElement: tag => new Element(tag) },
		URL: { createObjectURL: blob => files.push(blob) }, Blob, setTimeout() {},
		frappe, __: s => s, $: obj => ({ on: (evt, fn) => { obj[evt] = fn; } }),
	});
	wrapper.on_page_load(wrapper);
	return { wrapper, ui: wrapper.inventory, frappe, calls, charts, files };
}

test("native charts, matrix, search, numeric sorting and pagination reuse the scope", async () => {
	const { ui, wrapper, calls, charts } = desk();
	await wrapper.on_page_show(wrapper);
	assert.equal(calls.length, 1);
	assert.equal(charts.length, 7);
	assert.equal(ui.results.all("tbody")[0].children.length, 25);
	ui.results.all("button").find(b => b.textContent === "Next").click();
	assert.equal(ui.results.all("tbody")[0].children.length, 3);
	ui.results.all("button").find(b => b.textContent === "On hand").click();
	ui.results.all("button").find(b => b.textContent === "On hand ↑").click();
	assert.equal(ui.selected(ui.rows)[0].actual_qty, 27);
	const input = ui.details.all("input")[0];
	input.value = "item 17";
	input.events.input();
	assert.equal(ui.selected(ui.rows).length, 1);
	ui.body.all("button").find(b => b["aria-label"] === "AN · 1").click();
	assert.equal(ui.selected(ui.rows).length, 1);
	charts[1].el.events["data-select"]({ index: charts[1].config.data.labels.indexOf("Z") });
	assert.equal(ui.selected(ui.rows).length, 27);
	assert.equal(calls.length, 1);
	wrapper.hide();
	assert.equal(ui.data, null);
	assert.ok(charts.every(c => c.destroyed));
});

test("CSV rechecks permission, includes all pages and quotes spreadsheet formulas", async () => {
	const { ui, calls, files } = desk();
	await ui.refresh();
	await ui.details.all("button").find(b => b.textContent === "Export CSV").click();
	assert.equal(calls[1].args.exporting, 1);
	const csv = await files[0].text();
	assert.equal(csv.split("\r\n").length, 29);
	assert.ok(csv.includes(`"'=1+""2"""`));
});

test("a stale response cannot repopulate a cleared view", async () => {
	const { ui, frappe } = desk();
	let reply;
	frappe.call = () => new Promise(resolve => { reply = resolve; });
	const pending = ui.refresh();
	ui.controls.warehouse.df.change();
	reply({ message: sample() });
	await pending;
	assert.equal(ui.data, null);
	assert.match(ui.body.firstChild.textContent, /Filters changed/);
});

test("empty, failed and restricted responses retain no old export controls", async () => {
	const { ui, frappe } = desk();
	frappe.call = async () => ({ message: { ...sample(), can_export: false } });
	await ui.refresh();
	assert.equal(ui.details.all("button").some(b => b.textContent === "Export CSV"), false);
	frappe.call = async () => ({ message: { positions: [] } });
	await ui.refresh();
	assert.match(ui.body.firstChild.textContent, /No visible/);
	frappe.call = async () => { throw Error("not permitted"); };
	await ui.refresh();
	assert.equal(ui.rows, null);
	assert.match(ui.body.firstChild.textContent, /Unable to load/);
});

test("v17 native bar and donut selections drill into the selected rows", async () => {
	const { ui, charts, frappe } = desk();
	frappe.ui.chart.is_classic = () => false;
	await ui.refresh();
	const donut = charts[1].config;
	donut.onSelect({ rows: [donut.data.find(r => r.label === "N")] });
	assert.equal(ui.selected(ui.rows).length, 1);
	const bar = charts[5].config;
	bar.onSelect({ row: bar.data[0] });
	assert.equal(ui.filter.warehouse, "W");
});

test("classification order, pinned category colors, percentage labels and reset", async () => {
	const { ui, charts, frappe } = desk();
	const message = sample();
	const risks = ["low", "high", "no demand", "critical"];
	const activity = ["nonmoving", "active", "slow"];
	message.positions.forEach((p, i) => {
		p.risk = risks[i % 4];
		p.activity = activity[i % 3];
		p.abc_company = ["C", "N", "A", "B"][i % 4];
		p.xyz = ["Y", "X", "Z", "N"][i % 4];
	});
	frappe.call = async () => ({ message });
	await ui.refresh();
	for (const [index, order, colors] of [
		[0, ["A", "B", "C", "N"], ["#075459", "#0a938d", "#73d1bf", "#8695a5"]],
		[1, ["X", "Y", "Z", "N"], ["#198456", "#df811b", "#d7444d", "#8695a5"]],
		[3, ["critical", "high", "low", "no demand"], ["#d7444d", "#df811b", "#198456", "#8695a5"]],
		[4, ["active", "slow", "nonmoving"], ["#198456", "#df811b", "#d7444d"]],
	]) {
		assert.deepEqual(Array.from(charts[index].config.data.labels), order);
		assert.deepEqual(Array.from(charts[index].config.colors), colors);
	}
	ui.body.all("button").find(b => b.title?.includes("critical · 7 · 25%")).click();
	assert.equal(ui.selected(ui.rows).length, 7);
	ui.details.all("button").find(b => b.textContent === "Reset drill-down").click();
	assert.equal(ui.selected(ui.rows).length, 28);
	assert.ok(ui.details.all("span").some(el => el.className === "asy-badge"));
	assert.ok(ui.details.all("th").some(el => el.title?.includes("annual") || el.title?.includes("365")));
});

test("column visibility, expanded dialog, page size and authorized export", async () => {
	const { ui, files, wrapper } = desk();
	await ui.refresh();
	const size = ui.details.all("select")[0];
	size.value = "10";
	size.events.change();
	assert.equal(ui.results.all("tbody")[0].children.length, 10);
	const checkbox = ui.details.all("label").find(label => label.children[1].textContent === "Item name").firstChild;
	checkbox.checked = false;
	checkbox.events.change();
	assert.ok(!ui.fields().includes("item_name"));
	ui.expand.click();
	assert.equal(ui.dialog.open, true);
	ui.dialog.events.cancel({ preventDefault() {} });
	assert.equal(ui.dialog, null);
	await ui.details.all("button").find(b => b.textContent === "Export CSV").click();
	const csv = await files[0].text();
	assert.ok(!csv.includes("Item name"));
	assert.equal(csv.split("\r\n").length, 29);
	ui.expand.click();
	wrapper.hide();
	assert.equal(ui.dialog, null);
});

test("annualization, excess share, unknown costs, UOM totals and period labels", async () => {
	const { ui, frappe, charts } = desk();
	const message = sample();
	message.as_of = "2026-01-31 13:15:12.12345";
	message.period = "monthly";
	message.end = "2026-01-10";
	for (const p of message.positions) {
		p.stock_value = 40;
		p.turnover = 1;
		p.xyz = null;
	}
	message.transfers = [
		{ qty: 2, stock_uom: "pcs", inventory_value: 21, avoidance_value: null },
		{ qty: .75, stock_uom: "kg", inventory_value: 10, avoidance_value: 24 },
	];
	message.procurement = [{ qty: 3, stock_uom: "pcs", estimated_cost: null }];
	message.consolidated = [{ item_code: "I", qty: 3, stock_uom: "pcs", warehouses: 1, breakdown: "W (3)" }];
	ui.controls.period.set_input("Monthly");
	frappe.call = async ({ args }) => {
		assert.equal(args.period, "monthly");
		return { message };
	};
	await ui.refresh();
	const card = name => ui.body.all("button").find(b => b.firstChild?.textContent === name);
	assert.match(card("Aggregate turnover").children[2].textContent, /27.38×.*1×/);
	assert.match(card("Excess value").children[2].textContent, /25%/);
	assert.match(card("Potential purchases avoided").children[1].textContent, /2 pcs · 0.75 kg/);
	assert.equal(card("Est. gross purchase avoidance").children[1].textContent, "—");
	assert.equal(card("Est. residual purchase value").children[1].textContent, "—");
	assert.match(card("Est. redistribution value").children[1].textContent, /31.00/);
	assert.ok(!ui.body.all("span").some(s => s.textContent?.includes(".12345")));
	assert.equal(charts[1].config.data.labels[0], "Unknown");
	assert.ok(ui.body.all("button").some(b => b["aria-label"] === "A? · 28"));
	card("Est. residual purchase value").click();
	assert.equal(ui.view, "consolidated");
	assert.ok(ui.details.all("span").some(s => s.textContent === "W (3)"));
});

test("stale export does not download and fractional gaps stay visible", async () => {
	const { ui, frappe, files } = desk();
	const message = sample();
	message.procurement = [{ item_code: "I", warehouse: "W", qty: 4, must_be_whole_number: true,
		residual_qty: 3.125, stock_uom: "pcs" }];
	frappe.call = async () => ({ message });
	await ui.refresh();
	ui.open("procurement");
	const values = ui.results.all("span").map(s => s.textContent);
	assert.ok(values.includes("3.125") && values.includes("4"));
	let reply;
	frappe.call = () => new Promise(resolve => { reply = resolve; });
	const exportRequest = ui.details.all("button").find(b => b.textContent === "Export CSV").click();
	ui.controls.period.df.change();
	reply({ message });
	await exportRequest;
	assert.equal(files.length, 0);
});

test("site precision respects currency and whole stock quantities", async () => {
	const { ui, frappe } = desk();
	frappe.boot = { sysdefaults: { currency_precision: "3", float_precision: "4" } };
	const message = sample();
	message.transfers = [{ item_code: "A", qty: 12, sequence: 1, must_be_whole_number: true, stock_uom: "pcs",
		inventory_value: 35.4321, shortage_qty: 11.51234 }];
	frappe.call = async () => ({ message });
	await ui.refresh();
	ui.open("transfers");
	assert.equal(ui.sort, "sequence");
	const values = ui.results.all("span").map(s => s.textContent);
	assert.ok(values.some(s => s.includes("35.432")));
	assert.ok(values.includes("12") && values.includes("11.5123"));
});

test("every table supports names, document links, search and an export across pages", async () => {
	const { ui, frappe, files } = desk();
	const message = sample();
	for (const p of message.positions) p.item_name = "Precision bolt";
	const row = { ...message.positions[0], qty: 1, source: "W", target: "West" };
	for (const name of ["transfers", "procurement", "consolidated"]) message[name] = [row];
	frappe.call = async () => ({ message });
	let route;
	frappe.set_route = (...args) => { route = args; };
	await ui.refresh();
	assert.equal(Object.keys(ui.rows).length, 7);
	for (const tab of Object.keys(ui.rows)) {
		ui.open(tab);
		assert.ok(ui.fields().includes("item_name"));
		const input = ui.details.all("input")[0];
		input.value = "precision";
		input.events.input();
		assert.ok(ui.selected(ui.rows).length > 0);
		ui.results.all("button").find(b => b.className === "asy-link").click();
		assert.equal(route[1], "Item");
		await ui.details.all("button").find(b => b.textContent === "Export CSV").click();
		const content = await files.at(-1).text();
		assert.match(content, /Precision bolt/);
		assert.equal(content.split("\r\n").length, ui.rows[tab].length + 1);
	}
});

test("overdue purchase and price evidence survive authorized export", async () => {
	const { ui, frappe, files } = desk();
	const message = sample();
	message.procurement = [{ item_code: "I", warehouse: "W", qty: 4, stock_uom: "pcs",
		order_status: "Overdue", calculated_on: "2026-03-10", order_by: "2026-03-08",
		required_by: "2026-03-11", stockout_date: "2026-03-12", price_source: "No verified positive net rate" }];
	frappe.call = async () => ({ message });
	await ui.refresh();
	ui.open("procurement");
	assert.ok(ui.results.all("span").some(s => s.textContent === "Overdue"));
	await ui.details.all("button").find(b => b.textContent === "Export CSV").click();
	const csv = await files[0].text();
	for (const value of ["Overdue", "2026-03-10", "2026-03-08", "2026-03-11", "2026-03-12", "No verified positive net rate"])
		assert.ok(csv.includes(value));
});

test("classic Desk Chart constructor supports selection and refresh", async () => {
	const { ui, frappe, charts } = desk();
	const create = frappe.ui.chart;
	delete frappe.ui.chart;
	frappe.Chart = class { constructor(el, config) { return create(el, config); } };
	await ui.refresh();
	assert.equal(charts.length, 7);
	const xyz = charts[1];
	xyz.el.events["data-select"]({ index: xyz.config.data.labels.indexOf("Z") });
	assert.equal(ui.selected(ui.rows).length, 27);
	await ui.refresh();
	assert.ok(xyz.destroyed);
});

test("hostile display strings remain text and CSV guards unicode formula prefixes", async () => {
	const { ui, files, frappe } = desk();
	const message = sample();
	const hostile = "<b>untrusted</b>";
	const names = ["＝2", "＋3", "－4", "＠name", "\u200b=5", "\t6", " =7", hostile];
	names.forEach((value, i) => { message.positions[i].item_name = value; });
	frappe.call = async () => ({ message });
	await ui.refresh();
	assert.ok(ui.results.all("span").some(s => s.textContent === hostile));
	await ui.details.all("button").find(b => b.textContent === "Export CSV").click();
	const csv = await files[0].text();
	for (const value of names.slice(0, -1)) assert.ok(csv.includes("'" + value));
});

test("export permission revoked during drilldown clears stale data", async () => {
	const { ui, files, frappe } = desk();
	await ui.refresh();
	ui.open("positions", { xyz: "Z" });
	frappe.call = async () => ({ message: { ...sample(), can_export: false } });
	await ui.details.all("button").find(b => b.textContent === "Export CSV").click();
	assert.equal(files.length, 0);
	assert.equal(ui.data, null);
});
