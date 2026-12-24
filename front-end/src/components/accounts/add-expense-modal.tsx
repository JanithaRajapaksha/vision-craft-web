"use client";

import { useState, useEffect } from "react";
import { X, ChevronDown, ChevronUp } from "lucide-react";
import { clearAuthSession, getStoredToken } from "@/lib/auth";

export interface AddExpenseAccount {
  id: string;
  code: string;
  name: string;
}

export interface AddExpenseFounder {
  id: string;
  display_name: string;
}

interface AddExpenseModalProps {
  isOpen: boolean;
  onClose: () => void;
  accounts: AddExpenseAccount[];
  founders: AddExpenseFounder[];
  currentFounderId: string;
  onAccountsLoaded?: (accounts: AddExpenseAccount[]) => void;
  onSuccess: (message: string) => void;
  onError: (message: string) => void;
  onUnauthorized: () => void;
}

const EXPENSE_CATEGORIES = [
  { code: "6010", label: "Workshop Rent & Utilities" },
  { code: "6020", label: "Tools, Consumables & Small Hardware" },
  { code: "5010", label: "FDM 3D Filaments (COGS)" },
  { code: "5020", label: "Electronic Components (COGS)" },
  { code: "5040", label: "Direct Workshop Electricity" },
  { code: "6040", label: "Office & Logistics" },
];

