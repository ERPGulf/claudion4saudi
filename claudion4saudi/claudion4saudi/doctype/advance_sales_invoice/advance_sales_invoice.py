# Copyright (c) 2025, Claudion and contributors
# For license information, please see license.txt

from decimal import Decimal, ROUND_HALF_UP

import erpnext
import frappe
from erpnext.accounts.doctype.bank_account.bank_account import get_bank_account_details
from erpnext.accounts.general_ledger import make_gl_entries, make_reverse_gl_entries
from erpnext.controllers.accounts_controller import AccountsController
from erpnext.setup.utils import get_exchange_rate
from frappe import _
from frappe.query_builder.functions import Sum
from frappe.utils import flt
from frappe.utils.data import get_link_to_form


# Ledger posting, proportional amounts and order advance tracking are adapted from a
# contribution by Usman (pull request #1 on ERPGulf/claudion4saudi).

ADVANCE_ORDER_DOCTYPES = ("Sales Order",)
def get_advanced_before_tax(sales_order, exclude=None):
	"""Total before tax of the submitted Advance Sales Invoices of a Sales Order."""
	advance = frappe.qb.DocType("Advance Sales Invoice")
	ref = frappe.qb.DocType("Payment Entry Reference")
	query = (
		frappe.qb.from_(advance)
		.inner_join(ref)
		.on(ref.parent == advance.name)
		.select(Sum(advance.paid_amount))
		.where(ref.parenttype == "Advance Sales Invoice")
		.where(ref.reference_doctype == "Sales Order")
		.where(ref.reference_name == sales_order)
		.where(advance.docstatus == 1)
	)
	if exclude:
		query = query.where(advance.name != exclude)

	result = query.run()
	return flt(result[0][0], 2) if result else 0.0

