// Copyright (c) 2026, Cuatrocubos Soluciones and contributors
// For license information, please see license.txt

const COBROS = "colprocah_colegio.cobranza.cobros";

frappe.ui.form.on("Cobro", {
	setup(frm) {
		frm.set_query("colegiado", "colegiados", () => ({ filters: { disabled: 0 } }));
	},

	onload(frm) {
		if (frm.is_new() && !frm.doc.mode_of_payment) {
			frappe.db
				.get_single_value("Configuracion de Cobranza", "mode_of_payment")
				.then((mop) => mop && frm.set_value("mode_of_payment", mop));
		}
	},

	refresh(frm) {
		if (frm.doc.docstatus !== 0) return;
		if (frm.doc.tipo_pagador === "Empresa" && frm.doc.pagador) {
			frm.add_custom_button(__("Obtener Colegiados de la Empresa"), () => obtener_colegiados(frm), __("Colegiados"));
		}
		frm.add_custom_button(__("Importar Planilla (Excel/CSV)"), () => importar_planilla(frm), __("Colegiados"));
	},

	tipo_pagador(frm) {
		frm.clear_table("colegiados");
		frm.refresh_field("colegiados");
		frm.refresh();
	},

	pagador(frm) {
		frm.refresh();
	},
});

frappe.ui.form.on("Cobro Colegiado", {
	monto: total_aplicado,
	colegiados_remove: total_aplicado,

	ajustar(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.colegiado) return;
		ajustar_aplicacion(frm, row);
	},
});

function total_aplicado(frm) {
	const total = (frm.doc.colegiados || []).reduce((s, c) => s + flt(c.monto), 0);
	frm.set_value("total_aplicado", total);
	frm.set_value("diferencia", flt(frm.doc.monto_recibido) - total);
}

function obtener_colegiados(frm) {
	frappe.prompt(
		{
			fieldname: "sugerencia",
			fieldtype: "Select",
			label: __("Monto sugerido por colegiado"),
			options: ["Período actual", "Todo lo pendiente", "Cero"],
			default: "Período actual",
		},
		({ sugerencia }) =>
			frappe
				.call(`${COBROS}.colegiados_de_empresa`, { empresa: frm.doc.pagador, sugerencia })
				.then(({ message: filas }) => {
					if (!filas.length) {
						frappe.msgprint(__("Ningún colegiado de esta empresa tiene cargos pendientes."));
						return;
					}
					cargar_colegiados(frm, filas);
				}),
		__("Obtener Colegiados"),
		__("Obtener"),
	);
}

function cargar_colegiados(frm, filas) {
	frm.clear_table("colegiados");
	filas.forEach((f) => frm.add_child("colegiados", { colegiado: f.colegiado, monto: f.monto, pendiente: f.pendiente }));
	frm.refresh_field("colegiados");
	total_aplicado(frm);
	frappe.show_alert({ message: __("{0} colegiados cargados; guarde para aplicar.", [filas.length]), indicator: "blue" });
}

function importar_planilla(frm) {
	new frappe.ui.FileUploader({
		allow_multiple: false,
		restrictions: { allowed_file_types: [".xlsx", ".xls", ".csv"] },
		on_success(file) {
			frappe
				.call({ method: `${COBROS}.leer_planilla`, args: { file_url: file.file_url }, freeze: true })
				.then(({ message: r }) => {
					cargar_colegiados(frm, r.filas);
					if (r.no_encontrados.length) {
						frappe.msgprint({
							title: __("Colegiados no encontrados"),
							indicator: "orange",
							message: `<p>${__("Estas filas no se cargaron:")}</p><ul>${r.no_encontrados
								.map((x) => `<li>${frappe.utils.escape_html(x)}</li>`)
								.join("")}</ul>`,
						});
					}
				});
		},
	});
}

function ajustar_aplicacion(frm, row) {
	frappe.call(`${COBROS}.get_cargos_abiertos`, { colegiado: row.colegiado }).then(({ message: cargos }) => {
		const actual = {};
		(frm.doc.aplicaciones || [])
			.filter((a) => a.colegiado === row.colegiado)
			.forEach((a) => (actual[a.cargo] = a.monto));

		const d = new frappe.ui.Dialog({
			title: __("Aplicación de {0}", [row.nombre_colegiado || row.colegiado]),
			size: "extra-large",
			fields: [
				{
					fieldtype: "HTML",
					options: `<p class="text-muted">${__(
						"Indique cuánto se aplica a cada cargo. El total pasa a ser el monto pagado por el colegiado.",
					)}</p>`,
				},
				{
					fieldname: "cargos",
					fieldtype: "Table",
					cannot_add_rows: true,
					cannot_delete_rows: true,
					in_place_edit: true,
					data: cargos.map((c) => ({ ...c, cargo: c.name, monto: actual[c.name] || 0 })),
					fields: [
						{ fieldname: "cargo", fieldtype: "Link", options: "Cargo", label: __("Cargo"), read_only: 1, in_list_view: 1, columns: 2 },
						{ fieldname: "periodo", fieldtype: "Data", label: __("Período"), read_only: 1, in_list_view: 1, columns: 1 },
						{ fieldname: "descripcion", fieldtype: "Data", label: __("Descripción"), read_only: 1, in_list_view: 1, columns: 4 },
						{ fieldname: "prioridad", fieldtype: "Int", label: __("Prioridad"), read_only: 1, in_list_view: 1, columns: 1 },
						{ fieldname: "saldo", fieldtype: "Currency", label: __("Saldo"), read_only: 1, in_list_view: 1, columns: 1 },
						{ fieldname: "monto", fieldtype: "Currency", label: __("Aplicar"), in_list_view: 1, columns: 1 },
					],
				},
			],
			primary_action_label: __("Aplicar"),
			primary_action({ cargos: filas }) {
				filas = (filas || []).filter((f) => flt(f.monto) > 0);
				const excedido = filas.find((f) => flt(f.monto) > flt(f.saldo));
				if (excedido) {
					frappe.msgprint(__("El monto aplicado a {0} excede su saldo.", [excedido.descripcion]));
					return;
				}
				frm.doc.aplicaciones = (frm.doc.aplicaciones || []).filter((a) => a.colegiado !== row.colegiado);
				filas.forEach((f) =>
					frm.add_child("aplicaciones", {
						colegiado: row.colegiado,
						cargo: f.cargo,
						periodo: f.periodo,
						descripcion: f.descripcion,
						prioridad: f.prioridad,
						saldo: f.saldo,
						monto: f.monto,
					}),
				);
				frappe.model.set_value(row.doctype, row.name, {
					manual: 1,
					monto: filas.reduce((s, f) => s + flt(f.monto), 0),
				});
				frm.refresh_field("aplicaciones");
				total_aplicado(frm);
				d.hide();
			},
			secondary_action_label: __("Volver a Automático"),
			secondary_action() {
				frappe.model.set_value(row.doctype, row.name, "manual", 0);
				d.hide();
			},
		});
		d.show();
	});
}
