// Copyright (c) 2026, Cuatrocubos Soluciones and contributors
// For license information, please see license.txt

const COBRANZA = "colprocah_colegio.cobranza";

frappe.ui.form.on("Cuenta del Colegiado", {
	setup(frm) {
		frm.set_query("item", "cargos_programados", () => ({
			filters: { disabled: 0, is_sales_item: 1, item_group: ["not in", ["Seguros"]] },
		}));
	},

	refresh(frm) {
		frm.get_field("html_seguros_prestamos").$wrapper.empty();
		frm.get_field("html_pendientes").$wrapper.empty();
		if (frm.is_new()) return;

		cargar_resumen(frm);

		frm.add_custom_button(__("Ver Cargos"), () =>
			frappe.set_route("List", "Cargo", { colegiado: frm.doc.colegiado }),
		);
		frm.add_custom_button(__("Cargos por Período"), () =>
			frappe.set_route("query-report", "Cargos por Periodo", { colegiado: frm.doc.colegiado }),
		);
		frm.add_custom_button(
			__("Generar Cargos del Período"),
			() =>
				frappe
					.call({
						method: `${COBRANZA}.generador.generar_cargos`,
						args: { colegiado: frm.doc.colegiado },
						freeze: true,
					})
					.then(({ message: r }) => {
						frappe.show_alert({
							message: __("{0}: {1} cargos creados", [r.periodo, r.creados]),
							indicator: "green",
						});
						frm.reload_doc();
					}),
			__("Acciones"),
		);
		frm.add_custom_button(__("Anular Cargos Pendientes"), () => anular_pendientes(frm), __("Acciones"));
	},
});

function cargar_resumen(frm) {
	frappe
		.call(`${COBRANZA}.doctype.cuenta_del_colegiado.cuenta_del_colegiado.get_resumen`, {
			colegiado: frm.doc.colegiado,
		})
		.then(({ message: r }) => {
			frm.get_field("html_seguros_prestamos").$wrapper.html(html_seguros_prestamos(r));
			frm.get_field("html_pendientes").$wrapper.html(html_pendientes(r.periodos));
		});
}

const money = (v) => format_currency(v || 0);
const link = (dt, name, label) => frappe.utils.get_form_link(dt, name, true, frappe.utils.escape_html(label || name));

function tabla(columnas, filas, vacio) {
	if (!filas.length) return `<p class="text-muted small">${vacio}</p>`;
	const head = columnas.map((c) => `<th class="${c.num ? "text-right" : ""}">${c.label}</th>`).join("");
	const body = filas
		.map((f) => `<tr>${columnas.map((c) => `<td class="${c.num ? "text-right" : ""}">${c.value(f)}</td>`).join("")}</tr>`)
		.join("");
	return `<table class="table table-sm table-bordered small"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>`;
}

function html_seguros_prestamos(r) {
	const seguros = tabla(
		[
			{ label: __("Afiliación"), value: (s) => link("Afiliacion de Seguro", s.name) },
			{ label: __("Plan"), value: (s) => frappe.utils.escape_html(s.plan) },
			{ label: __("Unidades"), value: (s) => s.unidades, num: 1 },
			{ label: __("Suma Asegurada"), value: (s) => money(s.suma_asegurada), num: 1 },
			{ label: __("Cuota Mensual"), value: (s) => money(s.cuota_mensual), num: 1 },
			{ label: __("Desde"), value: (s) => frappe.datetime.str_to_user(s.fecha_afiliacion) },
		],
		r.seguros,
		__("Sin seguros activos."),
	);
	const prestamos = tabla(
		[
			{ label: __("Préstamo FAM"), value: (p) => link("Loan", p.name, p.numero || p.name) },
			{ label: __("Estado"), value: (p) => __(p.status) },
			{ label: __("Monto"), value: (p) => money(p.loan_amount), num: 1 },
			{ label: __("Cuota"), value: (p) => money(p.monthly_repayment_amount), num: 1 },
			{
				label: __("Próxima Cuota"),
				value: (p) => (p.proxima ? `${frappe.datetime.str_to_user(p.proxima.payment_date)} · ${money(p.proxima.total_payment)}` : "—"),
			},
			{ label: __("Saldo de Capital"), value: (p) => (p.proxima ? money(p.proxima.balance_loan_amount) : "—"), num: 1 },
		],
		r.prestamos,
		__("Sin préstamos FAM activos."),
	);
	return `<h6>${__("Seguros")}</h6>${seguros}<h6>${__("Préstamos FAM")}</h6>${prestamos}`;
}

function html_pendientes(periodos) {
	return tabla(
		[
			{ label: __("Período"), value: (p) => p.nombre },
			{ label: __("Cuotas"), value: (p) => money(p["Cuota"]), num: 1 },
			{ label: __("Seguros"), value: (p) => money(p["Seguro"]), num: 1 },
			{ label: __("Préstamos"), value: (p) => money(p["Préstamo"]), num: 1 },
			{ label: __("Mora"), value: (p) => money(p["Mora"]), num: 1 },
			{ label: __("Total"), value: (p) => `<b>${money(p.total)}</b>`, num: 1 },
		],
		periodos,
		__("Sin cargos pendientes."),
	);
}

function anular_pendientes(frm) {
	frappe
		.call(`${COBRANZA}.generador.estado_de_cargos`, { colegiado: frm.doc.colegiado })
		.then(({ message: e }) => {
			if (!e.pendientes.length) {
				frappe.msgprint(__("No hay cargos pendientes."));
				return;
			}
			confirmar_anulacion(frm.doc.colegiado, e, () => frm.reload_doc());
		});
}

function confirmar_anulacion(colegiado, e, after) {
	const d = new frappe.ui.Dialog({
		title: __("Anular Cargos Pendientes"),
		fields: [
			{
				fieldtype: "HTML",
				options: `<p>${__("Hay {0} cargos pendientes por {1}.", [e.pendientes.length, money(e.monto)])}</p>
					${e.parciales ? `<p class="text-muted">${__("{0} cargos parcialmente facturados no se anulan.", [e.parciales])}</p>` : ""}`,
			},
			{ fieldname: "motivo", fieldtype: "Small Text", label: __("Motivo"), reqd: 1 },
		],
		primary_action_label: __("Anular"),
		primary_action({ motivo }) {
			d.hide();
			frappe
				.call(`${COBRANZA}.generador.anular_pendientes_del_colegiado`, { colegiado, motivo })
				.then(({ message }) => {
					frappe.show_alert({ message: __("{0} cargos anulados", [message]), indicator: "green" });
					after && after();
				});
		},
		secondary_action_label: __("Conservar"),
	});
	d.show();
}