class AdvanceSalesInvoice(AccountsController):
	# ------------------------------------------------------------------ validate

	def validate(self):
		self.complete_tax_rows()
		if self.get("references") and self.get("custom_item") and flt(self.paid_amount):
			self.calculate_proportional_amounts()

		self.set_tax_exemption_reason()
		self.check_zatca_tax()
	def set_tax_exemption_reason(self):
		"""Keep the reason only for "Not subject to VAT" advances, so other prints do not show it."""
		if self.get("custom_exemption_reason_code") == "VATEX-SA-OOS":
			self.custom_tax_exemption_reason = self.get("custom_tax_exemption_reason") or "Not subject to VAT"
		else:
			self.custom_tax_exemption_reason = None
	def check_zatca_tax(self):
		"""The ZATCA XML holds one VAT row, so the form must have exactly one too."""
		if not frappe.db.get_value("Company", self.company, "custom_zatca_invoice_enabled"):
			return

		taxes = self.get("taxes") or []
		if len(taxes) != 1 or taxes[0].charge_type != "On Paid Amount":
			frappe.throw(
				"For ZATCA, the tax table must have exactly one VAT row. Add shipping or other "
				"charges as an item in the Sales Order. For no VAT, use a 0% VAT row."
			)

		category = self.get("custom_zatca_tax_category")
		if category and category != "Standard" and flt(taxes[0].rate) > 0:
			frappe.throw(
				f"Zatca Tax Category is {category}, so the tax rate must be 0, but it is "
				f"{taxes[0].rate}. Use a Sales Order with 0% VAT, or set the category to Standard."
			)
			
		if (not category or category == "Standard") and flt(taxes[0].rate) == 0:
			frappe.throw(
				"The VAT rate is 0%, so Zatca Tax Category cannot be Standard. Choose Zero Rated, "
				"Exempted or Not subject to VAT, and the Exemption Reason Code."
			)


	# AccountsController is the base class because it builds ledger entries. Its print and
	# save helpers are written for sales and purchase documents, so they are switched off.
	def before_print(self, settings=None):
		pass

	def on_change(self):
		pass

	def complete_tax_rows(self):
		"""Tax rows come from the Sales Order, where the type is usually "On Net Total".

		The tax table of an advance invoice does not accept that type, and its
		"Add or Deduct" column is mandatory.
		"""
		for tax in self.get("taxes") or []:
			if tax.charge_type == "On Net Total":
				tax.charge_type = "On Paid Amount"
			if not tax.get("add_deduct_tax"):
				tax.add_deduct_tax = "Add"

	def get_sales_order_reference(self):
		for ref in self.get("references") or []:
			if ref.reference_doctype == "Sales Order" and ref.reference_name:
				return ref
		return None

	def calculate_proportional_amounts(self):
		"""Scale the order's items and tax to the amount received.

		Paid Amount is the amount BEFORE tax. If the order is 1,000 + 150 VAT and the
		customer pays 200 before tax, the invoice shows items 200, VAT 30, total 230.
		"""
		sales_order_ref = self.get_sales_order_reference()
		if not sales_order_ref:
			return
		if not frappe.db.exists("Sales Order", sales_order_ref.reference_name):
			return

		sales_order = frappe.get_doc("Sales Order", sales_order_ref.reference_name)
		order_total = flt(sales_order.get("net_total") or sales_order.total)  # before tax, after discount
		if order_total <= 0:
			return

		precision = self.precision("paid_amount") or 2
		paid_amount = flt(self.paid_amount, precision)
		if paid_amount - order_total > 0.01:
			frappe.throw(
				_(
					"Paid Amount is the amount before tax. It cannot be more than the total before tax of {0}, which is {1}."
				).format(sales_order.name, frappe.format_value(order_total, {"fieldtype": "Currency"}))
			)
		already_advanced = get_advanced_before_tax(sales_order.name, self.name)
		if already_advanced and paid_amount + already_advanced - order_total > 0.01:
			frappe.throw(
				_("{0} already has advances of {1} before tax. Paid Amount cannot be more than {2}.").format(
					sales_order.name, already_advanced, max(flt(order_total - already_advanced, precision), 0)
				)
			)
		ratio = paid_amount / order_total

		# Items. Rows are matched to the order by item code, in order, so an item that
		# appears twice in the order is matched row by row.
		order_items = {}
		for so_item in sales_order.items:
			order_items.setdefault(so_item.item_code, []).append(so_item)

		matched = []
		for item in self.custom_item:
			rows = order_items.get(item.item_code)
			if not rows:
				continue
			so_item = rows.pop(0) if len(rows) > 1 else rows[0]
			item.amount = flt(flt(so_item.net_amount) * ratio, precision)
			item.net_amount = flt(flt(so_item.net_amount) * ratio, precision)
			item.base_amount = flt(flt(so_item.get("base_net_amount") or so_item.base_amount) * ratio, precision)
			matched.append(item)

		# Rounding: the item amounts must add up to exactly the amount received.
		if matched and len(matched) == len(self.custom_item):
			difference = flt(paid_amount - sum(flt(i.amount) for i in matched), precision)
			if difference and abs(difference) < 1:
				last = matched[-1]
				last.amount = flt(flt(last.amount) + difference, precision)
				last.net_amount = flt(flt(last.net_amount) + difference, precision)
				last.base_amount = flt(flt(last.base_amount) + difference, precision)

		# ZATCA checks that quantity x rate equals the line amount.
		for item in matched:
			if flt(item.qty):
				item.rate = flt(flt(item.amount) / flt(item.qty), 9)

		# Taxes, matched to the order's tax rows by account and position.
		source_rate = flt(self.source_exchange_rate) or 1
		running_total = paid_amount
		order_taxes = {f"{tax.account_head}_{idx}": tax for idx, tax in enumerate(sales_order.get("taxes") or [])}
		for idx, tax in enumerate(self.get("taxes") or []):
			so_tax = order_taxes.get(f"{tax.account_head}_{idx}")
			if not so_tax:
				continue
			if so_tax.charge_type == "On Net Total":
				tax_amount = paid_amount * flt(so_tax.rate) / 100
			else:
				# Fixed charges and "On Previous Row" taxes: take the same share of the order's amount.
				tax_amount = flt(so_tax.tax_amount_after_discount_amount or so_tax.tax_amount) * ratio
			tax.tax_amount = float(
				Decimal(str(flt(tax_amount, 9))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
			)
			tax.base_tax_amount = flt(tax.tax_amount * source_rate, precision)
			running_total = flt(running_total + tax.tax_amount, precision)
			tax.total = running_total
			tax.base_total = flt(running_total * source_rate, precision)

		total_tax = flt(sum(flt(tax.tax_amount) for tax in self.get("taxes") or []), precision)
		grand_total = flt(paid_amount + total_tax, precision)

		target_rate = flt(self.target_exchange_rate) or 1

		self.total = paid_amount
		self.base_total = flt(paid_amount * source_rate, precision)
		self.total_taxes_and_charges = total_tax
		self.base_total_taxes_and_charges = flt(total_tax * source_rate, precision)
		self.grand_total = grand_total

		# The customer pays the amount before tax plus the tax.
		self.base_paid_amount = flt(paid_amount * source_rate, precision)
		self.received_amount = grand_total
		self.base_received_amount = flt(grand_total * target_rate, precision)

		sales_order_ref.allocated_amount = grand_total
		self.total_allocated_amount = grand_total
		self.base_total_allocated_amount = flt(grand_total * source_rate, precision)
		self.unallocated_amount = 0
		self.difference_amount = 0

	# ------------------------------------------------------------ submit / cancel

	def on_submit(self):
		self.post_to_ledger()
		self.set_status()

	def on_cancel(self):
		self.ignore_linked_doctypes = (
			"GL Entry",
			"Payment Ledger Entry",
			"Advance Payment Ledger Entry",
		)
		self.reverse_ledger()
		self.set_status()

	def set_status(self, update=False, status=None, update_modified=True):
		if self.docstatus == 2:
			self.status = "Cancelled"
		elif self.docstatus == 1:
			self.status = "Submitted"
		else:
			self.status = "Draft"

		self.db_set("status", self.status, update_modified=update_modified)

	# --------------------------------------------------------------------- ledger

	def get_advance_received_account(self):
		"""The account advances are held in until the final invoice.

		It is the company's "Default Advance Received Account". While that is empty this
		document posts nothing to the ledger, which is how the app behaved before.
		"""
		return frappe.get_cached_value("Company", self.company, "default_advance_received_account")

	def has_ledger_entries(self):
		return bool(
			frappe.db.exists(
				"GL Entry", {"voucher_type": self.doctype, "voucher_no": self.name, "is_cancelled": 0}
			)
		)

	def post_to_ledger(self):
		advance_account = self.get_advance_received_account()
		if not advance_account:
			return

		company_currency = erpnext.get_company_currency(self.company)
		for currency in (self.paid_from_account_currency, self.paid_to_account_currency):
			if currency and currency != company_currency:
				frappe.throw(
					_(
						"Ledger entries for an Advance Sales Invoice are supported in the company currency ({0}) only."
					).format(company_currency)
				)

		if flt(self.difference_amount):
			frappe.throw(_("Difference Amount must be zero"))

		self.make_advance_si_gl_entries(advance_account)
		self.make_advance_payment_ledger_entries()
		self.update_advance_paid()

	def reverse_ledger(self):
		if self.has_ledger_entries():
			make_reverse_gl_entries(voucher_type=self.doctype, voucher_no=self.name)

		if frappe.db.exists(
			"Advance Payment Ledger Entry", {"voucher_type": self.doctype, "voucher_no": self.name}
		):
			self.make_advance_payment_ledger_entries(cancel=True)
			self.update_advance_paid()

	def make_advance_si_gl_entries(self, advance_account):
		"""Ledger entries on submit.

		    Bank or cash             debit    amount received (before tax + tax)
		    Advance received         credit   amount before tax, against the Sales Order
		    VAT                      credit   tax
		"""
		precision = self.precision("paid_amount") or 2
		received = flt(self.received_amount, precision)
		if received <= 0:
			frappe.throw(_("Received Amount must be greater than zero"))

		sales_order_ref = self.get_sales_order_reference()
		gl_entries = []
		total_tax = 0.0

		for tax in self.get("taxes") or []:
			tax_amount = flt(tax.tax_amount, precision)
			if tax_amount <= 0 or tax.get("add_deduct_tax") == "Deduct":
				continue
			total_tax += tax_amount
			gl_entries.append(
				self.get_gl_dict(
					{
						"account": tax.account_head,
						"against": self.paid_to,
						"credit": tax_amount,
						"credit_in_account_currency": tax_amount,
						"cost_center": tax.get("cost_center") or self.cost_center,
					},
					item=tax,
				)
			)

		# What is left after tax is the advance itself, so the entries always balance.
		advance_amount = flt(received - total_tax, precision)
		if advance_amount <= 0:
			frappe.throw(_("Tax cannot be more than the amount received"))

		advance_entry = self.get_gl_dict(
			{
				"account": advance_account,
				"party_type": self.party_type,
				"party": self.party,
				"against": self.paid_to,
				"credit": advance_amount,
				"credit_in_account_currency": advance_amount,
				"cost_center": self.cost_center,
			},
			item=self,
		)
		if sales_order_ref:
			advance_entry.update(
				{
					"against_voucher_type": "Sales Order",
					"against_voucher": sales_order_ref.reference_name,
				}
			)
		gl_entries.append(advance_entry)

		gl_entries.insert(
			0,
			self.get_gl_dict(
				{
					"account": self.paid_to,
					"against": self.party,
					"debit": received,
					"debit_in_account_currency": received,
					"cost_center": self.cost_center,
				},
				item=self,
			),
		)

		make_gl_entries(gl_entries)

	def make_advance_payment_ledger_entries(self, cancel=False):
		"""Lets the Sales Order show the advance in its Advance Paid."""
		if cancel:
			frappe.db.set_value(
				"Advance Payment Ledger Entry",
				{"voucher_type": self.doctype, "voucher_no": self.name},
				"delinked",
				1,
			)
			return

		company_currency = erpnext.get_company_currency(self.company)
		currency = self.paid_from_account_currency or company_currency
		meta = frappe.get_meta("Advance Payment Ledger Entry")

		for ref in self.get("references") or []:
			if ref.reference_doctype not in ADVANCE_ORDER_DOCTYPES or not flt(ref.allocated_amount):
				continue

			# ERPNext stores money received from a customer as a negative amount.
			amount = -flt(ref.allocated_amount)
			doc = frappe.new_doc("Advance Payment Ledger Entry")
			doc.company = self.company
			doc.voucher_type = self.doctype
			doc.voucher_no = self.name
			doc.against_voucher_type = ref.reference_doctype
			doc.against_voucher_no = ref.reference_name
			doc.amount = amount
			doc.currency = currency
			doc.event = "Submit"
			if meta.has_field("base_amount"):
				doc.base_amount = amount
			if meta.has_field("exchange_rate"):
				doc.exchange_rate = 1
			doc.flags.ignore_permissions = 1
			doc.save()

	def update_advance_paid(self):
		for ref in self.get("references") or []:
			if flt(ref.allocated_amount) and ref.reference_doctype in ADVANCE_ORDER_DOCTYPES:
				frappe.get_doc(ref.reference_doctype, ref.reference_name, for_update=True).set_total_advance_paid()

	def get_exchange_rate(self):
		return self.source_exchange_rate if self.payment_type == "Receive" else self.target_exchange_rate

	def get_value_in_transaction_currency(self, account_currency, gl_dict, field):
		# The base method divides by a conversion rate field this document does not have.
		company_currency = erpnext.get_company_currency(self.company)
		conversion_rate = self.target_exchange_rate
		if self.paid_from_account_currency != company_currency:
			conversion_rate = self.source_exchange_rate

		return flt(gl_dict.get(field, 0) / (flt(conversion_rate) or 1))

	def set_bank_account_data(self):
		if self.bank_account:
			bank_data = get_bank_account_details(self.bank_account)

			field = "paid_from" if self.payment_type == "Pay" else "paid_to"

			self.bank = bank_data.bank
			self.bank_account_no = bank_data.bank_account_no

			if not self.get(field):
				self.set(field, bank_data.account)

	def set_exchange_rate(self, ref_doc=None):
		self.set_source_exchange_rate(ref_doc)
		self.set_target_exchange_rate(ref_doc)

	def set_source_exchange_rate(self, ref_doc=None):
		if self.paid_from:

			if self.paid_from_account_currency == self.company_currency:
				self.source_exchange_rate = 1
			else:
				if ref_doc:
					if self.paid_from_account_currency == ref_doc.currency:
						self.source_exchange_rate = ref_doc.get("exchange_rate") or ref_doc.get(
							"conversion_rate"
						)

			if not self.source_exchange_rate:
				self.source_exchange_rate = get_exchange_rate(
					self.paid_from_account_currency, self.company_currency, self.posting_date
				)

	def set_target_exchange_rate(self, ref_doc=None):
		if self.paid_from_account_currency == self.paid_to_account_currency:
			self.target_exchange_rate = self.source_exchange_rate
		elif self.paid_to and not self.target_exchange_rate:
			if ref_doc:
				if self.paid_to_account_currency == ref_doc.currency:
					self.target_exchange_rate = ref_doc.get("exchange_rate") or ref_doc.get("conversion_rate")

			if not self.target_exchange_rate:
				self.target_exchange_rate = get_exchange_rate(
					self.paid_to_account_currency, self.company_currency, self.posting_date
				)

	def set_amounts(self):
		self.set_received_amount()
		self.set_amounts_in_company_currency()
		self.set_total_allocated_amount()
		self.set_unallocated_amount()
		self.set_exchange_gain_loss()
		self.set_difference_amount()

	def set_received_amount(self):
		self.base_received_amount = self.base_paid_amount
		if (
			self.paid_from_account_currency == self.paid_to_account_currency
			and not self.payment_type == "Internal Transfer"
		):
			self.received_amount = self.paid_amount

	def set_amounts_in_company_currency(self):
		self.base_paid_amount, self.base_received_amount, self.difference_amount = 0, 0, 0
		if self.paid_amount:
			self.base_paid_amount = flt(
				flt(self.paid_amount) * flt(self.source_exchange_rate), self.precision("base_paid_amount")
			)

		if self.received_amount:
			self.base_received_amount = flt(
				flt(self.received_amount) * flt(self.target_exchange_rate),
				self.precision("base_received_amount"),
			)

	def calculate_base_allocated_amount_for_reference(self, d) -> float:
		base_allocated_amount = 0
		if d.reference_doctype in frappe.get_hooks("advance_payment_doctypes"):

			exchange_rate = 1
			if self.payment_type == "Receive":
				exchange_rate = self.source_exchange_rate
			elif self.payment_type == "Pay":
				exchange_rate = self.target_exchange_rate

			base_allocated_amount += flt(
				flt(d.allocated_amount) * flt(exchange_rate), self.precision("base_paid_amount")
			)
		else:

			exchange_rate = 1
			if self.payment_type == "Receive":
				exchange_rate = self.source_exchange_rate
			elif self.payment_type == "Pay":
				exchange_rate = self.target_exchange_rate

			base_allocated_amount += flt(
				flt(d.allocated_amount) * flt(exchange_rate), self.precision("base_paid_amount")
			)

			if d.exchange_rate is None:
				d.exchange_rate = 1

			allocated_amount_in_ref_exchange_rate = flt(
				flt(d.allocated_amount) * flt(d.exchange_rate), self.precision("base_paid_amount")
			)
			d.exchange_gain_loss = base_allocated_amount - allocated_amount_in_ref_exchange_rate
		return base_allocated_amount

	def set_total_allocated_amount(self):
		if self.payment_type == "Internal Transfer":
			return

		total_allocated_amount, base_total_allocated_amount = 0, 0
		for d in self.get("references"):
			if d.allocated_amount:
				total_allocated_amount += flt(d.allocated_amount)
				base_total_allocated_amount += self.calculate_base_allocated_amount_for_reference(d)

		self.total_allocated_amount = abs(total_allocated_amount)
		self.base_total_allocated_amount = abs(base_total_allocated_amount)

	def set_unallocated_amount(self):
		self.unallocated_amount = 0
		if not self.party:
			return

		deductions_to_consider = sum(
			flt(d.amount) for d in self.get("deductions") if not d.is_exchange_gain_loss
		)
		included_taxes = self.get_included_taxes()

		if self.payment_type == "Receive" and self.base_total_allocated_amount < (
			self.base_paid_amount + deductions_to_consider
		):
			self.unallocated_amount = (
				self.base_paid_amount
				+ deductions_to_consider
				- self.base_total_allocated_amount
				- included_taxes
			) / self.source_exchange_rate
		elif self.payment_type == "Pay" and self.base_total_allocated_amount < (
			self.base_received_amount - deductions_to_consider
		):
			self.unallocated_amount = (
				self.base_received_amount
				- deductions_to_consider
				- self.base_total_allocated_amount
				- included_taxes
			) / self.target_exchange_rate

	def set_exchange_gain_loss(self):
		exchange_gain_loss = flt(
			self.base_paid_amount - self.base_received_amount,
			self.precision("amount", "deductions"),
		)

		exchange_gain_loss_rows = [row for row in self.get("deductions") if row.is_exchange_gain_loss]
		exchange_gain_loss_row = exchange_gain_loss_rows.pop(0) if exchange_gain_loss_rows else None

		for row in exchange_gain_loss_rows:
			self.remove(row)

		if not exchange_gain_loss:
			if exchange_gain_loss_row:
				self.remove(exchange_gain_loss_row)

			return

		if not exchange_gain_loss_row:
			values = frappe.get_cached_value(
				"Company", self.company, ("exchange_gain_loss_account", "cost_center"), as_dict=True
			)

			for fieldname, value in values.items():
				if value:
					continue

				label = _(frappe.get_meta("Company").get_label(fieldname))
				return frappe.msgprint(
					_("Please set {0} in Company {1} to account for Exchange Gain / Loss").format(
						label, get_link_to_form("Company", self.company)
					),
					title=_("Missing Default in Company"),
					indicator="red" if self.docstatus.is_submitted() else "yellow",
					raise_exception=self.docstatus.is_submitted(),
				)

			exchange_gain_loss_row = self.append(
				"deductions",
				{
					"account": values.exchange_gain_loss_account,
					"cost_center": values.cost_center,
					"is_exchange_gain_loss": 1,
				},
			)

		exchange_gain_loss_row.amount = exchange_gain_loss

	def set_difference_amount(self):
		base_unallocated_amount = flt(self.unallocated_amount) * (
			flt(self.source_exchange_rate)
			if self.payment_type == "Receive"
			else flt(self.target_exchange_rate)
		)

		base_party_amount = flt(self.base_total_allocated_amount) + flt(base_unallocated_amount)
		included_taxes = self.get_included_taxes()

		if self.payment_type == "Receive":
			self.difference_amount = base_party_amount - self.base_received_amount + included_taxes
		elif self.payment_type == "Pay":
			self.difference_amount = self.base_paid_amount - base_party_amount - included_taxes
		else:
			self.difference_amount = self.base_paid_amount - flt(self.base_received_amount) - included_taxes

		total_deductions = sum(flt(d.amount) for d in self.get("deductions"))

		self.difference_amount = flt(
			self.difference_amount - total_deductions, self.precision("difference_amount")
		)

	def get_included_taxes(self):
		included_taxes = 0
		for tax in self.get("taxes"):
			if not tax.included_in_paid_amount:
				continue

			if tax.add_deduct_tax == "Add":
				included_taxes += tax.base_tax_amount
			else:
				included_taxes -= tax.base_tax_amount

		return included_taxes