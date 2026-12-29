# Vision Craft Accounting & Four-Founder Financial Algorithms

This document describes the current accounting, double-entry ledger, founder financial position, inter-founder settlement, customer payment collection, and periodic income/expense algorithms implemented in the Vision Craft backend (`back-end/app/modules/`).

---

## 1. Architecture Overview

Vision Craft uses a **hybrid two-layer financial architecture**:

1. **Double-Entry General Ledger (`accounting` module)**
   - Enforces `Sum(Debits) == Sum(Credits) > 0` for every posted `JournalEntry`.
   - Tracks `Account` balances (`ASSET`, `LIABILITY`, `EQUITY`, `REVENUE`, `EXPENSE`) in LKR (`Numeric(15, 2)`).
   - Supports immutable posted entries with compensatory reversal entries.
2. **Four-Founder Operational & Equalization Layer (`founders` + `commercial` modules)**
   - Vision Craft is operated by **4 equal co-founders** (25.00% ownership & 25.00% profit share each: Janitha, Lalitha, Thakshila, Melanka).
   - There is **no separate business bank account or corporate capital pool** in the operational workflow; the four founders hold cash collected from customers, pay business expenses out-of-pocket, contribute/withdraw funds, and equalize balances directly among themselves.

---

## 2. Double-Entry General Ledger Engine

**Source:** `back-end/app/modules/accounting/ledger_service.py`, `back-end/app/modules/accounting/models.py`

### 2.1 Validation & Posting Rules (`LedgerService.post_journal_entry`)
Every `JournalEntry` must satisfy:
- At least **2** `JournalEntryLine` items.
- Every line has `debit >= 0.00` and `credit >= 0.00`, quantized to 2 decimal places (`Decimal("0.01")`).
- A single line cannot have both `debit > 0` and `credit > 0`.
- Strict balance constraint:
  $$\sum \text{debit} = \sum \text{credit} > 0$$
  Violations raise `LedgerBalanceError`.

### 2.2 Normal Balance Update Rule
When a journal line is posted to an `Account`, `account.current_balance` is updated according to its `classification`:
- **Normal Debit (`ASSET`, `EXPENSE`)**:
  $$\text{current\_balance} \mathrel{+}= (\text{debit} - \text{credit})$$
- **Normal Credit (`LIABILITY`, `EQUITY`, `REVENUE`)**:
  $$\text{current\_balance} \mathrel{+}= (\text{credit} - \text{debit})$$

### 2.3 Immutability & Compensatory Reversals (`LedgerService.create_reversal_entry`)
Posted entries (`status == "POSTED"`) are never deleted or mutated:
- Reversing an entry creates a new `JournalEntry` (`JE-REV-YYYYMMDD-XXXXXX`) with `debit` and `credit` **swapped** on every line.
- Sets `reversal.reversal_of_id = original_entry.id` and marks `original_entry.status = "REVERSED"`.
- Rejects double-reversal if `original_entry.status == "REVERSED"`.

### 2.4 Direct Company Expense (`POST /api/v1/accounting/expenses/quick`)
Posts a 2-line balanced entry with `source_document = "DIRECT-EXPENSE:<vendor>"`:
- **DEBIT**: `expense_account_id` (Expense account)
- **CREDIT**: `payment_account_id` (Cash/Payment account)

---

## 3. Four-Founder Financial Position & Equalization Algorithm

**Source:** `back-end/app/modules/founders/router.py` (`compute_founder_financial_overview`), `back-end/app/modules/founders/models.py`

### 3.1 Per-Founder Inputs Aggregated
For each founder $f \in \text{Founders}$ (ordered by `created_at`):

1. **Total Contributed (`total_contributed_lkr`)**:
   $$\text{capital\_account.current\_balance} + \sum \text{FounderContribution.amount}$$
2. **Withdrawals / Drawings (`withdrawals_lkr`)**:
   $$\text{drawings\_account.current\_balance} + \sum \text{FounderWithdrawal.amount}$$
3. **Personal Expenses Paid (`personal_expenses_paid_lkr`)**:
   $$\sum \text{FounderPersonalExpense.amount} \quad \text{where } \text{status} \neq \text{"REJECTED"}$$
4. **Customer Payments Received / Cash Held (`customer_payments_received_lkr`)**:
   $$\sum \text{CustomerPaymentReceipt.amount} \quad \text{where } \text{collected\_by\_founder\_id} = f.\text{id}$$
5. **Reimbursements Received (`reimbursements_received_lkr`)**:
   $$\sum \text{FounderPersonalExpense.amount} \quad \text{where } \text{status} = \text{"REIMBURSED"}$$
