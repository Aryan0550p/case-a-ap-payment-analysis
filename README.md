# Case A - Move Vehicle onto the central payment run?

## 1. The Situation

Message from the Global AP Leader:

> "Vehicle Business Segment is dragging our supplier payment performance down. On-time payment for Mexico and Brazil is stuck around 65% and getting worse every month. On top of that, when I tried to combine the Oracle invoices with our vendor master, almost none of the Oracle suppliers matched, so I can't even trust their vendor data. I'm proposing we move Vehicle onto the central US payment run from next month. I've also heard we may have paid some invoices twice. Data Engineering, please confirm by Friday."

## 2. Your role and your task

You are a Data Engineer in the Finance Data Engineering team. You have supplier invoices (bills from companies we buy materials and services from) and payments made against them, covering Nov 2025 to Jun 2026. The data covers 10 group companies across 5 business segments. Each company records amounts in its own currency (for example INR, EUR, USD). Some companies use SAP and others use Oracle, so the same kind of data arrives in two different layouts.

Your job:

1. Clean the raw data and build a repeatable pipeline that produces the same results every time. Combine SAP and Oracle invoices into one consistent table.
2. Calculate on-time payment % for each business segment and month (Jan to Jun 2026).
3. Find duplicate invoices, including supplier bills entered twice with small differences in invoice numbers. Report their count, total value in USD, and how many have already been paid.
4. Tell the AP Leader whether the claims above are correct and whether the central US payment-run proposal should proceed. If not, explain what is happening and what should be done instead.

## 3. Key terms (read these first)

| Term | What it means |
|---|---|
| Invoice | A supplier's bill for goods or services that we must pay. SAP: `BLART = RE`; Oracle: `INVOICE_TYPE = STANDARD`. |
| Credit memo | A supplier credit that reduces what we owe, for example after a return or overcharge. SAP: `BLART = KG`; Oracle: `INVOICE_TYPE = CREDIT`. Typically recorded as a negative amount. |
| Due date | The last agreed date to pay an invoice in full. SAP: `NETDT`; Oracle: `DUE_DATE`. |
| On-time payment | An invoice fully paid on or before its due date. An unpaid invoice past its due date is late. |
| Payment line | One payment made against an invoice (`ap_payments`). An invoice can have several partial payments. |
| Payment terms | `NT30`, `NT45`, `NT60`, `NT90` mean payment is due 30, 45, 60, or 90 days after invoice date. `2/10NT30` gives a 2% discount if paid within 10 days; otherwise full payment is due within 30 days. |
| Supplier / vendor | A company from which we buy goods or services. Supplier details are in `vendor_master`. |
| Vendor ID | The supplier key. SAP uses a 10-digit value with leading zeros; Oracle supplier numbers omit those leading zeros. |
| Supplier invoice number | The number printed on the supplier's bill (`XBLNR` / `INVOICE_NUM`). It is not unique across suppliers. |
| Internal invoice ID | The ERP's identifier (`BELNR` / `INVOICE_ID`), used by payments as `invoice_ref`. |
| Duplicate invoice | A potentially repeated entry of the same supplier bill, including minor invoice-number variations. Investigate before deciding whether it is a true duplicate. |
| Business segment | A business division, such as Vehicle or Aerospace, from `company_codes.segment`. |
| FX rate | The monthly rate used to convert an invoice's local-currency amount to USD, from `fx_rates`. |
| Extract date | The reporting cutoff: 30-Jun-2026. |

## 4. How to calculate

### A. On-time payment % by segment and month (Jan to Jun 2026)

**On-time payment % = (number of invoices paid in full on or before their due date / number of invoices due in the period) x 100**

- Group invoices by **due-date month** and business segment. Measure invoices due Jan-Jun 2026.
- Add all payment lines against an invoice to determine whether it was paid in full by its due date. A partial payment alone does not make an invoice on time.
- An invoice still unpaid after its due date is late as of the 30-Jun-2026 extract date.
- Explain how you handle credits, duplicate records, missing due dates and other ambiguous cases; do not silently exclude records.

### B. Duplicate-invoice exposure

Find potential instances where the same supplier bill was recorded more than once, even when the supplier invoice number differs slightly. Report:

- **Duplicate count**
- **Total duplicate-invoice exposure in USD**
- **Number already paid**

Explain your matching logic and how you distinguish true duplicates from legitimate repeated invoice numbers or credit memos.

### C. Converting to US dollars

**USD amount = local amount x `avg_rate` for the month of the invoice date**

Use `fx_rates` for the invoice's currency and invoice month. Explain how you handle missing, duplicate or questionable rates.

