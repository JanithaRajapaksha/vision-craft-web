"use client";

import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { Sidebar } from "@/components/layout/sidebar";
import { Header } from "@/components/layout/header";
import { AddExpenseModal, AddExpenseAccount } from "@/components/accounts/add-expense-modal";
import { formatLKR } from "@/lib/utils";
import { getStoredUser, getStoredToken, clearAuthSession, isFounder } from "@/lib/auth";
import {
  AlertCircle,
  ArrowLeft,
  Calendar,
  CheckCircle2,
  DollarSign,
  Layers,
  Receipt,
  RefreshCw,
  ShieldAlert,
  TrendingUp,
  X,
} from "lucide-react";

interface FounderSummary {
  id: string;
  user_id: string;
  display_name: string;
  ownership_percentage: string;
  profit_share_percentage: string;
  capital_balance: string;
  drawings_balance: string;
  amount_due_reimbursement: string;
}

interface AccountItem {
  id: string;
  code: string;
  name: string;
  classification: string;
  current_balance: string;
}

interface JournalLine {
  id: string;
  account_code: string;
  account_name: string;
  debit: string;
  credit: string;
  memo?: string;
}

interface JournalEntry {
  id: string;
  entry_number: string;
  entry_date: string;
  description: string;
  status: string;
  source_document?: string;
  lines: JournalLine[];
  created_at: string;
}

interface FounderSettlementPosition {
  founder_id: string;
  user_id: string;
  display_name: string;
  ownership_percentage: string;
  personal_expenses_paid_lkr: string;
  customer_payments_received_lkr?: string;
  settlements_paid_lkr?: string;
  settlements_received_lkr?: string;
  net_balance_lkr: string;
  current_net_position_lkr?: string;
  status: "TO_RECEIVE" | "TO_PAY" | "SETTLED";
  amount_to_receive_lkr: string;
  amount_to_pay_lkr: string;
  expenses_paid_lkr?: string;
  expense_share_lkr?: string;
  income_collected_lkr?: string;
  income_share_lkr?: string;
  transfers_sent_lkr?: string;
  transfers_received_lkr?: string;
  pending_claims_total_lkr?: string;
}

interface SettlementTransfer {
  from_founder_id: string;
  from_founder_name: string;
  to_founder_id: string;
  to_founder_name: string;
  amount_lkr: string;
  description: string;
}

interface FounderSettlementRecord {
  id: string;
  settlement_number: string;
  from_founder_id: string;
  from_founder_name: string;
  to_founder_id: string;
  to_founder_name: string;
  amount_lkr: string;
  settlement_date: string;
  description: string;
  status: "PENDING" | "CONFIRMED" | "REJECTED";
  confirmed_by_name?: string;
  created_at: string;
}

interface FounderFinancialOverview {
  positions: FounderSettlementPosition[];
  simplified_settlement_transfers?: SettlementTransfer[];
  transfers?: SettlementTransfer[];
  settlements_history?: FounderSettlementRecord[];
}

interface ReconciliationFounderRow {
  founder_id: string;
  display_name: string;
  shared_balance_lkr: string;
  current_account_lkr: string;
  income_share_lkr: string;
  expense_share_lkr: string;
  expected_balance_lkr: string;
  difference_lkr: string;
}

interface ReconciliationStatus {
  is_reconciled: boolean;
  sum_balances_lkr: string;
  total_debits_lkr: string;
  total_credits_lkr: string;
  ledger_balanced: boolean;
  founders: ReconciliationFounderRow[];
}

interface IncomeExpensesSummary {
  period: string;
  start_date: string;
  end_date: string;
  total_income_lkr: string;
  total_expenses_lkr: string;
  net_amount_lkr: string;
}

interface ExpenseClaim {
  id: string;
  expense_number: string;
  founder_id: string;
  founder_name: string;
  vendor: string;
  category_account_name?: string;
  amount: string;
  description: string;
  status: string;
  purchase_date: string;
  added_by_name?: string;
  voided_at?: string;
  voided_by_name?: string;
  void_reason?: string;
}