6. **Confirmed Inter-Founder Settlements Paid (`settlements_paid_lkr`)**:
   $$\sum \text{FounderSettlement.amount} \quad \text{where } \text{from\_founder\_id} = f.\text{id} \text{ and } \text{status} = \text{"CONFIRMED"}$$
7. **Confirmed Inter-Founder Settlements Received (`settlements_received_lkr`)**:
   $$\sum \text{FounderSettlement.amount} \quad \text{where } \text{to\_founder\_id} = f.\text{id} \text{ and } \text{status} = \text{"CONFIRMED"}$$

### 3.2 Net Invested & Fair Share Formula
Each founder's net funds supplied into the partnership pool (`total_net_invested_lkr`) is:
$$\text{net\_invested}_f = (\text{total\_contributed}_f + \text{expenses\_paid}_f + \text{settle\_paid}_f) - (\text{total\_withdrawals}_f + \text{reimbursements}_f + \text{customer\_payments}_f + \text{settle\_recv}_f)$$

**Rationale for signs:**
- Contributing money, paying a business expense personally, or paying a settlement to another founder **increases** the net funds $f$ has put into the partnership.
- Withdrawing money, receiving a reimbursement, **collecting cash from a customer** (because the founder now holds that business cash personally), or receiving a settlement from another founder **decreases** the net funds $f$ has supplied.

Across all $N$ founders ($N = 4$):
$$\text{total\_pool} = \sum_{f} \text{net\_invested}_f$$
$$\text{fair\_share} = \text{round}\left(\frac{\text{total\_pool}}{N},\ 2\right)$$

### 3.3 Net Balance & Status Classification
For each founder $f$:
$$\text{net\_balance}_f = \text{net\_invested}_f - \text{fair\_share}$$

- If $\text{net\_balance}_f > 0.01$:
  - `status = "TO_RECEIVE"` (other founders owe $f$ this amount)
  - `amount_to_receive_lkr = net_balance_f`, `amount_to_pay_lkr = 0.00`
- If $\text{net\_balance}_f < -0.01$:
  - `status = "TO_PAY"` ($f$ owes other founders $|\text{net\_balance}_f|$)
  - `amount_to_receive_lkr = 0.00`, `amount_to_pay_lkr = |\text{net\_balance}_f|`
- Otherwise ($|\text{net\_balance}_f| \le 0.01$):
  - `status = "SETTLED"`

### 3.4 Greedy Pairwise Debt Simplification (Minimal Transfers)
To compute `simplified_settlement_transfers`:
1. Partition founders into:
   - `debtors`: founders with `to_pay > 0.01`, sorted **descending** by `to_pay`.
   - `creditors`: founders with `to_recv > 0.01`, sorted **descending** by `to_recv`.
2. Use a two-pointer greedy match (`d = 0, c = 0`):
   - `settle_amt = min(debtors[d].amt, creditors[c].amt)`
   - Emit transfer: `debtor -> creditor : settle_amt`
   - Subtract `settle_amt` from both `debtors[d]` and `creditors[c]`.
   - Advance pointer `d` when `debtors[d].amt <= 0.01`; advance pointer `c` when `creditors[c].amt <= 0.01`.
3. Per-founder pairwise totals:
   - `amounts_owed_to_others_lkr` = sum of `transfers` where `from_founder_id == f.id`
   - `amounts_owed_by_others_lkr` = sum of `transfers` where `to_founder_id == f.id`

> **Note:** An inter-founder settlement (`FounderSettlement`) transfers $\Delta$ from `from_founder` (`+settle_paid`) to `to_founder` (`+settle_recv`). Because $+\Delta - \Delta = 0$, `total_pool` and `fair_share` remain invariant while the two founders' `net_balance` values move toward `0.00`.

---

## 4. Founder Expense Claim Lifecycle (Ledger Integration)

**Source:** `back-end/app/modules/founders/router.py`

1. **Submit (`POST /api/v1/founders/expenses`)**:
   - Creates `FounderPersonalExpense` (`FEXP-YYYYMM-XXXXXX`) with `status = "SUBMITTED"`.
   - Included immediately in `compute_founder_financial_overview` (all claims except `REJECTED`).
   - No `JournalEntry` is posted yet.
2. **Approve (`POST /api/v1/founders/expenses/{claim_id}/approve`)**:
   - Requires `status == "SUBMITTED"`.
   - Posts balanced `JournalEntry` (`JE-FEXP-<expense_number>`):
     - **DEBIT**: `claim.category_account_id` (Expense / Inventory Asset)
     - **CREDIT**: `founder.payable_account_id` (`2051`–`2054` Due to Founder Liability)
   - Sets `status = "APPROVED"`.
