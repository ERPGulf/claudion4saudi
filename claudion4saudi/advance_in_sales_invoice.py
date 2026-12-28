"""Advance Sales Invoices as advances on the final Sales Invoice.

An Advance Sales Invoice that posted to the ledger is offered under "Get Advances Received"
on the Sales Invoice made from the same Sales Order. When that Sales Invoice is submitted,
the advance and its tax are taken out of the advance and tax accounts and set against what
the customer owes.

Adapted from a contribution by Usman (pull request #1 on ERPGulf/claudion4saudi). Two parts
of that contribution were left out on purpose: the filter that hid Payment Entries whose
remarks did not name the Sales Order, and the replacement of an ERPNext function for the
whole bench. Everything ERPNext does for Payment Entries and Journal Entries is unchanged.
"""

import frappe
from frappe import _
from frappe.query_builder.functions import Sum
from frappe.utils import flt

from erpnext.accounts.doctype.sales_invoice.sales_invoice import SalesInvoice
from erpnext.accounts.general_ledger import make_gl_entries

ADVANCE_DOCTYPE = "Advance Sales Invoice"


def get_allocated_amount(advance_name, exclude_invoice=None):
	"""How much of an Advance Sales Invoice submitted Sales Invoices have already used."""
	adv = frappe.qb.DocType("Sales Invoice Advance")
	query = (
		frappe.qb.from_(adv)
		.select(Sum(adv.allocated_amount))
		.where(adv.reference_type == ADVANCE_DOCTYPE)
		.where(adv.reference_name == advance_name)
		.where(adv.parenttype == "Sales Invoice")
		.where(adv.docstatus == 1)
	)
	if exclude_invoice:
		query = query.where(adv.parent != exclude_invoice)

	result = query.run()
	return flt(result[0][0]) if result else 0.0


def get_advance_ledger_rows(advance_name):
	"""The credit entries an Advance Sales Invoice posted: the advance itself and its tax."""
	return frappe.get_all(
		"GL Entry",
		filters={
			"voucher_type": ADVANCE_DOCTYPE,
			"voucher_no": advance_name,
			"is_cancelled": 0,
			"credit": (">", 0),
		},
		fields=[
			"account",
			"credit",
			"party_type",
			"party",
			"against_voucher_type",
			"against_voucher",
			"cost_center",
		],
		order_by="creation asc, name asc",
	)


def get_advance_sales_invoice_entries(company, customer, order_list, exclude_invoice=None):
	"""Advance Sales Invoices that can be set against a Sales Invoice for these orders.

	Only those that posted to the ledger, and only what is left of them.
	"""
	if not (company and customer and order_list):
		return []

	asi = frappe.qb.DocType(ADVANCE_DOCTYPE)
	ref = frappe.qb.DocType("Payment Entry Reference")
	rows = (
		frappe.qb.from_(asi)
		.inner_join(ref)
		.on((ref.parent == asi.name) & (ref.parenttype == ADVANCE_DOCTYPE))
		.select(
			asi.name,
			asi.posting_date,
			asi.grand_total,
			asi.remarks,
			ref.reference_name.as_("against_order"),
		)
		.where(asi.docstatus == 1)
		.where(asi.company == company)
		.where(asi.party_type == "Customer")
		.where(asi.party == customer)
		.where(ref.reference_doctype == "Sales Order")
		.where(ref.reference_name.isin(order_list))
		.orderby(asi.posting_date)
		.orderby(asi.name)
		.run(as_dict=True)
	)

	entries, seen = [], set()
	for row in rows:
		if row.name in seen:
			continue
		seen.add(row.name)

		if not get_advance_ledger_rows(row.name):
			continue  # nothing was posted for it, so there is nothing to set off

		remaining = flt(row.grand_total) - get_allocated_amount(row.name, exclude_invoice)
		if remaining <= 0.005:
			continue

		entries.append(
			frappe._dict(
				{
					"reference_type": ADVANCE_DOCTYPE,
					"reference_name": row.name,
					"reference_row": None,
					"remarks": row.remarks or _("Advance against {0}").format(row.against_order),
					"amount": remaining,
					"exchange_rate": 1,
					"against_order": row.against_order,
					"posting_date": row.posting_date,
				}
			)
		)

	return entries


