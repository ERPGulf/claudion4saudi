frappe.ui.form.on("Sales Order", {
  refresh: function (frm) {
    if (flt(frm.doc.per_billed, 6) < 100) {
      frm.add_custom_button(
        "Partial Invoice",
        () => {
          frappe.prompt(
            {
              label: __("Payment Term"),
              fieldname: "payment_term",
              fieldtype: "Link",
              options: "Payment Term",
              description: "Select a Payment Term",
              get_query: () => {
                return {
                  query:
                    "claudion4saudi.deposit_invoice.deposit_invoice.get_payment_schedule_query",
                  filters: { parent: frm.doc.name },
                };
              },
            },
            (values) => {
              frappe.model.open_mapped_doc({
                method:
                  "claudion4saudi.deposit_invoice.deposit_invoice.make_deposit_invoice",
                frm: frm,
                args: { payment_term: values.payment_term },
              });
            },
            "Deposit Invoice"
          );
        },
        __("Create")
      );
    }
  },
});
frappe.ui.form.on("Payment Schedule", {
  payment_amount: calculate_pers,
  invoice_portion: calculate_pers_p,
});
function calculate_pers(frm, cdt, cdn) {
  const row = frappe.get_doc(cdt, cdn);
  row.invoice_portion = (row.payment_amount / frm.doc.grand_total) * 100;
  frm.refresh_field("payment_schedule");
}
function calculate_pers_p(frm, cdt, cdn) {
  const row = frappe.get_doc(cdt, cdn);
  row.payment_amount = (row.invoice_portion / 100) * frm.doc.grand_total;
  frm.refresh_field("payment_schedule");
}
