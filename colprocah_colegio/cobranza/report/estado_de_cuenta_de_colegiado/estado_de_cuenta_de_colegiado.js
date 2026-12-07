// Copyright (c) 2026, Cuatrocubos Soluciones and contributors
// For license information, please see license.txt

frappe.query_reports["Estado de Cuenta de Colegiado"] = {
	filters: [
		{
			fieldname: "customer",
			label: __("Colegiado"),
			fieldtype: "Link",
			options: "Customer",
			reqd: 1,
			get_query: () => ({ filters: { numero_colegiacion: ["is", "set"] } }),
		},
		{ fieldname: "from_date", label: __("Desde"), fieldtype: "Date" },
		{
			fieldname: "to_date",
			label: __("Hasta"),
			fieldtype: "Date",
			default: frappe.datetime.get_today(),
			reqd: 1,
		},
		{
			fieldname: "conceptos",
			label: __("Conceptos"),
			fieldtype: "Select",
			options: ["Cuota Ordinaria", "Todos", "Un Concepto"],
			default: "Cuota Ordinaria",
		},
		{
			fieldname: "item",
			label: __("Concepto"),
			fieldtype: "Link",
			options: "Item",
			depends_on: "eval:doc.conceptos == 'Un Concepto'",
		},
		{
			fieldname: "vista",
			label: __("Vista"),
			fieldtype: "Select",
			options: ["Resumen Anual", "Cargos Pendientes", "Pagos"],
			default: "Resumen Anual",
		},
	],

	formatter(value, row, column, data, default_formatter) {
		if (data && data.anio && column.fieldname.startsWith("month_") && !value) {
			return ""; // empty months stay blank so paid / owed months stand out
		}
		value = default_formatter(value, row, column, data);
		if (!data) return value;
		if (data.es_pendiente && column.fieldtype === "Currency" && data[column.fieldname]) {
			return `<span style="color: var(--red-600); font-weight: 600;">${value}</span>`;
		}
		if (data.es_pendiente && column.fieldname === "tipo") {
			return `<span style="color: var(--red-600);">${value}</span>`;
		}
		if (column.fieldname === "total" || (column.fieldname === "saldo" && data.dias_vencido)) {
			return `<span style="font-weight: 600;">${value}</span>`;
		}
		if (column.fieldname === "dias_vencido" && data.dias_vencido) {
			return `<span style="color: var(--red-600);">${value}</span>`;
		}
		return value;
	},
};