class CustomSalesInvoice(SalesInvoice):
	def get_advance_entries(self, include_unallocated=True):
		entries = super().get_advance_entries(include_unallocated=include_unallocated)
		if self.doctype != "Sales Invoice":
			return entries

		order_list = list({d.get("sales_order") for d in self.get("items") if d.get("sales_order")})
		return entries + get_advance_sales_invoice_entries(
			self.company, self.customer, order_list, exclude_invoice=self.name
		)

	def update_against_document_in_jv(self):
		"""Payment Entries and Journal Entries go through ERPNext as usual.

		Advance Sales Invoice rows are kept out of that and set off here instead.
		"""
		all_rows = self.get("advances") or []
		advance_rows = [
			d for d in all_rows if d.reference_type == ADVANCE_DOCTYPE and flt(d.allocated_amount) > 0
		]
		if not advance_rows:
			return super().update_against_document_in_jv()

		self.advances = [d for d in all_rows if d.reference_type != ADVANCE_DOCTYPE]
		try:
			super().update_against_document_in_jv()
		finally:
			self.advances = all_rows

		self.reconcile_advance_sales_invoices(advance_rows)

	def reconcile_advance_sales_invoices(self, advance_rows):
		"""Set the advance against the invoice.

		The Advance Sales Invoice posted, for 200 + 30 VAT:
		    Bank debit 230, Advance received credit 200, VAT credit 30.
		This posts the opposite of the two credits and reduces what the customer owes:
		    Advance received debit 200, VAT debit 30, Debtors credit 230.
		For a part allocation, each amount is reduced in the same proportion.
		"""
		if self.get("party_account_currency") and self.party_account_currency != self.company_currency:
			frappe.throw(
				_("Advance Sales Invoices can be set against invoices in the company currency ({0}) only.").format(
					self.company_currency
				)
			)

		precision = self.precision("grand_total") or 2
		gl_entries = []

		for row in advance_rows:
			allocated = flt(row.allocated_amount, precision)
			advance = frappe.db.get_value(
				ADVANCE_DOCTYPE,
				row.reference_name,
				["docstatus", "grand_total", "party", "company"],
				as_dict=True,
			)
			if not advance or advance.docstatus != 1:
				frappe.throw(
					_("Row {0}: Advance Sales Invoice {1} is not submitted.").format(row.idx, row.reference_name)
				)
			if advance.party != self.customer or advance.company != self.company:
				frappe.throw(
					_("Row {0}: Advance Sales Invoice {1} belongs to another customer or company.").format(
						row.idx, row.reference_name
					)
				)

			ledger_rows = get_advance_ledger_rows(row.reference_name)
			if not ledger_rows:
				frappe.throw(
					_(
						"Row {0}: Advance Sales Invoice {1} has no ledger entries, so it cannot be set against this invoice."
					).format(row.idx, row.reference_name)
				)

			remaining = flt(advance.grand_total) - get_allocated_amount(row.reference_name, self.name)
			if allocated - remaining > 0.005:
				frappe.throw(
					_("Row {0}: only {1} is left of Advance Sales Invoice {2}.").format(
						row.idx, frappe.format_value(remaining, {"fieldtype": "Currency"}), row.reference_name
					)
				)

			posted_total = sum(flt(r.credit) for r in ledger_rows)
			if posted_total <= 0:
				continue
			ratio = allocated / posted_total

			debits = [flt(flt(r.credit) * ratio, precision) for r in ledger_rows]
			# Rounding goes on the largest entry so the debits equal the allocated amount.
			rounding = flt(allocated - sum(debits), precision)
			if rounding:
				largest = max(range(len(debits)), key=lambda i: debits[i])
				debits[largest] = flt(debits[largest] + rounding, precision)

			for ledger_row, amount in zip(ledger_rows, debits):
				if amount <= 0:
					continue
				entry = {
					"account": ledger_row.account,
					"against": self.debit_to,
					"debit": amount,
					"debit_in_account_currency": amount,
					"cost_center": ledger_row.cost_center or self.get("cost_center"),
				}
				if ledger_row.party_type and ledger_row.party:
					entry.update({"party_type": ledger_row.party_type, "party": ledger_row.party})
				if ledger_row.against_voucher_type and ledger_row.against_voucher:
					entry.update(
						{
							"against_voucher_type": ledger_row.against_voucher_type,
							"against_voucher": ledger_row.against_voucher,
						}
					)
				gl_entries.append(self.get_gl_dict(entry, item=self))

			gl_entries.append(
				self.get_gl_dict(
					{
						"account": self.debit_to,
						"party_type": "Customer",
						"party": self.customer,
						"against": row.reference_name,
						"credit": allocated,
						"credit_in_account_currency": allocated,
						"cost_center": self.get("cost_center"),
						"against_voucher_type": self.doctype,
						"against_voucher": self.name,
					},
					item=self,
				)
			)

		if gl_entries:
			make_gl_entries(gl_entries, merge_entries=False)