function todayLocalISO(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export function AddExpenseModal({
  isOpen,
  onClose,
  accounts,
  founders,
  currentFounderId,
  onAccountsLoaded,
  onSuccess,
  onError,
  onUnauthorized,
}: AddExpenseModalProps) {
  const [amount, setAmount] = useState("");
  const [description, setDescription] = useState("");
  const [categoryCode, setCategoryCode] = useState("6010");
  const [showMore, setShowMore] = useState(false);
  const [expenseDate, setExpenseDate] = useState(todayLocalISO());
  const [vendor, setVendor] = useState("");
  const [payerFounderId, setPayerFounderId] = useState(currentFounderId);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (isOpen) {
      setExpenseDate(todayLocalISO());
      setPayerFounderId(currentFounderId);
    }
  }, [isOpen, currentFounderId]);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      const token = getStoredToken();
      if (!token) {
        clearAuthSession();
        onUnauthorized();
        return;
      }

      let activeAccounts = accounts;
      if (activeAccounts.length === 0) {
        const accRes = await fetch("/api/v1/accounting/accounts", {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (accRes.status === 401) {
          clearAuthSession();
          onUnauthorized();
          return;
        }
        if (!accRes.ok) {
          throw new Error(`Could not load Chart of Accounts (HTTP ${accRes.status}).`);
        }
        activeAccounts = await accRes.json();
        onAccountsLoaded?.(activeAccounts);
      }

      const expenseAcc = activeAccounts.find((a) => a.code === categoryCode);
      if (!expenseAcc) {
        throw new Error(`Selected expense category (${categoryCode}) was not found in the Chart of Accounts.`);
      }

      const effectiveVendor = vendor.trim() || "General";
      const effectivePayerId = payerFounderId || currentFounderId;
      const isLoggedInPayer = !effectivePayerId || effectivePayerId === currentFounderId;

      const headers = {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      };

      if (isLoggedInPayer) {
        const res = await fetch("/api/v1/founders/expenses", {
          method: "POST",
          headers,
          body: JSON.stringify({
            amount: amount.trim(),
            description: description.trim(),
            category_account_id: expenseAcc.id,
            vendor: effectiveVendor,
            purchase_date: expenseDate,
            split_method: "EQUAL",
          }),
        });
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          throw new Error(err.detail || "Failed to add expense.");
        }
      } else {
        const res = await fetch("/api/v1/accounting/expenses/quick", {
          method: "POST",
          headers,
          body: JSON.stringify({
            expense_account_id: expenseAcc.id,
            paid_by_founder_id: effectivePayerId,
            amount: amount.trim(),
            vendor: effectiveVendor,
            description: description.trim(),
            occurred_on: expenseDate,
            split_method: "EQUAL",
          }),
        });
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          throw new Error(err.detail || "Failed to add expense.");
        }
      }

      const formattedAmt = parseFloat(amount).toLocaleString(undefined, {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      });
      setAmount("");
      setDescription("");
      setVendor("");
      setShowMore(false);
      onSuccess(`Added expense of Rs. ${formattedAmt}.`);
      onClose();
    } catch (err: any) {
      onError(err.message || "Could not add expense.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-sm z-50 flex items-end sm:items-center justify-center p-0 sm:p-4">
      <div className="bg-white rounded-t-2xl sm:rounded-xl max-w-md w-full shadow-2xl border border-slate-200 overflow-hidden max-h-[92vh] flex flex-col">
        <div className="p-4 border-b border-slate-200 flex items-center justify-between shrink-0">
          <h3 className="font-bold text-sm text-slate-900">Add expense</h3>
          <button
            type="button"
            onClick={onClose}
            className="text-slate-400 hover:text-slate-700 p-1 cursor-pointer"
            aria-label="Close"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-4 sm:p-5 space-y-4 text-sm overflow-y-auto">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Amount (Rs.)
            </label>
            <input
              type="number"
              step="0.01"
              min="0.01"
              required
              autoFocus
              placeholder="0.00"
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              className="w-full border border-slate-300 rounded-lg px-3 py-2.5 font-mono text-base text-slate-900 focus:outline-none focus:ring-2 focus:ring-slate-900"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Description
            </label>
            <input
              type="text"
              required
              placeholder="e.g. PLA filament, electricity bill"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-slate-900"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Category
            </label>
            <select
              value={categoryCode}
              onChange={(e) => setCategoryCode(e.target.value)}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm bg-white text-slate-900 focus:outline-none focus:ring-2 focus:ring-slate-900"
            >
              {EXPENSE_CATEGORIES.map((cat) => (
                <option key={cat.code} value={cat.code}>
                  {cat.code} - {cat.label}
                </option>
              ))}
            </select>
          </div>

          <p className="text-[11px] text-slate-500">
            Paid by you &middot; split equally &middot; {expenseDate}
          </p>

          <button
            type="button"
            onClick={() => setShowMore((v) => !v)}
            className="flex items-center space-x-1 text-xs font-semibold text-slate-600 hover:text-slate-900 cursor-pointer"
          >
            {showMore ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
            <span>More options</span>
          </button>

          {showMore && (
            <div className="space-y-3 pt-1 border-t border-slate-100 text-xs">
              <div>
                <label className="block font-semibold text-slate-700 mb-1">
                  Date
                </label>
                <input
                  type="date"
                  value={expenseDate}
                  onChange={(e) => setExpenseDate(e.target.value)}
                  className="w-full border border-slate-300 rounded-lg px-3 py-2 bg-white text-slate-900"
                />
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">
                  Vendor / Supplier (optional)
                </label>
                <input
                  type="text"
                  placeholder="e.g. CEB, Filament Store"
                  value={vendor}
                  onChange={(e) => setVendor(e.target.value)}
                  className="w-full border border-slate-300 rounded-lg px-3 py-2 text-slate-900"
                />
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">
                  Paid by
                </label>
                <select
                  value={payerFounderId}
                  onChange={(e) => setPayerFounderId(e.target.value)}
                  className="w-full border border-slate-300 rounded-lg px-3 py-2 bg-white text-slate-900"
                >
                  {founders.map((f) => (
                    <option key={f.id} value={f.id}>
                      {f.display_name}
                      {f.id === currentFounderId ? " (you)" : ""}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          )}

          <div className="pt-2 flex justify-end space-x-2">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 border border-slate-300 rounded-lg text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="px-4 py-2 bg-slate-900 hover:bg-slate-700 text-white rounded-lg text-xs font-bold shadow-sm disabled:opacity-50 cursor-pointer"
            >
              {submitting ? "Saving..." : "Save expense"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
