"""COLPROCAH collects the installments of FAM's Lending loans.

The collection itself (Cobro → Sales Invoice line PREST-FAM → Payment Entry → FAM Loan Repayment)
lives in cuatrocubos_colegio (cobranza/prestamos.py). Here: the COLPROCAH/FAM specifics it is
configured with. COLPROCAH bills the installment with PREST-FAM against its usual payable to FAM
(the same one as PREST-PER); FAM records the repayment against its receivable from COLPROCAH,
settled with the transfers. Loans from before 2026 keep PREST-PER and the usual flow.
"""

import frappe
from frappe import _

COLPROCAH = "Colegio de Profesionales en Ciencias Agrícolas de Honduras"
FAM = "Fondo de Ayuda Mutua"
ITEM = "PREST-FAM"
TEMPLATE_ITEM = "PREST-PER"

# company: (account_number, account_name) of the existing payable / receivable between both companies
ACCOUNTS = {
	COLPROCAH: ("20001004", "CXPAGAR FAM PRESTAMOS"),
	FAM: ("11301009", "CXC PRESTAMOS FAM"),
}


def lending_installed():
	return bool(frappe.db.exists("DocType", "Loan"))


def is_active():
	return lending_installed() and frappe.db.exists("Company", COLPROCAH) and frappe.db.exists("Company", FAM)


def get_account(company):
	"""The account with that number, provided it is the one we mean: numbers are reused across sites."""
	number, name = ACCOUNTS[company]
	account = frappe.db.get_value(
		"Account", {"company": company, "account_number": number}, ["name", "account_name"], as_dict=True
	)
	if not account:
		return None
	if " ".join(account.account_name.split()).upper() != name:
		frappe.throw(_("La cuenta {0} de {1} es {2}, se esperaba {3}.").format(number, company, account.name, name))
	return account.name


def configurar():
	"""after_migrate: the PREST-FAM item and the loan section of Configuración de Cobranza, when empty."""
	if not is_active() or not frappe.db.exists("DocType", "Configuracion de Cobranza"):
		return

	for company in ACCOUNTS:
		if not get_account(company):
			frappe.throw(_("Falta la cuenta {0} {1} de {2}.").format(*ACCOUNTS[company], company))
	payable = get_account(COLPROCAH)

	if not frappe.db.exists("Item", ITEM):
		template = frappe.get_doc("Item", TEMPLATE_ITEM)
		frappe.get_doc(
			doctype="Item",
			item_code=ITEM,
			item_name="PRESTAMO PERSONAL FAM",
			description="Cuota de préstamo personal FAM (Lending)",
			item_group=template.item_group,
			stock_uom=template.stock_uom,
			is_stock_item=0,
			item_defaults=[{"company": COLPROCAH, "income_account": payable}],
		).insert(ignore_permissions=True)

	cfg = frappe.get_single("Configuracion de Cobranza")
	if cfg.item_prestamo and cfg.cuenta_cobro_prestamos:
		return
	cfg.update(
		{
			"company": cfg.company or COLPROCAH,
			"item_prestamo": cfg.item_prestamo or ITEM,
			"empresa_prestamos": FAM,
			"cuenta_puente_prestamos": payable,
			"cuenta_cobro_prestamos": get_account(FAM),
		}
	)
	cfg.flags.ignore_permissions = True
	cfg.save()
