"use client";

import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import { Sidebar } from "@/components/layout/sidebar";
import { Header } from "@/components/layout/header";
import { formatLKR } from "@/lib/utils";
import { getStoredUser, getStoredToken, clearAuthSession, isFounder } from "@/lib/auth";
import Link from "next/link";
import {
  DollarSign,
  TrendingUp,
  Receipt,
  Layers,
  CheckCircle2,
  AlertCircle,
  X,
  Plus,
  RefreshCw,
  ShieldAlert,
  Calendar,
  ArrowRightLeft,
  Send,
  UserCheck,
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
  total_contributed_lkr: string;
  personal_expenses_paid_lkr: string;
  customer_payments_received_lkr?: string;
  withdrawals_lkr: string;
  reimbursements_received_lkr: string;
  settlements_paid_lkr?: string;
  settlements_received_lkr?: string;
  amounts_owed_to_others_lkr?: string;
  amounts_owed_by_others_lkr?: string;
  total_net_invested_lkr: string;
  fair_share_lkr: string;
  net_balance_lkr: string;
  current_net_position_lkr?: string;
  status: "TO_RECEIVE" | "TO_PAY" | "SETTLED";
  status_label: string;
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
  confirmed_at?: string;
  created_at: string;
}

interface FounderFinancialOverview {
  total_pool_invested_lkr?: string;
  total_group_expenditure_lkr?: string;
  fair_share_per_founder_lkr?: string;
  per_founder_fair_share_lkr?: string;
  positions: FounderSettlementPosition[];
  simplified_settlement_transfers?: SettlementTransfer[];
  transfers?: SettlementTransfer[];
  settlements_history?: FounderSettlementRecord[];
  use_shared_events?: boolean;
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

interface IncomeExpenseBreakdown {
  category: string;
  amount_lkr: string;
}

interface IncomeExpensesSummary {
  period: string;
  start_date: string;
  end_date: string;
  total_income_lkr: string;
  total_expenses_lkr: string;
  net_amount_lkr: string;
  income_breakdown: IncomeExpenseBreakdown[];
  expense_breakdown: IncomeExpenseBreakdown[];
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
  added_by_id?: string;
  added_by_name?: string;
  voided_at?: string;
  voided_by_id?: string;
  voided_by_name?: string;
  void_reason?: string;
}

export default function DashboardPage() {
  const router = useRouter();
  const [currentPartner, setCurrentPartner] = useState("Janitha");
  const [isExpenseModalOpen, setIsExpenseModalOpen] = useState(false);
  const [founders, setFounders] = useState<FounderSummary[]>([]);
  const [currentFounderId, setCurrentFounderId] = useState<string>("");
  const [expenseClaims, setExpenseClaims] = useState<ExpenseClaim[]>([]);
  const [settlementOverview, setSettlementOverview] = useState<FounderFinancialOverview | null>(null);
  const [reconciliation, setReconciliation] = useState<ReconciliationStatus | null>(null);
  const [showReconciliationDetails, setShowReconciliationDetails] = useState(false);
  const [mySettlement, setMySettlement] = useState<FounderSettlementPosition | null>(null);
  const [accounts, setAccounts] = useState<AccountItem[]>([]);
  const [journalEntries, setJournalEntries] = useState<JournalEntry[]>([]);
  const [incomeExpenses, setIncomeExpenses] = useState<IncomeExpensesSummary | null>(null);
  const [incomePeriod, setIncomePeriod] = useState<"daily" | "weekly" | "monthly" | "custom">("monthly");
  const [customStart, setCustomStart] = useState<string>("");
  const [customEnd, setCustomEnd] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [accessDenied, setAccessDenied] = useState(false);
  const [feedbackMessage, setFeedbackMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);

  // Settlement Recording Modal State
  const [isRecordSettlementModalOpen, setIsRecordSettlementModalOpen] = useState(false);
  const [settlementFromId, setSettlementFromId] = useState<string>("");
  const [settlementToId, setSettlementToId] = useState<string>("");
  const [settlementAmount, setSettlementAmount] = useState<string>("");
  const [settlementDescription, setSettlementDescription] = useState<string>("");
  const [recordingSettlement, setRecordingSettlement] = useState(false);

  // Form State for Quick Expense
  const [expenseType, setExpenseType] = useState<"company" | "partner">("company");
  const [directPayerFounderId, setDirectPayerFounderId] = useState<string>("");
  const [selectedPartnerName, setSelectedPartnerName] = useState("Janitha");
  const [vendor, setVendor] = useState("");
  const [amount, setAmount] = useState("");
  const [description, setDescription] = useState("");
  const [selectedExpenseAccount, setSelectedExpenseAccount] = useState("6010"); // Rent & Utilities
  const [selectedPaymentAccount, setSelectedPaymentAccount] = useState("1011"); // Legacy/unused

  // Fetch initial data
  const fetchData = async () => {
    try {
      setLoading(true);

      const user = getStoredUser();
      const token = getStoredToken();

      if (!token || !user) {
        router.push("/login?redirect=/admin");
        return;
      }

      if (!isFounder(user)) {
        setAccessDenied(true);
        setLoading(false);
        return;
      }

      const headers = { Authorization: `Bearer ${token}` };

      // 1. Fetch Founders
      const foundersRes = await fetch("/api/v1/founders", { headers });
      if (foundersRes.status === 401) {
        clearAuthSession();
        router.push("/login?redirect=/admin");
        return;
      }
      if (foundersRes.ok) {
        const fData: FounderSummary[] = await foundersRes.json();
        setFounders(fData);
        const me = fData.find((f) => f.user_id === user.id);
        if (me) {
          setCurrentFounderId(me.id);
          setDirectPayerFounderId((prev) => prev || me.id);
        } else if (fData.length > 0) {
          setDirectPayerFounderId((prev) => prev || fData[0].id);
        }
        if (fData.length >= 2) {
          setSettlementFromId((prev) => prev || (me ? me.id : fData[0].id));
          setSettlementToId((prev) => prev || (fData.find((f) => f.id !== (me?.id || fData[0].id))?.id || fData[1].id));
        }
      }

      // 1b. Fetch Founder Expense Claims
      const claimsRes = await fetch("/api/v1/founders/expenses", { headers });
      if (claimsRes.ok) {
        setExpenseClaims(await claimsRes.json());
      }

      // 2. Fetch Accounts
      const accountsRes = await fetch("/api/v1/accounting/accounts", { headers });
      if (accountsRes.status === 401) {
        clearAuthSession();
        router.push("/login?redirect=/admin");
        return;
      }
      if (accountsRes.ok) {
        const aData = await accountsRes.json();
        setAccounts(aData);
      } else {
        setFeedbackMessage({
          type: "error",
          text: `Failed to load Chart of Accounts (HTTP ${accountsRes.status}). Please refresh or sign in again.`,
        });
      }

      // 3. Fetch Journal Entries
      const journalRes = await fetch("/api/v1/accounting/journal?limit=20", { headers });
      if (journalRes.ok) {
        const jData = await journalRes.json();
        setJournalEntries(jData);
      }

      // 4. Fetch Founder Financial Positions & Settlements Overview
      const settlementsRes = await fetch("/api/v1/founders/settlements", { headers });
      if (settlementsRes.ok) {
        const sData: FounderFinancialOverview = await settlementsRes.json();
        setSettlementOverview(sData);
      }

      // 5. Fetch Personal Settlement Position
      const myRes = await fetch("/api/v1/founders/my-settlement", { headers });
      if (myRes.ok) {
        const myData: FounderSettlementPosition = await myRes.json();
        setMySettlement(myData);
      }

      // 6. Fetch Periodic Income and Expenses
      fetchIncomeExpenses(incomePeriod);

      // 7. Fetch Section 6 Reconciliation Check
      const reconRes = await fetch("/api/v1/accounting/reconciliation", { headers });
      if (reconRes.ok) {
        setReconciliation(await reconRes.json());
      }
    } catch (err) {
      console.error("Failed to fetch dashboard data:", err);
    } finally {
      setLoading(false);
    }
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
      console.error("Failed to fetch income expenses summary:", err);
    }
  };