3. **Reimburse (`POST /api/v1/founders/expenses/{claim_id}/reimburse`)**:
   - Requires `status == "APPROVED"`.
   - Posts balanced `JournalEntry` (`JE-REIMB-<expense_number>`):
     - **DEBIT**: `founder.payable_account_id` (reduces liability)
     - **CREDIT**: `payload.payment_account_id`
   - Sets `status = "REIMBURSED"`.

---

## 5. Customer Payment Collection & Duplicate Prevention

**Source:** `back-end/app/modules/commercial/router.py` (`record_order_payment`)

**Endpoints:** `PATCH /api/v1/commercial/orders/{order_id}/payment` and `POST /api/v1/commercial/orders/{order_id}/record-payment`

### 5.1 Duplicate Full-Payment Guard
If `order.payment_status == "PAID"` and the incoming request is not resetting to `"UNPAID"`, the API rejects it with `400 Bad Request` (`"Order is already fully paid. Duplicate payment recording prevented."`).

### 5.2 Payment Status Resolution
If `payload.payment_status` is omitted:
- If `paid_amount_lkr` is provided:
  - If `order.paid_amount_lkr + paid_amount_lkr >= order.total_amount_lkr` $\rightarrow$ `"PAID"`
  - Else $\rightarrow$ `"PARTIALLY_PAID"`
- Else $\rightarrow$ `"PAID"`

### 5.3 Balance & Receipt Updates
- **`PAID`**: `payment_amount = payload.paid_amount_lkr` or remaining unpaid `(total_amount_lkr - paid_amount_lkr)`. Sets `order.paid_amount_lkr = order.total_amount_lkr`, `order.payment_status = "PAID"`, `order.paid_at = now`.
- **`PARTIALLY_PAID`**: Adds `payment_amount` to `order.paid_amount_lkr`. If `order.paid_amount_lkr >= order.total_amount_lkr`, promotes `order.payment_status` to `"PAID"`.
- **`UNPAID`**: Resets `paid_amount_lkr = 0.00`, `payment_collected_by = None`, `paid_at = None`.

When `payment_amount > 0.00`:
- Resolves the collecting `Founder` by `display_name == collector_name` (falling back to the first founder if no exact match).
- Creates a `CustomerPaymentReceipt` (`RCPT-YYYY-NNNN`) linked to `order_id`, `invoice_id`, and `collected_by_founder_id`.
- Syncs linked `Invoice.status = "PAID"` once `order.paid_amount_lkr >= order.total_amount_lkr`.

---

## 6. Periodic Business Income & Expenses Summary

**Source:** `back-end/app/modules/accounting/router.py` (`get_income_expenses_summary`)

**Endpoint:** `GET /api/v1/accounting/income-expenses?period={daily|weekly|monthly|custom}&start_date=...&end_date=...`

### 6.1 Period Window Calculation
- `daily`: `[today, today]`
- `weekly`: `[today - 7 days, today]`
- `monthly`: `[first day of current month, today]`
- `custom`: `[start_date or (today - 30 days), end_date or today]`

### 6.2 Anti-Double-Counting & Transfer Exclusion Rules
1. **Realized Business Income (`total_income_lkr`)**:
   - Computed **only** from `CustomerPaymentReceipt` rows within `[start_dt, end_dt]`, grouped by `payment_method`.
   - Quotations and unpaid invoices are **never** counted as income, preventing double-counting when a quotation $\rightarrow$ order $\rightarrow$ invoice $\rightarrow$ payment.
2. **Business Expenses (`total_expenses_lkr`)**:
   - **A. Founder Personal Expenses**: Sum of `FounderPersonalExpense.amount` where `purchase_date` is in range and `status != "REJECTED"`, grouped by `Account.name`.
   - **B. Direct Company Expenses**: Sum of `JournalEntryLine.debit` where `JournalEntry.status == "POSTED"`, `Account.classification == "EXPENSE"`, and `JournalEntry.source_document LIKE "DIRECT-EXPENSE:%"`.
   - *(Filtering by `DIRECT-EXPENSE:%` ensures approved `FounderPersonalExpense` claims that also posted a `JE-FEXP-...` journal entry are not counted twice.)*
3. **Inter-Founder Settlements Excluded**:
   - `FounderSettlement` records are **not** included in either income or expenses; they are strictly transfers between co-founders.
4. **Net Amount**:
   $$\text{net\_amount\_lkr} = (\text{total\_income\_lkr} - \text{total\_expenses\_lkr}).\text{quantize}(0.01)$$