## 5. The Data

| File Name | What one row is | Columns |
|---|---|---|
| `ap_invoices_sap` | One SAP invoice (1,855 rows) | `BUKRS`, `BELNR`, `GJAHR`, `BLART`, `LIFNR`, `XBLNR`, `BLDAT`, `BUDAT`, `NETDT`, `WAERS`, `WRBTR`, `EBELN` |
| `ap_invoices_oracle` | One Oracle invoice (1,168 rows) | `LEDGER_ENTITY`, `INVOICE_ID`, `SUPPLIER_NUM`, `INVOICE_NUM`, `INVOICE_DATE`, `GL_DATE`, `DUE_DATE`, `INVOICE_CURRENCY_CODE`, `INVOICE_AMOUNT`, `INVOICE_TYPE`, `PO_NUMBER` |
| `ap_payments` | One payment line (2,585 rows) | `payment_id`, `source_erp`, `company_code`, `invoice_ref`, `vendor_id`, `payment_date`, `amount_paid`, `currency`, `payment_method` |
| `vendor_master` | One vendor (162 rows) | `vendor_id`, `vendor_name`, `country`, `vendor_category`, `payment_terms`, `vendor_status`, `created_on` |
| `company_codes` | One legal entity (10 rows) | `company_code`, `entity_name`, `country`, `local_currency`, `segment`, `region`, `source_erp` |
| `fx_rates` | One currency/month rate (72 rows) | `rate_month`, `from_currency`, `to_currency`, `avg_rate` |
| `data_dictionary` | One column definition (50 rows) | `tab`, `column`, `what_it_means`, `format_or_example` |

### Getting started

- The source data is provided in the case-study Excel workbook; its tabs correspond to the data files listed above.
- `Data_Dictionary_Case_A.xlsx` explains the columns and provides examples.
- Use `submission_yourname_case_a/` as the sample submission format. It includes `Case_A_Results.xlsx` and a `code/` folder.
- You can fork this repository or download the files and folders you need. Make sure your working copy includes the source data, data dictionary, and sample submission folder.

## 6. Before you start

- The data comes straight from the source systems and has **NOT** been cleaned. Finding and explaining data-quality issues is part of the assessment.
- SAP and Oracle use different column names, date formats and vendor-number formats. Use the `data_dictionary` tab to map them.
- Do not edit the data files manually. Perform all cleaning and transformations in code so they are reproducible.
- Do not silently drop rows. Document each fix, flag, rejection or assumption, including its impact.
- If something is unclear, make a reasonable assumption, explain it in your submission and continue. We assess your reasoning.

## 7. What to submit

- **Recommendation:** A short response addressed to the AP Leader. State go, no-go or a modified plan within the first three lines. Support it with no more than five key numbers and keep it to one screen.
- **Data quality findings:** List the issues found, the number of rows or amount affected, and whether you fixed, flagged or rejected them, with reasons. Never drop rows silently.
- **Pipeline code (ETL = Extract, Transform, Load):** SQL and/or Python that reads raw tabs/CSVs, cleans and combines the invoices, and loads a clean target model. It must run end-to-end with one command and reproduce every number in the recommendation. Show rows in, loaded and rejected.
- **KPIs and chart:** On-time payment % by segment and month (Jan-Jun 2026), and duplicate-invoice exposure (count, USD value, already paid). Put each chart or table in its own tab, with a one-line purpose in cell B2.

## 8. How to submit

1. Download the `submission_yourname_case_a` folder and use it as your template. Replace `yourname` with your name.
2. Complete `Case_A_Results.xlsx`, including the `Submission` and `AI Declaration` tab, and put your code in the `code/` folder.
3. Zip the completed folder as `YourName_CaseB.zip`.
4. Email the ZIP as instructed.

**Time allowed:** 72 hours. **Expected effort:** 6-8 hours.

## 9. Using AI tools (you must tell us)

You may use AI tools such as ChatGPT, Claude, Copilot or Gemini. We use them at work too. Using AI will not cost you marks; not disclosing it will.

If you used AI, fill the **`AI Declaration` tab** in the Results excel:

- which tool(s) you used and for what
- 2-3 key prompts, as typed
- how you checked the output (row counts, totals, spot checks)
- the benefit you got
- what worked well
- what did not work well, and at least one place where you disagreed with or corrected the AI

You must be able to explain every line of code you submit. In the interview, we may ask you to change a rule live.

This is mock data and safe to use in prompts. In a real job, never paste confidential company data into public AI tools.

All company, vendor, customer and amount data in this workbook is fictitious and created for assessment only.