export default function AccountsDetailsPage() {
  const router = useRouter();
  const [currentPartner, setCurrentPartner] = useState("Founder");
  const [founders, setFounders] = useState<Array<{ id: string; user_id: string; display_name: string }>>([]);
  const [currentFounderId, setCurrentFounderId] = useState<string>("");
  const [accounts, setAccounts] = useState<AccountItem[]>([]);
  const [journalEntries, setJournalEntries] = useState<JournalEntry[]>([]);
  const [expenseClaims, setExpenseClaims] = useState<ExpenseClaim[]>([]);
  const [settlementOverview, setSettlementOverview] = useState<FounderFinancialOverview | null>(null);
  const [reconciliation, setReconciliation] = useState<ReconciliationStatus | null>(null);
  const [showReconciliationDetails, setShowReconciliationDetails] = useState(false);
  const [incomeExpenses, setIncomeExpenses] = useState<IncomeExpensesSummary | null>(null);
  const [incomePeriod, setIncomePeriod] = useState<"daily" | "weekly" | "monthly" | "custom">("monthly");
  const [customStart, setCustomStart] = useState("");
  const [customEnd, setCustomEnd] = useState("");
  const [loading, setLoading] = useState(true);
  const [accessDenied, setAccessDenied] = useState(false);
  const [isExpenseModalOpen, setIsExpenseModalOpen] = useState(false);
  const [feedbackMessage, setFeedbackMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);

  const handleUnauthorized = () => {
    clearAuthSession();
    router.push("/login?redirect=/admin/details");
  };

  const fetchIncomeExpenses = async (period: string, start?: string, end?: string) => {
    try {
      const token = getStoredToken();
      let url = `/api/v1/accounting/income-expenses?period=${period}`;
      if (period === "custom" && start && end) {
        url += `&start_date=${start}&end_date=${end}`;
      }
      const res = await fetch(url, { headers: { Authorization: `Bearer ${token}` } });
      if (res.ok) {
        setIncomeExpenses(await res.json());
      }
    } catch (err) {
      console.error("Failed to fetch income expenses:", err);
    }
  };

  const fetchData = async () => {
    try {
      setLoading(true);
      const user = getStoredUser();
      const token = getStoredToken();
      if (!token || !user) {
        handleUnauthorized();
        return;
      }
      if (!isFounder(user)) {
        setAccessDenied(true);
        setLoading(false);
        return;
      }
      setCurrentPartner(user.full_name || "Founder");
      const headers = { Authorization: `Bearer ${token}` };

      const [foundersRes, claimsRes, accountsRes, journalRes, settlementsRes, reconRes] = await Promise.all([
        fetch("/api/v1/founders", { headers }),
        fetch("/api/v1/founders/expenses", { headers }),
        fetch("/api/v1/accounting/accounts", { headers }),
        fetch("/api/v1/accounting/journal?limit=30", { headers }),
        fetch("/api/v1/founders/settlements", { headers }),
        fetch("/api/v1/accounting/reconciliation", { headers }),
      ]);

      if (foundersRes.status === 401 || accountsRes.status === 401) {
        handleUnauthorized();
        return;
      }

      if (foundersRes.ok) {
        const fData: FounderSummary[] = await foundersRes.json();
        setFounders(fData);
        const me = fData.find((f) => f.user_id === user.id);
        if (me) {
          setCurrentFounderId(me.id);
          setCurrentPartner(me.display_name);
        }
      }
      if (claimsRes.ok) setExpenseClaims(await claimsRes.json());
      if (accountsRes.ok) setAccounts(await accountsRes.json());
      if (journalRes.ok) setJournalEntries(await journalRes.json());
      if (settlementsRes.ok) setSettlementOverview(await settlementsRes.json());
      if (reconRes.ok) setReconciliation(await reconRes.json());
      await fetchIncomeExpenses(incomePeriod, customStart, customEnd);
    } catch (err) {
      console.error("Failed to fetch accounting details:", err);
      setFeedbackMessage({ type: "error", text: "Failed to load details." });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, []);

  const handleVoidExpense = async (claimId: string) => {
    const reason = prompt("Reason for voiding this expense (required):");
    if (reason === null) return;
    if (reason.trim().length < 2) {
      setFeedbackMessage({ type: "error", text: "A reason (at least 2 characters) is required." });
      return;
    }
    try {
      const token = getStoredToken();
      const res = await fetch(`/api/v1/founders/expenses/${claimId}/void`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ reason: reason.trim() }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to void expense");
      }
      setFeedbackMessage({ type: "success", text: "Expense voided via reversal event." });
      await fetchData();
    } catch (err: any) {
      setFeedbackMessage({ type: "error", text: err.message || "Could not void expense." });
    }
  };

  const handleReverseEntry = async (entryId: string, entryNumber: string) => {
    if (!confirm(`Create an audited reversal for ${entryNumber}?`)) return;
    try {
      const token = getStoredToken();
      const res = await fetch(`/api/v1/accounting/journal/${entryId}/reverse`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ reason: "Audited manual reversal request from details page" }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to reverse journal entry");
      }
      setFeedbackMessage({ type: "success", text: `Reversed ${entryNumber}.` });
      await fetchData();
    } catch (err: any) {
      setFeedbackMessage({ type: "error", text: err.message || "Could not reverse journal entry." });
    }
  };

  if (accessDenied) {
    return (
      <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col items-center justify-center p-6 text-center">
        <div className="max-w-md w-full bg-slate-900 border border-slate-800 rounded-2xl p-8 shadow-2xl space-y-4">
          <ShieldAlert className="w-10 h-10 text-rose-500 mx-auto" />
          <h1 className="text-xl font-bold text-white">Restricted Management Area</h1>
          <Link href="/portal" className="inline-block py-2 px-4 rounded-xl bg-blue-600 text-white text-xs font-semibold">
            Go to Customer Portal
          </Link>
        </div>
      </div>
    );
  }

  const bankAcc = accounts.find((a) => a.code === "1011");
  const cashAcc = accounts.find((a) => a.code === "1010");
  const arAcc = accounts.find((a) => a.code === "1020");
  const filamentStockAcc = accounts.find((a) => a.code === "1050");
  const electronicsStockAcc = accounts.find((a) => a.code === "1060");

  const totalLiquidCash =
    (bankAcc ? parseFloat(bankAcc.current_balance) : 0) +
    (cashAcc ? parseFloat(cashAcc.current_balance) : 0);
  const totalAR = arAcc ? parseFloat(arAcc.current_balance) : 0;
  const totalStockValue =
    (filamentStockAcc ? parseFloat(filamentStockAcc.current_balance) : 0) +
    (electronicsStockAcc ? parseFloat(electronicsStockAcc.current_balance) : 0);

  const voidedExpenses = expenseClaims.filter(
    (c) => c.status === "VOIDED" || c.voided_at || c.voided_by_name
  );
  const transfers =
    settlementOverview?.transfers || settlementOverview?.simplified_settlement_transfers || [];

  return (
    <div className="flex min-h-screen bg-slate-50">
      <Sidebar onOpenQuickExpense={() => setIsExpenseModalOpen(true)} />

      <div className="flex-1 flex flex-col min-w-0">
        <Header currentPartner={currentPartner} />

        <main className="p-4 sm:p-6 space-y-6 max-w-7xl mx-auto w-full">
          {/* Top Header */}
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
            <div>
              <Link
                href="/admin"
                className="inline-flex items-center space-x-1 text-xs font-semibold text-blue-600 hover:underline mb-1"
              >
                <ArrowLeft className="w-3.5 h-3.5" />
                <span>Back to Accounts</span>
              </Link>
              <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-slate-900">
                Accounting Details & Ledger
              </h1>
              <p className="text-xs text-slate-500 mt-0.5">
                Founder breakdown, income/expense summary, expense table, void history, and general ledger.
              </p>
            </div>
            <button
              type="button"
              onClick={fetchData}
              className="self-start sm:self-auto inline-flex items-center space-x-1.5 px-3 py-2 bg-white border border-slate-200 rounded-lg text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
              <span>Refresh</span>
            </button>
          </div>

          {feedbackMessage && (
            <div
              className={`p-3 rounded-xl border text-xs flex items-center justify-between gap-2 ${
                feedbackMessage.type === "success"
                  ? "bg-emerald-50 border-emerald-200 text-emerald-800"
                  : "bg-rose-50 border-rose-200 text-rose-800"
              }`}
            >
              <div className="flex items-center space-x-2">
                {feedbackMessage.type === "success" ? (
                  <CheckCircle2 className="w-4 h-4 shrink-0" />
                ) : (
                  <AlertCircle className="w-4 h-4 shrink-0" />
                )}
                <span>{feedbackMessage.text}</span>
              </div>
              <button type="button" onClick={() => setFeedbackMessage(null)} className="cursor-pointer">
                <X className="w-4 h-4" />
              </button>
            </div>
          )}

          {/* Income & Expense Summary */}
          <div className="bg-white rounded-2xl border border-slate-200 p-4 sm:p-5 shadow-xs space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
              <div>
                <h2 className="text-sm font-bold text-slate-900 flex items-center space-x-2">
                  <Calendar className="w-4 h-4 text-blue-600" />
                  <span>Income & Expenses Summary</span>
                </h2>
                <p className="text-xs text-slate-500 mt-0.5">
                  {incomeExpenses
                    ? `${incomeExpenses.start_date} to ${incomeExpenses.end_date}`
                    : "Select a period"}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                {(["daily", "weekly", "monthly", "custom"] as const).map((p) => (
                  <button
                    key={p}
                    type="button"
                    onClick={() => {
                      setIncomePeriod(p);
                      fetchIncomeExpenses(p, customStart, customEnd);
                    }}
                    className={`px-2.5 py-1 rounded-lg text-xs font-semibold capitalize cursor-pointer border ${
                      incomePeriod === p
                        ? "bg-slate-900 text-white border-slate-900"
                        : "bg-white text-slate-600 border-slate-200 hover:bg-slate-50"
                    }`}
                  >
                    {p}
                  </button>
                ))}
              </div>
            </div>

            {incomePeriod === "custom" && (
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <input
                  type="date"
                  value={customStart}
                  onChange={(e) => setCustomStart(e.target.value)}
                  className="border border-slate-300 rounded-lg px-2.5 py-1.5"
                />
                <span className="text-slate-400">to</span>
                <input
                  type="date"
                  value={customEnd}
                  onChange={(e) => setCustomEnd(e.target.value)}
                  className="border border-slate-300 rounded-lg px-2.5 py-1.5"
                />
                <button
                  type="button"
                  onClick={() => fetchIncomeExpenses("custom", customStart, customEnd)}
                  className="px-3 py-1.5 rounded-lg bg-blue-600 text-white font-semibold cursor-pointer"
                >
                  Apply
                </button>
              </div>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div className="p-4 rounded-xl bg-emerald-50/70 border border-emerald-200">
                <span className="text-[11px] font-bold text-emerald-800 uppercase tracking-wider block">
                  Total Income
                </span>
                <span className="text-xl font-black font-mono text-emerald-950 block mt-1">
                  {formatLKR(incomeExpenses?.total_income_lkr || "0.00")}
                </span>
              </div>
              <div className="p-4 rounded-xl bg-rose-50/70 border border-rose-200">
                <span className="text-[11px] font-bold text-rose-800 uppercase tracking-wider block">
                  Total Expenses
                </span>
                <span className="text-xl font-black font-mono text-rose-950 block mt-1">
                  {formatLKR(incomeExpenses?.total_expenses_lkr || "0.00")}
                </span>
              </div>
              <div className="p-4 rounded-xl bg-blue-50/70 border border-blue-200">
                <span className="text-[11px] font-bold text-blue-800 uppercase tracking-wider block">
                  Net Period Amount
                </span>
                <span
                  className={`text-xl font-black font-mono block mt-1 ${
                    parseFloat(incomeExpenses?.net_amount_lkr || "0") >= 0
                      ? "text-emerald-800"
                      : "text-rose-800"
                  }`}
                >
                  {formatLKR(incomeExpenses?.net_amount_lkr || "0.00")}
                </span>
              </div>
            </div>
          </div>

          {/* 4 Co-Founder Breakdown Cards */}
          <div className="space-y-4">
            <h2 className="text-sm font-bold uppercase tracking-wider text-slate-800">
              Co-Founder Breakdown
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              {(settlementOverview?.positions || []).map((pos) => {
                const isToReceive = pos.status === "TO_RECEIVE";
                const isToPay = pos.status === "TO_PAY";
                return (
                  <div
                    key={pos.founder_id}
                    className="bg-white p-4 rounded-xl border border-slate-200 shadow-xs flex flex-col justify-between"
                  >
                    <div>
                      <div className="flex items-center justify-between pb-2 border-b border-slate-100">
                        <span className="font-bold text-sm text-slate-900">{pos.display_name}</span>
                        <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 border border-slate-200">
                          {pos.ownership_percentage}%
                        </span>
                      </div>

                      <div className="my-3">
                        {isToReceive && (
                          <div className="px-2.5 py-2 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-bold flex justify-between">
                            <span>To receive</span>
                            <span className="font-mono">{formatLKR(pos.amount_to_receive_lkr)}</span>
                          </div>
                        )}
                        {isToPay && (
                          <div className="px-2.5 py-2 rounded-lg bg-amber-50 border border-amber-200 text-amber-800 text-xs font-bold flex justify-between">
                            <span>To pay</span>
                            <span className="font-mono">{formatLKR(pos.amount_to_pay_lkr)}</span>
                          </div>
                        )}
                        {!isToReceive && !isToPay && (
                          <div className="px-2.5 py-2 rounded-lg bg-slate-50 border border-slate-200 text-slate-600 text-xs font-bold text-center">
                            Settled Up
                          </div>
                        )}
                      </div>

                      <div className="space-y-1.5 text-xs text-slate-600">
                        <div className="flex justify-between">
                          <span>Expenses Paid:</span>
                          <span className="font-mono font-medium text-slate-800">
                            {formatLKR(pos.expenses_paid_lkr ?? pos.personal_expenses_paid_lkr)}
                          </span>
                        </div>
                        <div className="flex justify-between">
                          <span>Expense Share:</span>
                          <span className="font-mono font-medium text-rose-700">
                            {formatLKR(pos.expense_share_lkr || "0.00")}
                          </span>
                        </div>
                        <div className="flex justify-between">
                          <span>Income Collected:</span>
                          <span className="font-mono font-medium text-blue-900">
                            {formatLKR(pos.income_collected_lkr ?? pos.customer_payments_received_lkr ?? "0.00")}
                          </span>
                        </div>
                        <div className="flex justify-between">
                          <span>Income Share:</span>
                          <span className="font-mono font-medium text-emerald-700">
                            {formatLKR(pos.income_share_lkr || "0.00")}
                          </span>
                        </div>
                        <div className="flex justify-between text-slate-500">
                          <span>Transfers Sent:</span>
                          <span className="font-mono">
                            {formatLKR(pos.transfers_sent_lkr ?? pos.settlements_paid_lkr ?? "0.00")}
                          </span>
                        </div>
                        <div className="flex justify-between text-slate-500">
                          <span>Transfers Received:</span>
                          <span className="font-mono">
                            {formatLKR(pos.transfers_received_lkr ?? pos.settlements_received_lkr ?? "0.00")}
                          </span>
                        </div>
                      </div>
                    </div>

                    <div className="mt-4 pt-2.5 border-t border-slate-100 flex justify-between text-xs">
                      <span className="font-semibold text-slate-700">Net Position:</span>
                      <span
                        className={`font-mono font-bold ${
                          parseFloat(pos.current_net_position_lkr || pos.net_balance_lkr) >= 0
                            ? "text-emerald-700"
                            : "text-amber-700"
                        }`}
                      >
                        {parseFloat(pos.current_net_position_lkr || pos.net_balance_lkr) >= 0 ? "+" : ""}
                        {formatLKR(pos.current_net_position_lkr || pos.net_balance_lkr)}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Reconciliation Status Strip */}
            {reconciliation && (
              <div
                className={`p-3 rounded-xl border text-xs space-y-2 ${
                  reconciliation.is_reconciled
                    ? "bg-emerald-50 border-emerald-200 text-emerald-900"
                    : "bg-rose-50 border-rose-200 text-rose-900"
                }`}
              >
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                  <div className="flex items-center space-x-2">
                    {reconciliation.is_reconciled ? (
                      <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                    ) : (
                      <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />
                    )}
                    <span>
                      <strong>Ledger Reconciliation:</strong>{" "}
                      {reconciliation.is_reconciled
                        ? "Reconciled (all founder diffs = 0.00 LKR)"
                        : "Mismatch detected — see founder differences below"}
                    </span>
                  </div>
                  <div className="font-mono text-[11px] flex flex-wrap items-center gap-3">
                    <span>Sum(Balances): {formatLKR(reconciliation.sum_balances_lkr)}</span>
                    <span>DR: {formatLKR(reconciliation.total_debits_lkr)}</span>
                    <span>CR: {formatLKR(reconciliation.total_credits_lkr)}</span>
                    <button
                      type="button"
                      onClick={() => setShowReconciliationDetails((v) => !v)}
                      className="font-sans underline font-semibold cursor-pointer"
                    >
                      {showReconciliationDetails || !reconciliation.is_reconciled ? "Hide Details" : "Details"}
                    </button>
                  </div>
                </div>
                {(showReconciliationDetails || !reconciliation.is_reconciled) && (
                  <div className="overflow-x-auto bg-white rounded-lg border border-slate-200 text-slate-800">
                    <table className="w-full text-left text-[11px]">
                      <thead className="bg-slate-50 text-slate-500 uppercase text-[10px] border-b border-slate-200">
                        <tr>
                          <th className="py-1.5 px-3">Founder</th>
                          <th className="py-1.5 px-3 text-right">Shared Bal</th>
                          <th className="py-1.5 px-3 text-right">Current(f)</th>
                          <th className="py-1.5 px-3 text-right">+ Inc Share</th>
                          <th className="py-1.5 px-3 text-right">- Exp Share</th>
                          <th className="py-1.5 px-3 text-right">Expected</th>
                          <th className="py-1.5 px-3 text-right">Diff</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 font-mono">
                        {reconciliation.founders.map((row) => (
                          <tr
                            key={row.founder_id}
                            className={parseFloat(row.difference_lkr) !== 0 ? "bg-rose-50 text-rose-900 font-bold" : ""}
                          >
                            <td className="py-1.5 px-3 font-sans font-semibold">{row.display_name}</td>
                            <td className="py-1.5 px-3 text-right">{formatLKR(row.shared_balance_lkr)}</td>
                            <td className="py-1.5 px-3 text-right">{formatLKR(row.current_account_lkr)}</td>
                            <td className="py-1.5 px-3 text-right">{formatLKR(row.income_share_lkr)}</td>
                            <td className="py-1.5 px-3 text-right">{formatLKR(row.expense_share_lkr)}</td>
                            <td className="py-1.5 px-3 text-right">{formatLKR(row.expected_balance_lkr)}</td>
                            <td className="py-1.5 px-3 text-right">{formatLKR(row.difference_lkr)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}

            {/* Suggested Transfers */}
            {transfers.length > 0 && (
              <div className="bg-slate-50 border border-slate-200 rounded-xl p-4">
                <h4 className="text-xs font-bold text-slate-800 uppercase tracking-wider mb-2">
                  Suggested Transfers (advice only until confirmed)
                </h4>
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
                  {transfers.map((tx, idx) => (
                    <div
                      key={idx}
                      className="p-3 bg-white rounded-lg border border-slate-200 text-xs flex justify-between items-center"
                    >
                      <span className="font-semibold text-slate-900">
                        {tx.from_founder_name} <span className="text-slate-400 font-normal">pays</span> {tx.to_founder_name}
                      </span>
                      <span className="font-mono font-bold text-blue-900">{formatLKR(tx.amount_lkr)}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>

          {/* Ledger Figures */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-xs">
              <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
                <span>Liquid Cash (1010 + 1011)</span>
                <DollarSign className="w-4 h-4 text-emerald-600" />
              </div>
              <div className="mt-2 text-xl font-bold font-mono text-slate-900">{formatLKR(totalLiquidCash)}</div>
            </div>
            <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-xs">
              <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
                <span>Accounts Receivable (1020)</span>
                <TrendingUp className="w-4 h-4 text-blue-600" />
              </div>
              <div className="mt-2 text-xl font-bold font-mono text-slate-900">{formatLKR(totalAR)}</div>
            </div>
            <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-xs">
              <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
                <span>Inventory Valuation (1050 + 1060)</span>
                <Layers className="w-4 h-4 text-indigo-600" />
              </div>
              <div className="mt-2 text-xl font-bold font-mono text-slate-900">{formatLKR(totalStockValue)}</div>
            </div>
          </div>

          {/* Founder Expenses Table */}
          <div className="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden">
            <div className="p-4 border-b border-slate-200 flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900">Founder Expenses</h3>
              <span className="text-xs bg-slate-100 text-slate-700 px-2.5 py-1 rounded-md font-medium">
                {expenseClaims.length} Expenses
              </span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-slate-600 uppercase tracking-wider text-[10px] font-semibold border-b border-slate-200">
                  <tr>
                    <th className="py-2.5 px-4">Ref #</th>
                    <th className="py-2.5 px-4">Date</th>
                    <th className="py-2.5 px-4">Added By</th>
                    <th className="py-2.5 px-4">Vendor / Description</th>
                    <th className="py-2.5 px-4 text-right">Amount</th>
                    <th className="py-2.5 px-4 text-center">Status</th>
                    <th className="py-2.5 px-4">Voided By / Reason</th>
                    <th className="py-2.5 px-4 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {expenseClaims.length === 0 ? (
                    <tr>
                      <td colSpan={8} className="py-6 text-center text-slate-400">
                        No founder expenses recorded yet.
                      </td>
                    </tr>
                  ) : (
                    expenseClaims.map((claim) => (
                      <tr key={claim.id} className="hover:bg-slate-50">
                        <td className="py-2.5 px-4 font-mono font-semibold text-slate-900">{claim.expense_number}</td>
                        <td className="py-2.5 px-4 text-slate-500">{new Date(claim.purchase_date).toLocaleDateString()}</td>
                        <td className="py-2.5 px-4 font-medium text-slate-800">{claim.added_by_name || claim.founder_name}</td>
                        <td className="py-2.5 px-4 text-slate-700">
                          <span className="font-semibold">{claim.vendor}</span> — {claim.description}
                        </td>
                        <td className="py-2.5 px-4 text-right font-mono font-bold text-slate-900">{formatLKR(claim.amount)}</td>
                        <td className="py-2.5 px-4 text-center">
                          <span
                            className={`px-2 py-0.5 rounded text-[10px] font-bold border ${
                              claim.status === "POSTED" || claim.status === "APPROVED"
                                ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                                : claim.status === "VOIDED" || claim.status === "REJECTED"
                                ? "bg-rose-50 text-rose-700 border-rose-200"
                                : "bg-amber-50 text-amber-700 border-amber-200"
                            }`}
                          >
                            {claim.status}
                          </span>
                        </td>
                        <td className="py-2.5 px-4 text-slate-600">
                          {claim.status === "VOIDED" || claim.voided_by_name || claim.void_reason ? (
                            <div className="space-y-0.5">
                              {claim.voided_by_name && <span className="block font-medium text-rose-700">{claim.voided_by_name}</span>}
                              {claim.void_reason && <span className="block text-[10px] text-rose-600">{claim.void_reason}</span>}
                            </div>
                          ) : (
                            <span className="text-slate-400">—</span>
                          )}
                        </td>
                        <td className="py-2.5 px-4 text-right">
                          {(claim.status === "POSTED" || claim.status === "APPROVED") && (
                            <button
                              type="button"
                              onClick={() => handleVoidExpense(claim.id)}
                              className="px-2 py-0.5 rounded text-[10px] font-bold text-rose-700 bg-rose-50 border border-rose-200 hover:bg-rose-100 cursor-pointer"
                            >
                              Void
                            </button>
                          )}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {/* Void History */}
          <div className="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden">
            <div className="p-4 border-b border-slate-200 flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900">Void History</h3>
              <span className="text-xs bg-rose-50 text-rose-700 px-2.5 py-1 rounded-md font-medium border border-rose-200">
                {voidedExpenses.length} Voided
              </span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-slate-600 uppercase tracking-wider text-[10px] font-semibold border-b border-slate-200">
                  <tr>
                    <th className="py-2.5 px-4">Ref #</th>
                    <th className="py-2.5 px-4">Added By</th>
                    <th className="py-2.5 px-4">Voided By</th>
                    <th className="py-2.5 px-4">Reason</th>
                    <th className="py-2.5 px-4 text-right">Amount</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {voidedExpenses.length === 0 ? (
                    <tr>
                      <td colSpan={5} className="py-6 text-center text-slate-400">
                        No voided expenses yet.
                      </td>
                    </tr>
                  ) : (
                    voidedExpenses.map((claim) => (
                      <tr key={claim.id}>
                        <td className="py-2.5 px-4 font-mono font-semibold text-slate-900">{claim.expense_number}</td>
                        <td className="py-2.5 px-4 text-slate-700">{claim.added_by_name || claim.founder_name}</td>
                        <td className="py-2.5 px-4 font-medium text-rose-700">{claim.voided_by_name || "—"}</td>
                        <td className="py-2.5 px-4 text-slate-600">{claim.void_reason || "—"}</td>
                        <td className="py-2.5 px-4 text-right font-mono text-slate-700 line-through">{formatLKR(claim.amount)}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {/* General Journal Audit Table */}
          <div className="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden">
            <div className="p-4 border-b border-slate-200 flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900 flex items-center space-x-2">
                <Receipt className="w-4 h-4 text-blue-600" />
                <span>General Journal</span>
              </h3>
              <span className="text-xs text-slate-500">{journalEntries.length} recent entries</span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-slate-600 uppercase tracking-wider text-[10px] font-semibold border-b border-slate-200">
                  <tr>
                    <th className="py-2.5 px-4">Entry #</th>
                    <th className="py-2.5 px-4">Date</th>
                    <th className="py-2.5 px-4">Description</th>
                    <th className="py-2.5 px-4 text-center">Status</th>
                    <th className="py-2.5 px-4 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {journalEntries.length === 0 ? (
                    <tr>
                      <td colSpan={5} className="py-6 text-center text-slate-400">
                        No journal entries posted yet.
                      </td>
                    </tr>
                  ) : (
                    journalEntries.map((entry) => (
                      <tr key={entry.id} className="hover:bg-slate-50">
                        <td className="py-2.5 px-4 font-mono font-semibold text-slate-900">{entry.entry_number}</td>
                        <td className="py-2.5 px-4 text-slate-500">{entry.entry_date}</td>
                        <td className="py-2.5 px-4 text-slate-700">{entry.description}</td>
                        <td className="py-2.5 px-4 text-center">
                          <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-slate-100 text-slate-700 border border-slate-200">
                            {entry.status}
                          </span>
                        </td>
                        <td className="py-2.5 px-4 text-right">
                          {entry.status === "POSTED" && (
                            <button
                              type="button"
                              onClick={() => handleReverseEntry(entry.id, entry.entry_number)}
                              className="px-2 py-0.5 rounded text-[10px] font-bold text-slate-600 bg-slate-100 hover:bg-slate-200 cursor-pointer"
                            >
                              Reverse
                            </button>
                          )}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </main>
      </div>

      <AddExpenseModal
        isOpen={isExpenseModalOpen}
        onClose={() => setIsExpenseModalOpen(false)}
        accounts={accounts}
        founders={founders}
        currentFounderId={currentFounderId}
        onAccountsLoaded={(loaded) =>
          setAccounts(
            loaded.map((a) => ({
              ...a,
              classification: "EXPENSE",
              current_balance: "0.00",
            }))
          )
        }
        onSuccess={async (msg) => {
          setFeedbackMessage({ type: "success", text: msg });
          await fetchData();
        }}
        onError={(msg) => setFeedbackMessage({ type: "error", text: msg })}
        onUnauthorized={handleUnauthorized}
      />
    </div>
  );
}