  const handlePeriodChange = (newPeriod: "daily" | "weekly" | "monthly" | "custom") => {
    setIncomePeriod(newPeriod);
    fetchIncomeExpenses(newPeriod, customStart, customEnd);
  };

  const handleConfirmSettlement = async (settlementId: string) => {
    try {
      const token = getStoredToken();
      const res = await fetch(`/api/v1/founders/settlements/${settlementId}/confirm`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to confirm settlement");
      }
      setFeedbackMessage({ type: "success", text: "Settlement confirmed and transfer posted!" });
      fetchData();
    } catch (err: any) {
      setFeedbackMessage({ type: "error", text: err.message || "Could not confirm settlement." });
    }
  };

  const handleRejectSettlement = async (settlementId: string) => {
    const reason = prompt("Reason for rejecting this settlement:");
    if (!reason || reason.trim().length < 2) return;
    try {
      const token = getStoredToken();
      const res = await fetch(`/api/v1/founders/settlements/${settlementId}/reject`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ reason: reason.trim() }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to reject settlement");
      }
      setFeedbackMessage({ type: "success", text: "Settlement rejected." });
      fetchData();
    } catch (err: any) {
      setFeedbackMessage({ type: "error", text: err.message || "Could not reject settlement." });
    }
  };

  const handleVoidClaim = async (claimId: string) => {
    const reason = prompt("Reason for voiding this expense (required):");
    if (reason === null) return;
    if (reason.trim().length < 2) {
      setFeedbackMessage({ type: "error", text: "A reason (at least 2 characters) is required to void an expense." });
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
      fetchData();
    } catch (err: any) {
      setFeedbackMessage({ type: "error", text: err.message || "Could not void expense." });
    }
  };

  const handleRecordSettlementSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!settlementFromId || !settlementToId || !settlementAmount) return;
    if (settlementFromId === settlementToId) {
      alert("From and To founders must be different.");
      return;
    }
    setRecordingSettlement(true);
    try {
      const token = getStoredToken();
      const res = await fetch("/api/v1/founders/settlements", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          from_founder_id: settlementFromId,
          to_founder_id: settlementToId,
          amount_lkr: settlementAmount.trim(),
          description: settlementDescription.trim() || "Founder-to-founder equalization settlement",
        }),
      });
      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || "Failed to record settlement");
      }
      setIsRecordSettlementModalOpen(false);
      setSettlementAmount("");
      setSettlementDescription("");
      setFeedbackMessage({ type: "success", text: "Settlement proposed (PENDING). The recipient must confirm it to post the transfer." });
      fetchData();
    } catch (err: any) {
      alert("Error: " + err.message);
    } finally {
      setRecordingSettlement(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, [selectedPartnerName]);

  // Handle Quick Expense Submission
  const handleRecordExpense = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setFeedbackMessage(null);

    try {
      const token = getStoredToken();
      if (!token) {
        clearAuthSession();
        router.push("/login?redirect=/admin");
        return;
      }
      const headers = {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      };

      let activeAccounts = accounts;
      if (activeAccounts.length === 0) {
        const accountsRes = await fetch("/api/v1/accounting/accounts", {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (accountsRes.status === 401) {
          clearAuthSession();
          router.push("/login?redirect=/admin");
          throw new Error("Your session has expired. Please sign in again.");
        }
        if (!accountsRes.ok) {
          throw new Error(`Could not load Chart of Accounts (HTTP ${accountsRes.status}).`);
        }
        activeAccounts = await accountsRes.json();
        setAccounts(activeAccounts);
      }

      const expenseAcc = activeAccounts.find((a) => a.code === selectedExpenseAccount);

      if (!expenseAcc) {
        throw new Error(
          `Selected expense account (${selectedExpenseAccount}) could not be verified in the Chart of Accounts.`
        );
      }

      if (expenseType === "company") {
        if (!directPayerFounderId) {
          throw new Error("Please select which founder paid this direct expense.");
        }
        // Direct Company Expense (D8: posts immediately with required payer)
        const res = await fetch("/api/v1/accounting/expenses/quick", {
          method: "POST",
          headers,
          body: JSON.stringify({
            expense_account_id: expenseAcc.id,
            paid_by_founder_id: directPayerFounderId,
            amount: amount.trim(),
            vendor,
            description,
            receipt_reference: "Direct-Receipt",
          }),
        });

        if (!res.ok) {
          const errData = await res.json();
          throw new Error(errData.detail || "Failed to record expense");
        }

        setFeedbackMessage({
          type: "success",
          text: `Successfully recorded LKR ${parseFloat(amount).toLocaleString()} direct expense to ${vendor}!`,
        });
      } else {
        // Partner Personal Out-of-Pocket Expense (posts immediately to shared events)
        const res = await fetch("/api/v1/founders/expenses", {
          method: "POST",
          headers,
          body: JSON.stringify({
            vendor,
            category_account_id: expenseAcc.id,
            amount: amount.trim(),
            description,
          }),
        });

        if (!res.ok) {
          const errData = await res.json();
          throw new Error(errData.detail || "Failed to record partner expense");
        }

        setFeedbackMessage({
          type: "success",
          text: `Expense of LKR ${parseFloat(amount).toLocaleString()} recorded and posted to shared events immediately.`,
        });
      }

      // Reset Form & Refresh
      setVendor("");
      setAmount("");
      setDescription("");
      setIsExpenseModalOpen(false);
      await fetchData();
    } catch (err: any) {
      setFeedbackMessage({ type: "error", text: err.message || "An error occurred." });
    } finally {
      setSubmitting(false);
    }
  };

  // Reversal handler
  const handleReverseEntry = async (entryId: string, entryNumber: string) => {
    if (!confirm(`Are you sure you want to create an audited compensatory reversal for ${entryNumber}?`)) {
      return;
    }

    try {
      const token = getStoredToken();
      const res = await fetch(`/api/v1/accounting/journal/${entryId}/reverse`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ reason: "Audited manual reversal request from dashboard" }),
      });

      if (!res.ok) {
        const err = await res.json();
        alert(`Failed to reverse: ${err.detail || "Error"}`);
        return;
      }

      setFeedbackMessage({
        type: "success",
        text: `Successfully posted compensatory reversal for ${entryNumber}!`,
      });
      await fetchData();
    } catch (err) {
      alert("Failed to reverse entry");
    }
  };

  // Calculate high-level financial metrics from Chart of Accounts
  const bankAcc = accounts.find((a) => a.code === "1011");
  const cashAcc = accounts.find((a) => a.code === "1010");
  const arAcc = accounts.find((a) => a.code === "1020");
  const filamentStockAcc = accounts.find((a) => a.code === "1050");
  const electronicsStockAcc = accounts.find((a) => a.code === "1060");

  const totalLiquidCash =
    (parseFloat(bankAcc?.current_balance || "0") + parseFloat(cashAcc?.current_balance || "0")).toFixed(2);
  const totalStockValue =
    (parseFloat(filamentStockAcc?.current_balance || "0") + parseFloat(electronicsStockAcc?.current_balance || "0")).toFixed(2);
  const totalAR = parseFloat(arAcc?.current_balance || "0").toFixed(2);

  if (accessDenied) {
    return (
      <div className="min-h-screen bg-slate-900 flex items-center justify-center p-4">
        <div className="max-w-md w-full bg-slate-800 border border-slate-700 rounded-xl p-8 text-center text-white shadow-2xl">
          <div className="w-16 h-16 bg-red-500/20 text-red-400 rounded-full flex items-center justify-center mx-auto mb-4">
            <ShieldAlert className="w-8 h-8" />
          </div>
          <h2 className="text-2xl font-bold mb-2">Founder Access Restricted</h2>
          <p className="text-slate-400 text-sm mb-6">
            The Executive Management System is reserved exclusively for VisionCraft Co-Founders and Administrators.
          </p>
          <div className="flex flex-col gap-3">
            <Link
              href="/portal"
              className="w-full py-2.5 px-4 bg-blue-600 hover:bg-blue-500 text-white font-medium rounded-lg text-sm transition"
            >
              Go to Customer Portal
            </Link>
            <Link
              href="/"
              className="w-full py-2.5 px-4 bg-slate-700 hover:bg-slate-600 text-slate-200 font-medium rounded-lg text-sm transition"
            >
              Return to Homepage
            </Link>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen bg-slate-50">
      {/* Sidebar */}
      <Sidebar onOpenQuickExpense={() => setIsExpenseModalOpen(true)} />

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0">
        <Header
          currentPartner={currentPartner}
          onPartnerChange={(name) => {
            setCurrentPartner(name);
            setSelectedPartnerName(name);
          }}
        />

        <main className="p-6 space-y-6 max-w-7xl mx-auto w-full">
          {/* Top Welcome & Feedback Banner */}
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
            <div>
              <h1 className="text-2xl font-bold tracking-tight text-slate-900">
                VisionCraft Operations & Financial Overview
              </h1>
              <p className="text-xs text-slate-500 mt-1">
                VisionCraft • FDM 3D Printing • PCB Assembly • Engineering Services • Currency: Sri Lankan Rupees (LKR)
              </p>
            </div>
            <div className="flex items-center space-x-3">
              <button
                onClick={fetchData}
                className="flex items-center space-x-1.5 px-3 py-1.5 text-xs font-medium text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50 shadow-sm"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                <span>Refresh Ledger</span>
              </button>
              <button
                onClick={() => setIsExpenseModalOpen(true)}
                className="flex items-center space-x-1.5 px-3 py-1.5 text-xs font-semibold text-white bg-blue-600 rounded-md hover:bg-blue-500 shadow-sm"
              >
                <Plus className="w-3.5 h-3.5" />
                <span>Record Expense As You Go</span>
              </button>
            </div>
          </div>

          {feedbackMessage && (
            <div
              className={`p-3.5 rounded-lg text-xs font-medium flex items-center space-x-2 ${
                feedbackMessage.type === "success"
                  ? "bg-emerald-50 text-emerald-800 border border-emerald-200"
                  : "bg-rose-50 text-rose-800 border border-rose-200"
              }`}
            >
              {feedbackMessage.type === "success" ? (
                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
              ) : (
                <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />
              )}
              <span>{feedbackMessage.text}</span>
            </div>
          )}

          {/* ========================================================================= */}
          {/* PERIODIC BUSINESS INCOME & EXPENSES SUMMARY (NO DOUBLE COUNTING) */}
          {/* ========================================================================= */}
          <div className="bg-white rounded-2xl p-5 border border-slate-200 shadow-sm space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 border-b border-slate-100 pb-3">
              <div>
                <h2 className="text-sm font-bold uppercase tracking-wider text-slate-800 flex items-center space-x-2">
                  <Calendar className="w-4 h-4 text-blue-600" />
                  <span>Business Income & Expenses Summary</span>
                </h2>
                <p className="text-xs text-slate-500 mt-0.5">
                  Realized customer collections and operating expenses for the selected period
                </p>
              </div>

              {/* Period Selector Buttons */}
              <div className="flex flex-wrap items-center gap-1.5 bg-slate-100 p-1 rounded-xl text-xs font-semibold">
                {(["daily", "weekly", "monthly", "custom"] as const).map((p) => (
                  <button
                    key={p}
                    type="button"
                    onClick={() => handlePeriodChange(p)}
                    className={`px-3 py-1 rounded-lg capitalize transition-all cursor-pointer ${
                      incomePeriod === p
                        ? "bg-white text-blue-700 shadow-xs font-bold"
                        : "text-slate-600 hover:text-slate-900"
                    }`}
                  >
                    {p}
                  </button>
                ))}
              </div>
            </div>

            {/* Custom Date Range Inputs */}
            {incomePeriod === "custom" && (
              <div className="flex flex-wrap items-center gap-3 p-3 bg-slate-50 rounded-xl text-xs">
                <div className="flex items-center space-x-1.5">
                  <span className="text-slate-600 font-medium">Start:</span>
                  <input
                    type="date"
                    value={customStart}
                    onChange={(e) => setCustomStart(e.target.value)}
                    className="px-2.5 py-1 border border-slate-300 rounded-md bg-white font-mono text-xs"
                  />
                </div>
                <div className="flex items-center space-x-1.5">
                  <span className="text-slate-600 font-medium">End:</span>
                  <input
                    type="date"
                    value={customEnd}
                    onChange={(e) => setCustomEnd(e.target.value)}
                    className="px-2.5 py-1 border border-slate-300 rounded-md bg-white font-mono text-xs"
                  />
                </div>
                <button
                  type="button"
                  onClick={() => fetchIncomeExpenses("custom", customStart, customEnd)}
                  className="px-3 py-1 bg-blue-600 text-white rounded-md font-bold hover:bg-blue-500 transition cursor-pointer"
                >
                  Apply Filter
                </button>
              </div>
            )}

            {/* Period Financial Metrics */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div className="p-4 rounded-xl bg-emerald-50/70 border border-emerald-200">
                <span className="text-[11px] font-bold text-emerald-800 uppercase tracking-wider block">
                  Total Customer Income
                </span>
                <span className="text-xl sm:text-2xl font-black font-mono text-emerald-950 block mt-1">
                  {formatLKR(incomeExpenses?.total_income_lkr || "0.00")}
                </span>
                <span className="text-[10px] text-emerald-700 mt-1 block">
                  Realized customer payment receipts (no double counting)
                </span>
              </div>

              <div className="p-4 rounded-xl bg-rose-50/70 border border-rose-200">
                <span className="text-[11px] font-bold text-rose-800 uppercase tracking-wider block">
                  Total Operating Expenses
                </span>
                <span className="text-xl sm:text-2xl font-black font-mono text-rose-950 block mt-1">
                  {formatLKR(incomeExpenses?.total_expenses_lkr || "0.00")}
                </span>
                <span className="text-[10px] text-rose-700 mt-1 block">
                  Partner out-of-pocket expenses + direct expenses
                </span>
              </div>

              <div className="p-4 rounded-xl bg-blue-50/70 border border-blue-200">
                <span className="text-[11px] font-bold text-blue-800 uppercase tracking-wider block">
                  Net Period Amount
                </span>
                <span className={`text-xl sm:text-2xl font-black font-mono block mt-1 ${
                  parseFloat(incomeExpenses?.net_amount_lkr || "0") >= 0 ? "text-emerald-800" : "text-rose-800"
                }`}>
                  {formatLKR(incomeExpenses?.net_amount_lkr || "0.00")}
                </span>
                <span className="text-[10px] text-blue-700 mt-1 block">
                  Net operating cash surplus / deficit
                </span>
              </div>
            </div>

            <p className="text-[11px] text-slate-500 italic">
              * Note: Founder-to-founder equalization settlements are transfers between founders, not business income or expenses.
            </p>
          </div>

          {/* ========================================================================= */}
          {/* PERSONAL FINANCIAL POSITION FOR CURRENT FOUNDER */}
          {/* ========================================================================= */}
          {mySettlement && (
            <div className={`rounded-2xl p-5 border shadow-sm transition-all ${
              mySettlement.status === "TO_RECEIVE"
                ? "bg-gradient-to-br from-emerald-500/10 via-emerald-500/5 to-transparent border-emerald-500/30 text-emerald-950"
                : mySettlement.status === "TO_PAY"
                ? "bg-gradient-to-br from-amber-500/10 via-amber-500/5 to-transparent border-amber-500/30 text-amber-950"
                : "bg-slate-100 border-slate-300 text-slate-800"
            }`}>
              <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                <div className="flex items-center space-x-3">
                  <div className={`p-2.5 rounded-xl text-white ${
                    mySettlement.status === "TO_RECEIVE"
                      ? "bg-emerald-600 shadow-md shadow-emerald-600/30"
                      : mySettlement.status === "TO_PAY"
                      ? "bg-amber-600 shadow-md shadow-amber-600/30"
                      : "bg-slate-600"
                  }`}>
                    <DollarSign className="w-6 h-6" />
                  </div>
                  <div>
                    <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500 block">
                      Your Personal Financial Standing ({mySettlement.display_name})
                    </span>
                    <h3 className="text-xl sm:text-2xl font-black tracking-tight">
                      {mySettlement.status === "TO_RECEIVE" && (
                        <span className="text-emerald-700">To receive {formatLKR(mySettlement.amount_to_receive_lkr)}</span>
                      )}
                      {mySettlement.status === "TO_PAY" && (
                        <span className="text-amber-700">To pay {formatLKR(mySettlement.amount_to_pay_lkr)}</span>
                      )}
                      {mySettlement.status === "SETTLED" && (
                        <span className="text-slate-700">Settled Up (0.00 LKR)</span>
                      )}
                    </h3>
                  </div>
                </div>

                <div className="text-xs font-medium text-slate-600 bg-white/80 backdrop-blur-xs px-3.5 py-2 rounded-xl border border-slate-200">
                  <span>Equal Equity Share: <strong>{mySettlement.ownership_percentage}%</strong></span>
                  {parseFloat(mySettlement.pending_claims_total_lkr || "0") > 0 && (
                    <>
                      <span className="mx-2">•</span>
                      <span>Legacy Pending: <strong>{formatLKR(mySettlement.pending_claims_total_lkr || "0.00")}</strong></span>
                    </>
                  )}
                </div>
              </div>

              {/* Personal Breakdown Metrics (Shared Events Model) */}
              <div className="mt-4 grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2.5 text-xs">
                <div className="bg-white/90 p-3 rounded-xl border border-slate-200 shadow-2xs">
                  <span className="text-[10px] text-slate-500 block font-medium">Expenses Paid</span>
                  <span className="font-bold text-slate-900 font-mono text-xs">
                    {formatLKR(mySettlement.expenses_paid_lkr ?? mySettlement.personal_expenses_paid_lkr)}
                  </span>
                </div>
                <div className="bg-white/90 p-3 rounded-xl border border-slate-200 shadow-2xs">
                  <span className="text-[10px] text-slate-500 block font-medium">Expense Share</span>
                  <span className="font-bold text-rose-700 font-mono text-xs">
                    {formatLKR(mySettlement.expense_share_lkr || "0.00")}
                  </span>
                </div>
                <div className="bg-white/90 p-3 rounded-xl border border-slate-200 shadow-2xs">
                  <span className="text-[10px] text-slate-500 block font-medium">Income Collected</span>
                  <span className="font-bold text-blue-900 font-mono text-xs">
                    {formatLKR(mySettlement.income_collected_lkr ?? mySettlement.customer_payments_received_lkr ?? "0.00")}
                  </span>
                </div>
                <div className="bg-white/90 p-3 rounded-xl border border-slate-200 shadow-2xs">
                  <span className="text-[10px] text-slate-500 block font-medium">Income Share</span>
                  <span className="font-bold text-emerald-700 font-mono text-xs">
                    {formatLKR(mySettlement.income_share_lkr || "0.00")}
                  </span>
                </div>
                <div className="bg-white/90 p-3 rounded-xl border border-slate-200 shadow-2xs">
                  <span className="text-[10px] text-slate-500 block font-medium">Transfers Sent</span>
                  <span className="font-bold text-emerald-700 font-mono text-xs">
                    {formatLKR(mySettlement.transfers_sent_lkr ?? mySettlement.settlements_paid_lkr ?? "0.00")}
                  </span>
                </div>
                <div className="bg-white/90 p-3 rounded-xl border border-slate-200 shadow-2xs">
                  <span className="text-[10px] text-slate-500 block font-medium">Transfers Received</span>
                  <span className="font-bold text-slate-700 font-mono text-xs">
                    {formatLKR(mySettlement.transfers_received_lkr ?? mySettlement.settlements_received_lkr ?? "0.00")}
                  </span>
                </div>
                <div className="bg-white/90 p-3 rounded-xl border border-slate-200 shadow-2xs">
                  <span className="text-[10px] text-slate-500 block font-medium">Net Balance</span>
                  <span className={`font-black font-mono text-xs ${
                    parseFloat(mySettlement.current_net_position_lkr || mySettlement.net_balance_lkr) >= 0 ? "text-emerald-700" : "text-amber-700"
                  }`}>
                    {parseFloat(mySettlement.current_net_position_lkr || mySettlement.net_balance_lkr) >= 0 ? "+" : ""}
                    {formatLKR(mySettlement.current_net_position_lkr || mySettlement.net_balance_lkr)}
                  </span>
                </div>
              </div>
            </div>
          )}

          {/* ========================================================================= */}
          {/* THE 4 CO-FOUNDERS FINANCIAL POSITIONS & SETTLEMENTS */}
          {/* ========================================================================= */}
          <div id="settlements" className="space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
              <div>
                <h2 className="text-sm font-bold uppercase tracking-wider text-slate-800 flex items-center space-x-2">
                  <DollarSign className="w-4 h-4 text-blue-600" />
                  <span>Co-Founder Financial Positions & Mutual Settlements</span>
                </h2>
                <p className="text-xs text-slate-500 mt-0.5">
                  Equal Equity (25% each) • Clear breakdown of contributions, expenses, and inter-founder balances
                </p>
              </div>

              <div className="flex items-center space-x-2">
                <button
                  type="button"
                  onClick={() => setIsRecordSettlementModalOpen(true)}
                  className="flex items-center space-x-1.5 px-3 py-1.5 bg-blue-600 hover:bg-blue-500 text-white rounded-lg text-xs font-bold shadow-xs cursor-pointer"
                >
                  <ArrowRightLeft className="w-3.5 h-3.5" />
                  <span>Record Founder Settlement</span>
                </button>
              </div>
            </div>

            {/* 4 Founder Financial Cards */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              {(settlementOverview?.positions || []).map((pos) => {
                const isToReceive = pos.status === "TO_RECEIVE";
                const isToPay = pos.status === "TO_PAY";

                return (
                  <div
                    key={pos.founder_id}
                    className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm hover:border-slate-300 transition-all flex flex-col justify-between"
                  >
                    <div>
                      {/* Founder Header */}
                      <div className="flex items-center justify-between pb-2 border-b border-slate-100">
                        <span className="font-bold text-sm text-slate-900">
                          {pos.display_name}
                        </span>
                        <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 border border-slate-200">
                          {pos.ownership_percentage}% Equity
                        </span>
                      </div>

                      {/* Status Indicator */}
                      <div className="my-3">
                        {isToReceive && (
                          <div className="px-2.5 py-2 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-bold flex items-center justify-between">
                            <span>To receive</span>
                            <span className="font-mono text-sm">{formatLKR(pos.amount_to_receive_lkr)}</span>
                          </div>
                        )}
                        {isToPay && (
                          <div className="px-2.5 py-2 rounded-lg bg-amber-50 border border-amber-200 text-amber-800 text-xs font-bold flex items-center justify-between">
                            <span>To pay</span>
                            <span className="font-mono text-sm">{formatLKR(pos.amount_to_pay_lkr)}</span>
                          </div>
                        )}
                        {!isToReceive && !isToPay && (
                          <div className="px-2.5 py-2 rounded-lg bg-slate-50 border border-slate-200 text-slate-600 text-xs font-bold text-center">
                            Settled Up (0.00 LKR)
                          </div>
                        )}
                      </div>

                      {/* Detailed Shared-Events Line Items */}
                      <div className="space-y-1.5 text-xs text-slate-600 pt-1">
                        <div className="flex justify-between items-center">
                          <span>Expenses Paid:</span>
                          <span className="font-medium text-slate-800 font-mono">
                            {formatLKR(pos.expenses_paid_lkr ?? pos.personal_expenses_paid_lkr)}
                          </span>
                        </div>
                        <div className="flex justify-between items-center">
                          <span>Expense Share:</span>
                          <span className="font-medium text-rose-700 font-mono">
                            {formatLKR(pos.expense_share_lkr || "0.00")}
                          </span>
                        </div>
                        <div className="flex justify-between items-center text-slate-600">
                          <span>Income Collected:</span>
                          <span className="font-mono font-medium text-blue-900">
                            {formatLKR(pos.income_collected_lkr ?? pos.customer_payments_received_lkr ?? "0.00")}
                          </span>
                        </div>
                        <div className="flex justify-between items-center text-slate-600">
                          <span>Income Share:</span>
                          <span className="font-mono font-medium text-emerald-700">
                            {formatLKR(pos.income_share_lkr || "0.00")}
                          </span>
                        </div>
                        <div className="flex justify-between items-center text-slate-500">
                          <span>Transfers Sent:</span>
                          <span className="font-mono">
                            {formatLKR(pos.transfers_sent_lkr ?? pos.settlements_paid_lkr ?? "0.00")}
                          </span>
                        </div>
                        <div className="flex justify-between items-center text-slate-500">
                          <span>Transfers Received:</span>
                          <span className="font-mono">
                            {formatLKR(pos.transfers_received_lkr ?? pos.settlements_received_lkr ?? "0.00")}
                          </span>
                        </div>
                        {parseFloat(pos.pending_claims_total_lkr || "0") > 0 && (
                          <div className="flex justify-between items-center text-amber-700">
                            <span>Legacy Pending:</span>
                            <span className="font-mono">
                              {formatLKR(pos.pending_claims_total_lkr || "0.00")}
                            </span>
                          </div>
                        )}
                      </div>
                    </div>

                    {/* Net Position Footer */}
                    <div className="mt-4 pt-2.5 border-t border-slate-100 flex justify-between items-center text-xs">
                      <span className="font-semibold text-slate-700">Net Position:</span>
                      <span className={`font-mono font-bold ${
                        parseFloat(pos.current_net_position_lkr || pos.net_balance_lkr) >= 0 ? "text-emerald-700" : "text-amber-700"
                      }`}>
                        {parseFloat(pos.current_net_position_lkr || pos.net_balance_lkr) >= 0 ? "+" : ""}
                        {formatLKR(pos.current_net_position_lkr || pos.net_balance_lkr)}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Reconciliation Check Strip (Section 6 Invariant) */}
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
                        {reconciliation.founders.map((row) => {
                          const hasDiff = parseFloat(row.difference_lkr) !== 0;
                          return (
                            <tr key={row.founder_id} className={hasDiff ? "bg-rose-50 text-rose-900 font-bold" : ""}>
                              <td className="py-1.5 px-3 font-sans font-semibold">{row.display_name}</td>
                              <td className="py-1.5 px-3 text-right">{formatLKR(row.shared_balance_lkr)}</td>
                              <td className="py-1.5 px-3 text-right">{formatLKR(row.current_account_lkr)}</td>
                              <td className="py-1.5 px-3 text-right">{formatLKR(row.income_share_lkr)}</td>
                              <td className="py-1.5 px-3 text-right">{formatLKR(row.expense_share_lkr)}</td>
                              <td className="py-1.5 px-3 text-right">{formatLKR(row.expected_balance_lkr)}</td>
                              <td className="py-1.5 px-3 text-right">{formatLKR(row.difference_lkr)}</td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}

            {/* Direct Inter-Founder Settlement Transfers (Advice Only) */}
            {(() => {
              const transfers = settlementOverview?.transfers || settlementOverview?.simplified_settlement_transfers || [];
              if (transfers.length === 0) return null;

              return (
                <div className="bg-slate-50 border border-slate-200 rounded-xl p-4">
                  <h4 className="text-xs font-bold text-slate-800 uppercase tracking-wider mb-2 flex items-center space-x-1.5">
                    <CheckCircle2 className="w-3.5 h-3.5 text-blue-600" />
                    <span>Suggested Transfers (Settle Up — advice only until confirmed)</span>
                  </h4>
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
                    {transfers.map((tx, idx) => (
                      <div
                        key={idx}
                        className="p-3 bg-white rounded-lg border border-slate-200 shadow-2xs flex items-center justify-between text-xs gap-2"
                      >
                        <div>
                          <span className="font-bold text-slate-900 block">
                            {tx.from_founder_name} <span className="text-slate-400 font-normal">pays</span> {tx.to_founder_name}
                          </span>
                          <span className="font-mono font-extrabold text-blue-900">
                            {formatLKR(tx.amount_lkr)}
                          </span>
                        </div>
                        <button
                          type="button"
                          onClick={() => {
                            setSettlementFromId(tx.from_founder_id);
                            setSettlementToId(tx.to_founder_id);
                            setSettlementAmount(tx.amount_lkr);
                            setSettlementDescription(`Settle up: ${tx.from_founder_name} to ${tx.to_founder_name}`);
                            setIsRecordSettlementModalOpen(true);
                          }}
                          className="px-2.5 py-1 bg-blue-600 hover:bg-blue-500 text-white rounded-md text-[11px] font-bold cursor-pointer shrink-0"
                        >
                          Propose
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              );
            })()}

            {/* Inter-Founder Settlements History */}
            {settlementOverview?.settlements_history && settlementOverview.settlements_history.length > 0 && (
              <div className="bg-white border border-slate-200 rounded-xl p-4">
                <h4 className="text-xs font-bold text-slate-800 uppercase tracking-wider mb-2">
                  Recent Inter-Founder Settlements
                </h4>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-50 text-slate-500 text-[10px] uppercase font-bold border-b border-slate-100">
                      <tr>
                        <th className="py-2 px-3">Ref #</th>
                        <th className="py-2 px-3">From</th>
                        <th className="py-2 px-3">To</th>
                        <th className="py-2 px-3 text-right">Amount</th>
                        <th className="py-2 px-3">Date</th>
                        <th className="py-2 px-3">Description</th>
                        <th className="py-2 px-3 text-center">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {settlementOverview.settlements_history.slice(0, 10).map((sh) => (
                        <tr key={sh.id}>
                          <td className="py-2 px-3 font-mono font-semibold text-slate-900">{sh.settlement_number}</td>
                          <td className="py-2 px-3">{sh.from_founder_name}</td>
                          <td className="py-2 px-3">{sh.to_founder_name}</td>
                          <td className="py-2 px-3 text-right font-mono font-bold text-slate-900">{formatLKR(sh.amount_lkr)}</td>
                          <td className="py-2 px-3 text-slate-500">{new Date(sh.settlement_date).toLocaleDateString()}</td>
                          <td className="py-2 px-3 text-slate-600 truncate max-w-xs">{sh.description}</td>
                          <td className="py-2 px-3 text-center">
                            {sh.status === "CONFIRMED" ? (
                              <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-50 text-emerald-700 border border-emerald-200">
                                Confirmed
                              </span>
                            ) : sh.status === "REJECTED" ? (
                              <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-rose-50 text-rose-700 border border-rose-200">
                                Rejected
                              </span>
                            ) : sh.to_founder_id === currentFounderId ? (
                              <div className="inline-flex items-center space-x-1">
                                <button
                                  type="button"
                                  onClick={() => handleConfirmSettlement(sh.id)}
                                  className="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-50 text-emerald-700 border border-emerald-200 hover:bg-emerald-100 cursor-pointer"
                                >
                                  Confirm
                                </button>
                                <button
                                  type="button"
                                  onClick={() => handleRejectSettlement(sh.id)}
                                  className="px-2 py-0.5 rounded text-[10px] font-bold bg-rose-50 text-rose-700 border border-rose-200 hover:bg-rose-100 cursor-pointer"
                                >
                                  Reject
                                </button>
                              </div>
                            ) : (
                              <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-50 text-amber-700 border border-amber-200">
                                Pending ({sh.to_founder_name})
                              </span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>

          {/* Core Operational Financial Metrics */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
              <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
                <span>Available Liquid Cash (Bank + Cash)</span>
                <DollarSign className="w-4 h-4 text-emerald-600" />
              </div>
              <div className="mt-2 text-xl font-bold text-slate-900">
                {formatLKR(totalLiquidCash)}
              </div>
              <div className="text-[11px] text-slate-500 mt-1">
                Company Operating Account 1011 & Cash 1010
              </div>
            </div>

            <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
              <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
                <span>Accounts Receivable (Customer Dues)</span>
                <TrendingUp className="w-4 h-4 text-blue-600" />
              </div>
              <div className="mt-2 text-xl font-bold text-slate-900">
                {formatLKR(totalAR)}
              </div>
              <div className="text-[11px] text-slate-500 mt-1">
                Pending invoice settlements
              </div>
            </div>

            <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
              <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
                <span>Inventory Valuation (FDM Filaments + PCBs)</span>
                <Layers className="w-4 h-4 text-indigo-600" />
              </div>
              <div className="mt-2 text-xl font-bold text-slate-900">
                {formatLKR(totalStockValue)}
              </div>
              <div className="text-[11px] text-slate-500 mt-1">
                Raw materials & electronic components
              </div>
            </div>
          </div>

          {/* Founder Expenses (Posted immediately / Voidable with reason) */}
          <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
            <div className="p-4 border-b border-slate-200 flex items-center justify-between">
              <div>
                <h3 className="text-sm font-bold text-slate-900">Founder Expenses</h3>
                <p className="text-xs text-slate-500 mt-0.5">
                  Submitted expenses post immediately to shared events and count in balances right away. To undo an expense, void it with a reason. To repay a founder, use &ldquo;Record Founder Settlement&rdquo; (&ldquo;Settle up&rdquo;).
                </p>
              </div>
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
                          <span className={`px-2 py-0.5 rounded text-[10px] font-bold border ${
                            claim.status === "POSTED" || claim.status === "APPROVED"
                              ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                              : claim.status === "SUBMITTED"
                              ? "bg-amber-50 text-amber-700 border-amber-200"
                              : claim.status === "VOIDED" || claim.status === "REJECTED"
                              ? "bg-rose-50 text-rose-700 border-rose-200"
                              : "bg-slate-100 text-slate-600 border-slate-200"
                          }`}>
                            {claim.status}
                          </span>
                        </td>
                        <td className="py-2.5 px-4 text-slate-600">
                          {claim.status === "VOIDED" || claim.voided_by_name || claim.void_reason ? (
                            <div className="space-y-0.5">
                              {claim.voided_by_name && (
                                <span className="block font-medium text-rose-700">{claim.voided_by_name}</span>
                              )}
                              {claim.void_reason && (
                                <span className="block text-[10px] text-rose-600">{claim.void_reason}</span>
                              )}
                            </div>
                          ) : (
                            <span className="text-slate-400">—</span>
                          )}
                        </td>
                        <td className="py-2.5 px-4 text-right">
                          {(claim.status === "POSTED" || claim.status === "APPROVED") && (
                            <button
                              type="button"
                              onClick={() => handleVoidClaim(claim.id)}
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

          {/* General Journal Audit Table: Double-Entry Ledger */}
          <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
            <div className="p-4 border-b border-slate-200 flex items-center justify-between">
              <div>
                <h3 className="text-sm font-bold text-slate-900 flex items-center space-x-2">
                  <Receipt className="w-4 h-4 text-blue-600" />
                  <span>Real-Time General Journal (Immutable Double-Entry Ledger)</span>
                </h3>
                <p className="text-xs text-slate-500 mt-0.5">
                  All transactions enforce strict debit = credit balance and full audit trail
                </p>
              </div>
              <span className="text-xs bg-slate-100 text-slate-700 px-2.5 py-1 rounded-md font-medium">
                {journalEntries.length} Posted Entries
              </span>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-slate-600 uppercase tracking-wider text-[10px] font-semibold border-b border-slate-200">
                  <tr>
                    <th className="py-2.5 px-4">Entry #</th>
                    <th className="py-2.5 px-4">Date</th>
                    <th className="py-2.5 px-4">Description</th>
                    <th className="py-2.5 px-4">Account Breakdown (Debit / Credit)</th>
                    <th className="py-2.5 px-4">Status</th>
                    <th className="py-2.5 px-4 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 font-normal">
                  {journalEntries.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="py-8 text-center text-slate-400">
                        No transactions recorded yet. Starting balance is 0.00 LKR. Click "Record Expense As You Go" to log the first transaction.
                      </td>
                    </tr>
                  ) : (
                    journalEntries.map((entry) => (
                      <tr key={entry.id} className="hover:bg-slate-50/70 transition-colors">
                        <td className="py-3 px-4 font-mono font-medium text-slate-900">
                          {entry.entry_number}
                        </td>
                        <td className="py-3 px-4 text-slate-600">{entry.entry_date}</td>
                        <td className="py-3 px-4 text-slate-800 font-medium max-w-xs">
                          {entry.description}
                        </td>
                        <td className="py-3 px-4">
                          <div className="space-y-1">
                            {entry.lines.map((line) => (
                              <div
                                key={line.id}
                                className="flex justify-between items-center text-[11px] font-mono"
                              >
                                <span className="text-slate-700">
                                  {line.account_code} - {line.account_name}
                                </span>
                                <div className="space-x-3">
                                  {parseFloat(line.debit) > 0 && (
                                    <span className="text-emerald-700 font-medium">
                                      DR {formatLKR(line.debit)}
                                    </span>
                                  )}
                                  {parseFloat(line.credit) > 0 && (
                                    <span className="text-blue-700 font-medium">
                                      CR {formatLKR(line.credit)}
                                    </span>
                                  )}
                                </div>
                              </div>
                            ))}
                          </div>
                        </td>
                        <td className="py-3 px-4">
                          <span
                            className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                              entry.status === "POSTED"
                                ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                                : "bg-slate-100 text-slate-600"
                            }`}
                          >
                            {entry.status}
                          </span>
                        </td>
                        <td className="py-3 px-4 text-right">
                          {entry.status === "POSTED" && (
                            <button
                              onClick={() => handleReverseEntry(entry.id, entry.entry_number)}
                              className="text-[11px] font-medium text-rose-600 hover:text-rose-800 hover:underline"
                            >
                              Create Reversal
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

      {/* Record Expense As You Go Modal */}
      {isExpenseModalOpen && (
        <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl max-w-md w-full shadow-2xl border border-slate-200 overflow-hidden animate-in fade-in zoom-in-95 duration-150">
            <div className="p-4 bg-slate-900 text-white flex items-center justify-between">
              <div>
                <h3 className="font-bold text-sm">Record Expense As You Go</h3>
                <p className="text-[11px] text-slate-300">
                  Instantly logs to the double-entry general ledger
                </p>
              </div>
              <button
                onClick={() => setIsExpenseModalOpen(false)}
                className="text-slate-400 hover:text-white"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleRecordExpense} className="p-5 space-y-4 text-xs">
              {/* Type Switcher */}
              <div>
                <label className="block font-semibold text-slate-700 mb-1">
                  Expense Payer
                </label>
                <div className="grid grid-cols-2 gap-2">
                  <button
                    type="button"
                    onClick={() => setExpenseType("company")}
                    className={`py-2 text-center rounded-md border font-medium ${
                      expenseType === "company"
                        ? "bg-blue-50 border-blue-600 text-blue-700"
                        : "border-slate-200 text-slate-600 hover:bg-slate-50"
                    }`}
                  >
                    Direct Company Account
                  </button>
                  <button
                    type="button"
                    onClick={() => setExpenseType("partner")}
                    className={`py-2 text-center rounded-md border font-medium ${
                      expenseType === "partner"
                        ? "bg-blue-50 border-blue-600 text-blue-700"
                        : "border-slate-200 text-slate-600 hover:bg-slate-50"
                    }`}
                  >
                    Partner Out-of-Pocket
                  </button>
                </div>
              </div>

              {expenseType === "partner" ? (
                <div className="p-2.5 bg-blue-50 border border-blue-200 rounded-md text-[11px] text-blue-900">
                  Posted immediately under your logged-in founder account to shared events and balances. It can be voided later with a required reason.
                </div>
              ) : (
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">
                    Paid By Founder <span className="text-rose-500">*</span>
                  </label>
                  <select
                    required
                    value={directPayerFounderId}
                    onChange={(e) => setDirectPayerFounderId(e.target.value)}
                    className="w-full border border-slate-300 rounded-md p-2 bg-white text-slate-800"
                  >
                    <option value="">Select founder...</option>
                    {founders.map((f) => (
                      <option key={f.id} value={f.id}>
                        {f.display_name}
                      </option>
                    ))}
                  </select>
                </div>
              )}

              <div>
                <label className="block font-semibold text-slate-700 mb-1">
                  Vendor / Supplier
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Ceylon Electricity Board, Filament Store, Digikey"
                  value={vendor}
                  onChange={(e) => setVendor(e.target.value)}
                  className="w-full border border-slate-300 rounded-md p-2 text-slate-800"
                />
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">
                  Amount in LKR (Rs.)
                </label>
                <input
                  type="number"
                  step="0.01"
                  required
                  min="0.01"
                  placeholder="e.g. 14500.00"
                  value={amount}
                  onChange={(e) => setAmount(e.target.value)}
                  className="w-full border border-slate-300 rounded-md p-2 font-mono text-slate-800"
                />
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">
                  Expense Category (Debit Account)
                </label>
                <select
                  value={selectedExpenseAccount}
                  onChange={(e) => setSelectedExpenseAccount(e.target.value)}
                  className="w-full border border-slate-300 rounded-md p-2 bg-white text-slate-800"
                >
                  <option value="6010">6010 - Workshop Rent & Utilities</option>
                  <option value="6020">6020 - Tools, Consumables & Small Hardware</option>
                  <option value="5010">5010 - FDM 3D Filaments Consumed (COGS)</option>
                  <option value="5020">5020 - Electronic Components Consumed (COGS)</option>
                  <option value="5040">5040 - Direct Workshop Electricity Allocation</option>
                  <option value="6040">6040 - Office & Logistics Expenses</option>
                </select>
              </div>

              <div className="p-2.5 bg-slate-50 border border-slate-200 rounded-md text-[11px] text-slate-600">
                Debits the selected expense/inventory account and credits the paying founder&apos;s current account immediately.
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">
                  Description / Purpose
                </label>
                <textarea
                  required
                  rows={2}
                  placeholder="e.g. Monthly electricity bill for 3D printer fleet"
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  className="w-full border border-slate-300 rounded-md p-2 text-slate-800"
                />
              </div>

              <div className="pt-2 flex justify-end space-x-2">
                <button
                  type="button"
                  onClick={() => setIsExpenseModalOpen(false)}
                  className="px-3 py-2 border border-slate-300 rounded-md text-slate-600 hover:bg-slate-50 font-medium"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="px-4 py-2 bg-blue-600 text-white rounded-md hover:bg-blue-500 font-semibold shadow-sm disabled:opacity-50"
                >
                  {submitting ? "Posting to Ledger..." : "Post to Ledger"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Record Founder Settlement Modal */}
      {isRecordSettlementModalOpen && (
        <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl max-w-md w-full shadow-2xl border border-slate-200 overflow-hidden animate-in fade-in zoom-in-95 duration-150">
            <div className="p-4 bg-slate-900 text-white flex items-center justify-between">
              <div>
                <h3 className="font-bold text-sm">Record Inter-Founder Settlement</h3>
                <p className="text-[11px] text-slate-300">
                  Transfers funds between founders to balance 25% fair equity share
                </p>
              </div>
              <button
                type="button"
                onClick={() => setIsRecordSettlementModalOpen(false)}
                className="text-slate-400 hover:text-white"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleRecordSettlementSubmit} className="p-5 space-y-4 text-xs">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">
                    From Founder (Payer)
                  </label>
                  <select
                    value={settlementFromId}
                    onChange={(e) => setSettlementFromId(e.target.value)}
                    className="w-full border border-slate-300 rounded-md p-2 bg-white text-slate-800"
                  >
                    {founders.map((f) => (
                      <option key={f.id} value={f.id}>
                        {f.display_name}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block font-semibold text-slate-700 mb-1">
                    To Founder (Receiver)
                  </label>
                  <select
                    value={settlementToId}
                    onChange={(e) => setSettlementToId(e.target.value)}
                    className="w-full border border-slate-300 rounded-md p-2 bg-white text-slate-800"
                  >
                    {founders.map((f) => (
                      <option key={f.id} value={f.id}>
                        {f.display_name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">
                  Settlement Amount (LKR)
                </label>
                <input
                  type="number"
                  step="0.01"
                  required
                  min="0.01"
                  placeholder="e.g. 5000.00"
                  value={settlementAmount}
                  onChange={(e) => setSettlementAmount(e.target.value)}
                  className="w-full border border-slate-300 rounded-md p-2 font-mono text-slate-800"
                />
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">
                  Description / Reference Note
                </label>
                <input
                  type="text"
                  placeholder="e.g. Equalization payment for batch filament purchase"
                  value={settlementDescription}
                  onChange={(e) => setSettlementDescription(e.target.value)}
                  className="w-full border border-slate-300 rounded-md p-2 text-slate-800"
                />
              </div>

              <div className="p-3 bg-blue-50 rounded-lg border border-blue-200 text-[11px] text-blue-900">
                Settlements recorded here immediately update both founders' net balances and are recorded as inter-founder transfers, not corporate revenue or expenses.
              </div>

              <div className="pt-2 flex justify-end space-x-2">
                <button
                  type="button"
                  onClick={() => setIsRecordSettlementModalOpen(false)}
                  className="px-3 py-2 border border-slate-300 rounded-md text-slate-600 hover:bg-slate-50 font-medium"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={recordingSettlement}
                  className="px-4 py-2 bg-blue-600 text-white rounded-md hover:bg-blue-500 font-semibold shadow-sm disabled:opacity-50"
                >
                  {recordingSettlement ? "Recording..." : "Confirm & Save Settlement"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}

