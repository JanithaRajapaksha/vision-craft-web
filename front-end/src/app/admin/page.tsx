"use client";

import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { Sidebar } from "@/components/layout/sidebar";
import { Header } from "@/components/layout/header";
import { AddExpenseModal, AddExpenseAccount, AddExpenseFounder } from "@/components/accounts/add-expense-modal";
import { AddPaymentModal, PayableOrder } from "@/components/accounts/add-payment-modal";
import { ResetTransactionsModal } from "@/components/accounts/reset-transactions-modal";
import { formatLKR } from "@/lib/utils";
import { getStoredUser, getStoredToken, clearAuthSession, isFounder } from "@/lib/auth";
import {
  ArrowRight,
  ArrowRightLeft,
  CheckCircle2,
  DatabaseBackup,
  AlertCircle,
  Plus,
  Receipt,
  RefreshCw,
  ShieldAlert,
  TrendingUp,
  X,
} from "lucide-react";

interface PairBalanceItem {
  founder_id: string;
  display_name: string;
  amount_lkr: string;
  abs_amount_lkr: string;
  direction: "OWED_TO_YOU" | "YOU_OWE";
  label: string;
}

interface PersonalActivityItem {
  event_id: string;
  seq: number;
  kind: "EXPENSE" | "INCOME" | "TRANSFER";
  occurred_on: string;
  is_reversal: boolean;
  title: string;
  description: string;
  total_amount_lkr: string;
  actor_founder_id: string;
  actor_founder_name: string;
  counterparty_founder_id?: string | null;
  counterparty_founder_name?: string | null;
  involvement: "lent" | "borrowed" | "paid" | "received" | "not_involved";
  label: "you lent" | "you borrowed" | "you paid" | "you received" | "not involved";
  my_amount_lkr: string;
  my_net_lkr: string;
  source_type: string;
  source_id: string;
}

interface SettlementTransferItem {
  from_founder_id: string;
  from_founder_name: string;
  to_founder_id: string;
  to_founder_name: string;
  amount_lkr: string;
  description: string;
}

