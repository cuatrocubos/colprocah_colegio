// Copyright (c) 2026, Cuatrocubos Soluciones and contributors
// For license information, please see license.txt

frappe.query_reports["Cobros por Empresa"] = {
	filters: [
		{
			fieldname: "desde",
			label: __("Desde"),
			fieldtype: "Date",
			default: frappe.datetime.add_months(frappe.datetime.get_today(), -1),
			reqd: 1,
		},
		{ fieldname: "hasta", label: __("Hasta"), fieldtype: "Date", default: frappe.datetime.get_today(), reqd: 1 },
		{
			fieldname: "tipo_pagador",
			label: __("Pagado por"),
			fieldtype: "Select",
			options: ["", "Empresa", "Colegiado"],
			default: "Empresa",
		},
		{ fieldname: "pagador", label: __("Pagador"), fieldtype: "Link", options: "Customer" },
		{ fieldname: "mode_of_payment", label: __("Modo de Pago"), fieldtype: "Link", options: "Mode of Payment" },
		{ fieldname: "detalle", label: __("Un renglón por cobro"), fieldtype: "Check" },
	],
};