interface FounderPersonalSummary {
  founder_id: string;
  user_id: string;
  display_name: string;
  net_balance_lkr: string;
  headline: string;
  status: "TO_RECEIVE" | "TO_PAY" | "SETTLED";
  pair_balances: PairBalanceItem[];
  pair_sum_lkr: string;
  suggested_transfers?: PairBalanceItem[];
  other_group_transfers?: SettlementTransferItem[];
  activity: PersonalActivityItem[];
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
  status: "PENDING" | "CONFIRMED" | "REJECTED" | "VOIDED";
  recorded_by_name?: string;
  confirmed_by_name?: string;
  confirmed_at?: string;
  rejected_by_name?: string;
  reject_reason?: string;
  created_at: string;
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

interface PaymentReceiptItem {
  id: string;
  receipt_number: string;
  order_id?: string | null;
  collected_by_founder_id: string;
  collected_by_name?: string | null;
  recorded_by_name?: string | null;
  amount: string;
  payment_method: string;
  payment_date: string;
  voided_at?: string | null;
  voided_by_name?: string | null;
  void_reason?: string | null;
  notes?: string | null;
}

const INITIAL_ACTIVITY_COUNT = 10;
const ACTIVITY_PAGE_STEP = 15;

export default function AccountsPage() {
  const router = useRouter();
  const [currentPartner, setCurrentPartner] = useState("Founder");
  const [founders, setFounders] = useState<AddExpenseFounder[]>([]);
  const [currentFounderId, setCurrentFounderId] = useState<string>("");
  const [accounts, setAccounts] = useState<AddExpenseAccount[]>([]);
  const [mySummary, setMySummary] = useState<FounderPersonalSummary | null>(null);
  const [settlementsHistory, setSettlementsHistory] = useState<FounderSettlementRecord[]>([]);
  const [expenseClaims, setExpenseClaims] = useState<ExpenseClaim[]>([]);
  const [orders, setOrders] = useState<PayableOrder[]>([]);
  const [paymentReceipts, setPaymentReceipts] = useState<PaymentReceiptItem[]>([]);
  const [visibleActivityCount, setVisibleActivityCount] = useState(INITIAL_ACTIVITY_COUNT);
  const [showRawBreakdown, setShowRawBreakdown] = useState(false);
  const [loading, setLoading] = useState(true);
  const [accessDenied, setAccessDenied] = useState(false);
  const [feedbackMessage, setFeedbackMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);

  // Modals
  const [isExpenseModalOpen, setIsExpenseModalOpen] = useState(false);
  const [isPaymentModalOpen, setIsPaymentModalOpen] = useState(false);
  const [isResetModalOpen, setIsResetModalOpen] = useState(false);
  const [isSettleModalOpen, setIsSettleModalOpen] = useState(false);
  const [selectedActivity, setSelectedActivity] = useState<PersonalActivityItem | null>(null);
  const [voidReasonInput, setVoidReasonInput] = useState<string>("");
  const [voidTargetOpen, setVoidTargetOpen] = useState(false);
  const [voidSubmitting, setVoidSubmitting] = useState(false);

  // Settle up form state
  const [settlementFromId, setSettlementFromId] = useState<string>("");
  const [settlementToId, setSettlementToId] = useState<string>("");
  const [settlementAmount, setSettlementAmount] = useState<string>("");
  const [settlementDescription, setSettlementDescription] = useState<string>("");
  const [recordingSettlement, setRecordingSettlement] = useState(false);

  const handleUnauthorized = () => {
    clearAuthSession();
    router.push("/login?redirect=/admin");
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
      const [foundersRes, summaryRes, claimsRes, accountsRes, historyRes, ordersRes, paymentsRes] = await Promise.all([
        fetch("/api/v1/founders", { headers }),
        fetch("/api/v1/founders/my-summary", { headers }),
        fetch("/api/v1/founders/expenses", { headers }),
        fetch("/api/v1/accounting/accounts", { headers }),
        fetch("/api/v1/founders/settlements/history", { headers }),
        fetch("/api/v1/commercial/orders", { headers }),
        fetch("/api/v1/commercial/payments", { headers }),
      ]);

      if (foundersRes.status === 401 || summaryRes.status === 401 || accountsRes.status === 401) {
        handleUnauthorized();
        return;
      }

      if (foundersRes.ok) {
        const fData: Array<{ id: string; user_id: string; display_name: string }> = await foundersRes.json();
        setFounders(fData);
        const me = fData.find((f) => f.user_id === user.id);
        if (me) {
          setCurrentFounderId(me.id);
          setSettlementFromId((prev) => prev || me.id);
          const other = fData.find((f) => f.id !== me.id);
          if (other) setSettlementToId((prev) => prev || other.id);
        }
      }

      if (summaryRes.ok) {
        const summary: FounderPersonalSummary = await summaryRes.json();
        setMySummary(summary);
        setCurrentPartner(summary.display_name);
        if (summary.founder_id) setCurrentFounderId(summary.founder_id);
      }

      if (claimsRes.ok) {
        setExpenseClaims(await claimsRes.json());
      }

      if (accountsRes.ok) {
        setAccounts(await accountsRes.json());
      }

      if (historyRes.ok) {
        setSettlementsHistory(await historyRes.json());
      }

      if (ordersRes.ok) {
        setOrders(await ordersRes.json());
      }

      if (paymentsRes.ok) {
        setPaymentReceipts(await paymentsRes.json());
      }
    } catch (err) {
      console.error("Failed to fetch accounts data:", err);
      setFeedbackMessage({ type: "error", text: "Could not load accounts data. Please try again." });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, []);

  const openSettleModal = (opts?: { fromId?: string; toId?: string; amount?: string; description?: string }) => {
    const defaultFrom = opts?.fromId || currentFounderId || founders[0]?.id || "";
    const defaultTo =
      opts?.toId ||
      founders.find((f) => f.id !== defaultFrom)?.id ||
      "";
    setSettlementFromId(defaultFrom);
    setSettlementToId(defaultTo);
    setSettlementAmount(opts?.amount || "");
    setSettlementDescription(opts?.description || "");
    setIsSettleModalOpen(true);
  };

  const handleRecordSettlementSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!settlementFromId || !settlementToId || !settlementAmount) return;
    if (settlementFromId === settlementToId) {
      setFeedbackMessage({ type: "error", text: "From and To founders must be different." });
      return;
    }
    setRecordingSettlement(true);
    try {
      const token = getStoredToken();
      if (!token) {
        handleUnauthorized();
        return;
      }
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
          description: settlementDescription.trim() || "Settlement",
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to record settlement");
      }
      setIsSettleModalOpen(false);
      setSettlementAmount("");
      setSettlementDescription("");
      setFeedbackMessage({
        type: "success",
        text: "Settlement recorded and posted to balances immediately.",
      });
      await fetchData();
    } catch (err: any) {
      setFeedbackMessage({ type: "error", text: err.message || "Could not record settlement." });
    } finally {
      setRecordingSettlement(false);
    }
  };

  const submitVoid = async (reasonRaw: string) => {
    const reason = reasonRaw.trim();
    if (reason.length < 2) {
      setFeedbackMessage({ type: "error", text: "Please enter a short reason (at least 2 characters)." });
      return;
    }
    if (!selectedActivity) return;
    setVoidSubmitting(true);
    try {
      const token = getStoredToken();
      let url = "";
      if (selectedClaim) {
        url = `/api/v1/founders/expenses/${selectedClaim.id}/void`;
      } else if (isSelectedDirectExpenseVoidable && selectedActivity) {
        url = `/api/v1/accounting/expenses/direct/${selectedActivity.source_id}/void`;
      } else if (selectedReceipt) {
        url = selectedReceipt.order_id
          ? `/api/v1/commercial/payments/${selectedReceipt.id}/void`
          : `/api/v1/commercial/payments/direct/${selectedReceipt.id}/void`;
      } else if (selectedSettlement) {
        url = `/api/v1/founders/settlements/${selectedSettlement.id}/void`;
      } else {
        return;
      }
      const res = await fetch(url, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ reason }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to void record");
      }
      setFeedbackMessage({ type: "success", text: "Voided via reversal event." });
      setVoidTargetOpen(false);
      setVoidReasonInput("");
      setSelectedActivity(null);
      await fetchData();
    } catch (err: any) {
      setFeedbackMessage({ type: "error", text: err.message || "Could not void record." });
    } finally {
      setVoidSubmitting(false);
    }
  };

  if (accessDenied) {
    return (
      <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col items-center justify-center p-6 text-center">
        <div className="max-w-md w-full bg-slate-900 border border-slate-800 rounded-2xl p-8 shadow-2xl space-y-5">
          <div className="w-16 h-16 rounded-2xl bg-rose-500/10 border border-rose-500/20 flex items-center justify-center mx-auto text-rose-500">
            <ShieldAlert className="w-8 h-8" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-white">Restricted Management Area</h1>
            <p className="text-xs text-slate-400 mt-2 leading-relaxed">
              This area is restricted to authorized founders and administrators.
            </p>
          </div>
          <div className="pt-2 flex flex-col space-y-2.5">
            <Link
              href="/portal"
              className="w-full py-2.5 px-4 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold transition"
            >
              Go to Customer Portal
            </Link>
            <Link
              href="/"
              className="w-full py-2 px-4 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-medium transition"
            >
              Back to Home
            </Link>
          </div>
        </div>
      </div>
    );
  }

  const rawActivity = mySummary?.activity || [];
  const reversedSourceKeys = new Set(
    rawActivity
      .filter((a) => a.is_reversal)
      .map((a) => `${a.source_type}:${a.source_id}`)
  );
  const allActivity = rawActivity.filter(
    (a) => !a.is_reversal && !reversedSourceKeys.has(`${a.source_type}:${a.source_id}`)
  );
  const visibleActivity = allActivity.slice(0, visibleActivityCount);
  const hasMoreActivity = allActivity.length > visibleActivityCount;

  const selectedClaim =
    selectedActivity?.source_type === "EXPENSE_CLAIM"
      ? expenseClaims.find((c) => c.id === selectedActivity.source_id) || null
      : null;

  const isSelectedDirectExpenseVoidable =
    selectedActivity?.source_type === "DIRECT_EXPENSE" &&
    !selectedActivity.is_reversal &&
    !reversedSourceKeys.has(`${selectedActivity.source_type}:${selectedActivity.source_id}`);

  const selectedSettlement =
    selectedActivity?.source_type === "SETTLEMENT"
      ? settlementsHistory.find((s) => s.id === selectedActivity.source_id) || null
      : null;

  const selectedReceipt =
    selectedActivity?.source_type === "PAYMENT_RECEIPT"
      ? paymentReceipts.find((r) => r.id === selectedActivity.source_id) || null
      : null;

  return (
    <div className="flex min-h-screen bg-slate-50">
      <Sidebar onOpenQuickExpense={() => setIsExpenseModalOpen(true)} />

      <div className="flex-1 flex flex-col min-w-0">
        <Header currentPartner={currentPartner} />

        <main className="p-4 sm:p-6 max-w-2xl mx-auto w-full space-y-5">
          {/* Page Header */}
          <div className="flex items-center justify-between gap-3">
            <div>
              <h1 className="text-lg sm:text-xl font-bold tracking-tight text-slate-900">
                Accounts
              </h1>
              {mySummary && (
                <p className="text-xs text-slate-500">{mySummary.display_name}</p>
              )}
            </div>
            <div className="flex items-center space-x-2">
              <button
                type="button"
                onClick={fetchData}
                className="p-2 bg-white border border-slate-200 rounded-lg text-slate-600 hover:bg-slate-50 cursor-pointer"
                title="Refresh"
              >
                <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} />
              </button>
              <Link
                href="/admin/details"
                className="inline-flex items-center space-x-1.5 px-3 py-2 bg-white border border-slate-200 rounded-lg text-xs font-semibold text-slate-700 hover:bg-slate-50 transition"
              >
                <span>Details</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </Link>
            </div>
          </div>

          {/* Feedback Alert */}
          {feedbackMessage && (
            <div
              className={`p-3 rounded-xl border text-xs flex items-center justify-between gap-2 ${
                feedbackMessage.type === "success"
                  ? "bg-emerald-50 border-emerald-200 text-emerald-800"
                  : "bg-rose-50 border-rose-200 text-rose-800"
              }`}
            >
              <div className="flex items-center space-x-2 min-w-0">
                {feedbackMessage.type === "success" ? (
                  <CheckCircle2 className="w-4 h-4 shrink-0" />
                ) : (
                  <AlertCircle className="w-4 h-4 shrink-0" />
                )}
                <span>{feedbackMessage.text}</span>
              </div>
              <button
                type="button"
                onClick={() => setFeedbackMessage(null)}
                className="text-slate-400 hover:text-slate-700 shrink-0 cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          )}

          {/* Overall Balance Card */}
          <div
            className={`rounded-2xl border p-4 sm:p-5 shadow-xs ${
              mySummary?.status === "TO_RECEIVE"
                ? "bg-emerald-50/70 border-emerald-200"
                : mySummary?.status === "TO_PAY"
                ? "bg-orange-50/70 border-orange-200"
                : "bg-white border-slate-200"
            }`}
          >
            <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
              Overall Balance
            </p>
            <h2
              className={`text-xl sm:text-2xl font-black tracking-tight mt-0.5 ${
                mySummary?.status === "TO_RECEIVE"
                  ? "text-emerald-700"
                  : mySummary?.status === "TO_PAY"
                  ? "text-orange-600"
                  : "text-slate-800"
              }`}
            >
              {loading && !mySummary ? "Loading..." : mySummary?.headline || "You are settled up"}
            </h2>

            {/* Primary Actions */}
            <div className="mt-4 grid grid-cols-1 sm:grid-cols-3 gap-2">
              <button
                type="button"
                onClick={() => setIsExpenseModalOpen(true)}
                className="flex items-center justify-center space-x-1.5 py-2.5 px-3 rounded-xl bg-slate-900 hover:bg-slate-700 text-white text-xs font-bold shadow-xs cursor-pointer"
              >
                <Plus className="w-4 h-4" />
                <span>Add expense</span>
              </button>
              <button
                type="button"
                onClick={() => setIsPaymentModalOpen(true)}
                className="flex items-center justify-center space-x-1.5 py-2.5 px-3 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold shadow-xs cursor-pointer"
              >
                <TrendingUp className="w-4 h-4" />
                <span>Add payment</span>
              </button>
              <button
                type="button"
                onClick={() => openSettleModal()}
                className="flex items-center justify-center space-x-1.5 py-2.5 px-3 rounded-xl bg-white hover:bg-slate-50 text-slate-900 border border-slate-300 text-xs font-bold shadow-xs cursor-pointer"
              >
                <ArrowRightLeft className="w-4 h-4" />
                <span>Settle up</span>
              </button>
            </div>
          </div>

          {/* Simplified Balances & Group Transfers */}
          <div className="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-100 flex items-center justify-between gap-2">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-600">
                Balances
              </h3>
              {mySummary && mySummary.pair_balances.length > 0 && (
                <button
                  type="button"
                  onClick={() => setShowRawBreakdown((v) => !v)}
                  className="text-[11px] font-medium text-slate-500 hover:text-slate-800 underline underline-offset-2 cursor-pointer"
                >
                  {showRawBreakdown ? "Hide full breakdown" : "Show full breakdown"}
                </button>
              )}
            </div>
            <div className="divide-y divide-slate-100">
              {(() => {
                const myTransfers =
                  mySummary?.suggested_transfers ?? mySummary?.pair_balances ?? [];
                const otherTransfers = mySummary?.other_group_transfers ?? [];

                if (!mySummary || (myTransfers.length === 0 && otherTransfers.length === 0)) {
                  return (
                    <p className="px-4 py-5 text-xs text-slate-500 text-center">
                      All caught up with your co-founders.
                    </p>
                  );
                }

                return (
                  <>
                    {myTransfers.length === 0 ? (
                      <p className="px-4 py-3 text-xs text-slate-500">
                        You are all settled up.
                      </p>
                    ) : (
                      myTransfers.map((pair) => {
                        const owedToYou = pair.direction === "OWED_TO_YOU";
                        return (
                          <div
                            key={pair.founder_id}
                            className="px-4 py-3 flex items-center justify-between gap-3"
                          >
                            <div className="flex items-center space-x-2.5 min-w-0">
                              <span
                                className={`w-2 h-2 rounded-full shrink-0 ${
                                  owedToYou ? "bg-emerald-500" : "bg-orange-500"
                                }`}
                              />
                              <span
                                className={`text-sm font-semibold truncate ${
                                  owedToYou ? "text-emerald-700" : "text-orange-600"
                                }`}
                              >
                                {pair.label}
                              </span>
                            </div>
                            <button
                              type="button"
                              onClick={() =>
                                openSettleModal({
                                  fromId: owedToYou ? pair.founder_id : mySummary.founder_id,
                                  toId: owedToYou ? mySummary.founder_id : pair.founder_id,
                                  amount: pair.abs_amount_lkr,
                                  description: owedToYou
                                    ? `${pair.display_name} to ${mySummary.display_name}`
                                    : `${mySummary.display_name} to ${pair.display_name}`,
                                })
                              }
                              className="px-3 py-1.5 rounded-lg text-xs font-bold bg-slate-100 hover:bg-slate-200 text-slate-800 cursor-pointer shrink-0"
                            >
                              Settle up
                            </button>
                          </div>
                        );
                      })
                    )}

                    {otherTransfers.length > 0 && (
                      <div className="px-4 py-2.5 bg-slate-50/60 space-y-1.5">
                        <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                          Other group transfers
                        </p>
                        {otherTransfers.map((t, idx) => (
                          <div
                            key={`${t.from_founder_id}-${t.to_founder_id}-${idx}`}
                            className="flex items-center justify-between text-xs text-slate-500 gap-2"
                          >
                            <span className="truncate">
                              {t.from_founder_name} pays {t.to_founder_name}
                            </span>
                            <span className="font-mono shrink-0">{formatLKR(t.amount_lkr)}</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </>
                );
              })()}
            </div>

            {showRawBreakdown && mySummary && mySummary.pair_balances.length > 0 && (
              <div className="border-t border-slate-200 bg-slate-50 px-4 py-3 space-y-2">
                <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                  Unsimplified pair-by-pair breakdown
                </p>
                <div className="space-y-1">
                  {mySummary.pair_balances.map((pair) => (
                    <div
                      key={`raw-${pair.founder_id}`}
                      className="flex items-center justify-between text-xs text-slate-600 gap-2"
                    >
                      <span>{pair.label}</span>
                      <span
                        className={`font-mono font-medium shrink-0 ${
                          pair.direction === "OWED_TO_YOU" ? "text-emerald-700" : "text-orange-600"
                        }`}
                      >
                        {pair.direction === "OWED_TO_YOU" ? "+" : "-"}
                        {formatLKR(pair.abs_amount_lkr)}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>

          {/* Recent Activity with Load More */}
          <div className="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-100 flex items-center justify-between">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-600">
                Recent Activity
              </h3>
              <span className="text-[11px] text-slate-400">
                {allActivity.length} total
              </span>
            </div>

            {visibleActivity.length === 0 ? (
              <p className="px-4 py-8 text-xs text-slate-400 text-center">
                No activity recorded yet.
              </p>
            ) : (
              <div className="p-4 space-y-4">
                {Object.entries(
                  visibleActivity.reduce<Record<string, PersonalActivityItem[]>>((groups, item) => {
                    if (!groups[item.occurred_on]) groups[item.occurred_on] = [];
                    groups[item.occurred_on].push(item);
                    return groups;
                  }, {})
                ).map(([dateKey, items]) => (
                  <div key={dateKey} className="space-y-1">
                    <div className="text-[11px] font-bold text-slate-500 uppercase tracking-wider border-b border-slate-100 pb-1">
                      {new Date(`${dateKey}T00:00:00`).toLocaleDateString(undefined, {
                        weekday: "short",
                        year: "numeric",
                        month: "short",
                        day: "numeric",
                      })}
                    </div>
                    <div className="divide-y divide-slate-100">
                      {items.map((item) => {
                        const isTransfer = item.kind === "TRANSFER";
                        const iconBoxClass =
                          item.kind === "INCOME"
                            ? "bg-blue-50 border-blue-200 text-blue-600"
                            : "bg-slate-100 border-slate-200 text-slate-600";
                        const noteText =
                          isTransfer && item.title.includes(" · ")
                            ? item.title.split(" · ").slice(1).join(" · ")
                            : null;

                        return (
                          <button
                            key={item.event_id}
                            type="button"
                            onClick={() => setSelectedActivity(item)}
                            className="w-full text-left py-2.5 px-1 -mx-1 rounded-lg hover:bg-slate-50 transition flex items-center justify-between gap-3 text-xs cursor-pointer"
                          >
                            <div className="flex items-start gap-2.5 min-w-0 flex-1">
                              <div className={`p-1.5 rounded-lg border shrink-0 mt-0.5 ${iconBoxClass}`}>
                                {isTransfer ? (
                                  <ArrowRightLeft className="w-3.5 h-3.5" />
                                ) : item.kind === "INCOME" ? (
                                  <TrendingUp className="w-3.5 h-3.5" />
                                ) : (
                                  <Receipt className="w-3.5 h-3.5" />
                                )}
                              </div>
                              <div className="min-w-0 flex-1">
                                <div className="flex items-center gap-1.5 flex-wrap">
                                  <span
                                    className={`font-semibold ${
                                      item.is_reversal ? "text-slate-500 line-through" : "text-slate-900"
                                    }`}
                                  >
                                    {isTransfer
                                      ? noteText
                                        ? `Settlement · ${noteText}`
                                        : "Settlement"
                                      : item.title}
                                  </span>
                                  {item.is_reversal && (
                                    <span className="px-1.5 py-0.5 rounded text-[10px] font-bold bg-rose-50 text-rose-700 border border-rose-200">
                                      Voided / Reversed
                                    </span>
                                  )}
                                </div>
                                <p className="text-[11px] text-slate-500 mt-0.5 truncate">
                                  {item.description}
                                </p>
                              </div>
                            </div>

                            <div className="text-right shrink-0">
                              {item.involvement === "lent" && (
                                <>
                                  <span className="block text-[10px] font-semibold text-emerald-700">
                                    you lent
                                  </span>
                                  <span className="font-mono font-bold text-emerald-700">
                                    Rs. {parseFloat(item.my_amount_lkr).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                                  </span>
                                </>
                              )}
                              {item.involvement === "borrowed" && (
                                <>
                                  <span className="block text-[10px] font-semibold text-orange-600">
                                    you borrowed
                                  </span>
                                  <span className="font-mono font-bold text-orange-600">
                                    Rs. {parseFloat(item.my_amount_lkr).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                                  </span>
                                </>
                              )}
                              {(item.involvement === "paid" || item.involvement === "received") && (
                                <span
                                  className={`text-[11px] font-semibold ${
                                    item.is_reversal ? "text-slate-400 line-through" : "text-slate-700"
                                  }`}
                                >
                                  {item.label}{" "}
                                  <span className="font-mono">
                                    Rs. {parseFloat(item.my_amount_lkr).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                                  </span>
                                </span>
                              )}
                              {item.involvement === "not_involved" && (
                                <span className="text-[11px] font-medium text-slate-400">
                                  not involved
                                </span>
                              )}
                            </div>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                ))}

                {hasMoreActivity && (
                  <div className="pt-2 text-center">
                    <button
                      type="button"
                      onClick={() => setVisibleActivityCount((c) => c + ACTIVITY_PAGE_STEP)}
                      className="px-4 py-2 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-xs font-bold text-slate-700 cursor-pointer"
                    >
                      Load more ({allActivity.length - visibleActivityCount} remaining)
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Founder Maintenance: Backup & Reset Transactions */}
          <div className="bg-white rounded-2xl border border-rose-200/80 shadow-xs p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
            <div>
              <h3 className="text-xs font-bold text-slate-900 flex items-center gap-1.5">
                <DatabaseBackup className="w-4 h-4 text-rose-600" />
                <span>Backup &amp; Reset Transactions</span>
              </h3>
              <p className="text-[11px] text-slate-500 mt-0.5">
                Creates a compressed database backup first, then clears all accounting and founder transactions.
              </p>
            </div>
            <button
              type="button"
              onClick={() => setIsResetModalOpen(true)}
              className="inline-flex items-center justify-center gap-1.5 px-3.5 py-2 rounded-lg border border-rose-300 bg-rose-50 hover:bg-rose-100 text-rose-700 text-xs font-bold shrink-0 transition cursor-pointer"
            >
              <DatabaseBackup className="w-3.5 h-3.5" />
              <span>Reset Transactions</span>
            </button>
          </div>
        </main>
      </div>

      {/* Simplified Add Expense Modal */}
      <AddExpenseModal
        isOpen={isExpenseModalOpen}
        onClose={() => setIsExpenseModalOpen(false)}
        accounts={accounts}
        founders={founders}
        currentFounderId={currentFounderId}
        onAccountsLoaded={setAccounts}
        onSuccess={async (msg) => {
          setFeedbackMessage({ type: "success", text: msg });
          await fetchData();
        }}
        onError={(msg) => setFeedbackMessage({ type: "error", text: msg })}
        onUnauthorized={handleUnauthorized}
      />

      {/* Add Customer Payment Modal */}
      <AddPaymentModal
        isOpen={isPaymentModalOpen}
        onClose={() => setIsPaymentModalOpen(false)}
        orders={orders}
        founders={founders}
        currentFounderId={currentFounderId}
        recordedByName={currentPartner}
        onSuccess={async (msg) => {
          setFeedbackMessage({ type: "success", text: msg });
          await fetchData();
        }}
        onError={(msg) => setFeedbackMessage({ type: "error", text: msg })}
        onUnauthorized={handleUnauthorized}
      />

      {/* Backup & Reset All Transactions Modal */}
      <ResetTransactionsModal
        isOpen={isResetModalOpen}
        onClose={() => setIsResetModalOpen(false)}
        onSuccess={async (msg) => {
          setFeedbackMessage({ type: "success", text: msg });
          await fetchData();
        }}
        onError={(msg) => setFeedbackMessage({ type: "error", text: msg })}
        onUnauthorized={handleUnauthorized}
      />

      {/* Settle Up Modal */}
      {isSettleModalOpen && (
        <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-sm z-50 flex items-end sm:items-center justify-center p-0 sm:p-4">
          <div className="bg-white rounded-t-2xl sm:rounded-xl max-w-md w-full shadow-2xl border border-slate-200 overflow-hidden max-h-[92vh] flex flex-col">
            <div className="p-4 border-b border-slate-200 flex items-center justify-between">
              <h3 className="font-bold text-sm text-slate-900">Settle up</h3>
              <button
                type="button"
                onClick={() => setIsSettleModalOpen(false)}
                className="text-slate-400 hover:text-slate-700 p-1 cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleRecordSettlementSubmit} className="p-4 sm:p-5 space-y-4 text-xs overflow-y-auto">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">
                    From (payer)
                  </label>
                  <select
                    value={settlementFromId}
                    onChange={(e) => setSettlementFromId(e.target.value)}
                    className="w-full border border-slate-300 rounded-lg p-2 bg-white text-slate-900"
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
                    To (receiver)
                  </label>
                  <select
                    value={settlementToId}
                    onChange={(e) => setSettlementToId(e.target.value)}
                    className="w-full border border-slate-300 rounded-lg p-2 bg-white text-slate-900"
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
                  Amount (Rs.)
                </label>
                <input
                  type="number"
                  step="0.01"
                  required
                  min="0.01"
                  placeholder="0.00"
                  value={settlementAmount}
                  onChange={(e) => setSettlementAmount(e.target.value)}
                  className="w-full border border-slate-300 rounded-lg px-3 py-2 font-mono text-sm text-slate-900"
                />
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">
                  Note (optional)
                </label>
                <input
                  type="text"
                  placeholder="e.g. filament"
                  value={settlementDescription}
                  onChange={(e) => setSettlementDescription(e.target.value)}
                  className="w-full border border-slate-300 rounded-lg px-3 py-2 text-slate-900"
                />
              </div>

              <div className="p-2.5 bg-slate-50 rounded-lg border border-slate-200 text-[11px] text-slate-600">
                Posts immediately to both founders&apos; balances. Can be voided later with a required reason.
              </div>

              <div className="pt-1 flex justify-end space-x-2">
                <button
                  type="button"
                  onClick={() => setIsSettleModalOpen(false)}
                  className="px-4 py-2 border border-slate-300 rounded-lg text-slate-700 hover:bg-slate-50 font-semibold cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={recordingSettlement}
                  className="px-4 py-2 bg-slate-900 hover:bg-slate-700 text-white rounded-lg font-bold disabled:opacity-50 cursor-pointer"
                >
                  {recordingSettlement ? "Saving..." : "Record settlement"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Activity Details Modal */}
      {selectedActivity && (
        <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-sm z-50 flex items-end sm:items-center justify-center p-0 sm:p-4">
          <div className="bg-white rounded-t-2xl sm:rounded-xl max-w-md w-full shadow-2xl border border-slate-200 overflow-hidden max-h-[92vh] flex flex-col">
            <div className="p-4 border-b border-slate-200 flex items-center justify-between">
              <div className="min-w-0">
                <p className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
                  {selectedActivity.kind === "TRANSFER"
                    ? "Settlement"
                    : selectedActivity.kind === "INCOME"
                    ? "Customer Income"
                    : "Expense"}
                  {selectedActivity.is_reversal ? " · Voided / Reversed" : ""}
                </p>
                <h3 className="font-bold text-sm text-slate-900 truncate">
                  {selectedActivity.title}
                </h3>
              </div>
              <button
                type="button"
                onClick={() => {
                  setSelectedActivity(null);
                  setVoidTargetOpen(false);
                  setVoidReasonInput("");
                }}
                className="text-slate-400 hover:text-slate-700 p-1 cursor-pointer shrink-0"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-4 sm:p-5 space-y-3 text-xs overflow-y-auto">
              <div className="flex justify-between items-center py-1.5 border-b border-slate-100">
                <span className="text-slate-500">Total amount</span>
                <span className="font-mono font-bold text-sm text-slate-900">
                  {formatLKR(selectedActivity.total_amount_lkr)}
                </span>
              </div>
              <div className="flex justify-between items-center py-1.5 border-b border-slate-100">
                <span className="text-slate-500">Date</span>
                <span className="font-medium text-slate-800">
                  {new Date(`${selectedActivity.occurred_on}T00:00:00`).toLocaleDateString()}
                </span>
              </div>
              <div className="flex justify-between items-center py-1.5 border-b border-slate-100">
                <span className="text-slate-500">Summary</span>
                <span className="font-medium text-slate-800 text-right">{selectedActivity.description}</span>
              </div>
              <div className="flex justify-between items-center py-1.5 border-b border-slate-100">
                <span className="text-slate-500">Added by</span>
                <span className="font-medium text-slate-800">
                  {selectedClaim?.added_by_name ||
                    selectedReceipt?.recorded_by_name ||
                    selectedSettlement?.recorded_by_name ||
                    selectedActivity.actor_founder_name}
                </span>
              </div>
              {selectedReceipt && (
                <>
                  <div className="flex justify-between items-center py-1.5 border-b border-slate-100">
                    <span className="text-slate-500">Received by</span>
                    <span className="font-medium text-slate-800">
                      {selectedReceipt.collected_by_name || selectedActivity.actor_founder_name}
                    </span>
                  </div>
                  <div className="flex justify-between items-center py-1.5 border-b border-slate-100">
                    <span className="text-slate-500">Receipt / Method</span>
                    <span className="font-mono font-medium text-slate-800">
                      {selectedReceipt.receipt_number} · {selectedReceipt.payment_method}
                    </span>
                  </div>
                </>
              )}
              {selectedReceipt?.voided_at && (
                <div className="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 space-y-0.5">
                  <p className="font-bold">Voided</p>
                  {selectedReceipt.voided_by_name && (
                    <p>Voided by: {selectedReceipt.voided_by_name}</p>
                  )}
                  {selectedReceipt.void_reason && (
                    <p>Reason: {selectedReceipt.void_reason}</p>
                  )}
                </div>
              )}
              {selectedClaim?.category_account_name && (
                <div className="flex justify-between items-center py-1.5 border-b border-slate-100">
                  <span className="text-slate-500">Category</span>
                  <span className="font-medium text-slate-800 text-right">
                    {selectedClaim.category_account_name}
                  </span>
                </div>
              )}
              {selectedSettlement?.confirmed_by_name && (
                <div className="flex justify-between items-center py-1.5 border-b border-slate-100">
                  <span className="text-slate-500">Confirmed by</span>
                  <span className="font-medium text-slate-800">
                    {selectedSettlement.confirmed_by_name}
                  </span>
                </div>
              )}
              {(selectedClaim?.status === "VOIDED" || selectedClaim?.voided_by_name) && (
                <div className="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 space-y-0.5">
                  <p className="font-bold">Voided</p>
                  {selectedClaim.voided_by_name && (
                    <p>Voided by: {selectedClaim.voided_by_name}</p>
                  )}
                  {selectedClaim.void_reason && (
                    <p>Reason: {selectedClaim.void_reason}</p>
                  )}
                </div>
              )}

              {selectedSettlement?.status === "VOIDED" && (
                <div className="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 space-y-0.5">
                  <p className="font-bold">Voided</p>
                  {selectedSettlement.rejected_by_name && (
                    <p>Voided by: {selectedSettlement.rejected_by_name}</p>
                  )}
                  {selectedSettlement.reject_reason && (
                    <p>Reason: {selectedSettlement.reject_reason}</p>
                  )}
                </div>
              )}

              {voidTargetOpen && (
                <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 space-y-2">
                  <label className="block font-bold text-rose-900">
                    Reason for voiding (required)
                  </label>
                  <input
                    type="text"
                    autoFocus
                    placeholder="e.g. Duplicate entry or wrong amount"
                    value={voidReasonInput}
                    onChange={(e) => setVoidReasonInput(e.target.value)}
                    className="w-full px-3 py-2 bg-white border border-rose-300 rounded-lg text-xs text-slate-900 focus:outline-none focus:ring-2 focus:ring-rose-500"
                  />
                  <div className="flex justify-end gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        setVoidTargetOpen(false);
                        setVoidReasonInput("");
                      }}
                      className="px-3 py-1.5 rounded-lg border border-slate-300 bg-white text-slate-700 text-xs font-semibold cursor-pointer"
                    >
                      Cancel
                    </button>
                    <button
                      type="button"
                      disabled={voidSubmitting}
                      onClick={() => submitVoid(voidReasonInput)}
                      className="px-3 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-500 text-white text-xs font-bold disabled:opacity-50 cursor-pointer"
                    >
                      {voidSubmitting ? "Voiding..." : "Confirm Void"}
                    </button>
                  </div>
                </div>
              )}

              <div className="pt-2 flex items-center justify-between gap-2">
                {!voidTargetOpen &&
                ((selectedClaim &&
                  !selectedActivity.is_reversal &&
                  (selectedClaim.status === "POSTED" || selectedClaim.status === "APPROVED")) ||
                  isSelectedDirectExpenseVoidable ||
                  (selectedReceipt &&
                    !selectedActivity.is_reversal &&
                    !selectedReceipt.voided_at) ||
                  (selectedSettlement &&
                    !selectedActivity.is_reversal &&
                    selectedSettlement.status === "CONFIRMED")) ? (
                  <button
                    type="button"
                    onClick={() => setVoidTargetOpen(true)}
                    className="px-3.5 py-2 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 text-xs font-bold cursor-pointer"
                  >
                    {selectedClaim || isSelectedDirectExpenseVoidable
                      ? "Void expense"
                      : selectedReceipt
                      ? "Void payment"
                      : "Void settlement"}
                  </button>
                ) : (
                  <span />
                )}

                <button
                  type="button"
                  onClick={() => {
                    setSelectedActivity(null);
                    setVoidTargetOpen(false);
                    setVoidReasonInput("");
                  }}
                  className="px-4 py-2 border border-slate-300 rounded-lg text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer"
                >
                  Close
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
