"use client";

import { useState, useEffect, useMemo } from "react";
import { X, ChevronDown, ChevronUp, Search } from "lucide-react";
import { clearAuthSession, getStoredToken } from "@/lib/auth";
import { formatLKR } from "@/lib/utils";

export interface PayableOrder {
  id: string;
  order_number: string;
  customer_name: string;
  order_type: string;
  payment_status: string;
  total_amount_lkr: string;
  paid_amount_lkr: string;
}

export interface PaymentFounder {
  id: string;
  display_name: string;
}

interface AddPaymentModalProps {
  isOpen: boolean;
  onClose: () => void;
  orders: PayableOrder[];
  founders: PaymentFounder[];
  currentFounderId: string;
  recordedByName: string;
  onSuccess: (message: string) => void;
  onError: (message: string) => void;
  onUnauthorized: () => void;
}

const PAYMENT_METHODS = ["Cash", "Bank Transfer", "Card", "Other"];

const SERVICE_TYPES = [
  { value: "3D_PRINTING", label: "3D Printing (4010)" },
  { value: "PCB_PRINTING", label: "PCB Printing (4020)" },
  { value: "ENGINEERING", label: "Engineering Services (4040)" },
  { value: "MIXED", label: "Other Revenue (4090)" },
];

function todayLocalISO(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function makeIdempotencyKey(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `pay-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

export function AddPaymentModal({
  isOpen,
  onClose,
  orders,
  founders,
  currentFounderId,
  recordedByName,
  onSuccess,
  onError,
  onUnauthorized,
}: AddPaymentModalProps) {
  const [mode, setMode] = useState<"order" | "direct">("order");
  const [orderSearch, setOrderSearch] = useState("");
  const [selectedOrderId, setSelectedOrderId] = useState("");
  const [amount, setAmount] = useState("");
  const [paymentMethod, setPaymentMethod] = useState("Cash");
  const [receivedByFounderId, setReceivedByFounderId] = useState(currentFounderId);
  const [receivedOn, setReceivedOn] = useState(todayLocalISO());
  const [showMore, setShowMore] = useState(false);
  const [idempotencyKey, setIdempotencyKey] = useState("");

  // Direct (no-order) fields
  const [customerName, setCustomerName] = useState("");
  const [description, setDescription] = useState("");
  const [serviceType, setServiceType] = useState("3D_PRINTING");

  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (isOpen) {
      setReceivedByFounderId(currentFounderId);
      setReceivedOn(todayLocalISO());
      setIdempotencyKey(makeIdempotencyKey());
      setShowMore(false);
    }
  }, [isOpen, currentFounderId]);

  const dueOrders = useMemo(() => {
    return orders
      .map((o) => {
        const total = parseFloat(o.total_amount_lkr || "0");
        const paid = parseFloat(o.paid_amount_lkr || "0");
        const remaining = Math.max(0, Math.round((total - paid) * 100) / 100);
        return { ...o, total, paid, remaining };
      })
      .filter((o) => o.remaining > 0);
  }, [orders]);

  const filteredOrders = useMemo(() => {
    const q = orderSearch.trim().toLowerCase();
    if (!q) return dueOrders;
    return dueOrders.filter(
      (o) =>
        o.order_number.toLowerCase().includes(q) ||
        o.customer_name.toLowerCase().includes(q)
    );
  }, [dueOrders, orderSearch]);

  const selectedOrder = dueOrders.find((o) => o.id === selectedOrderId) || null;

  if (!isOpen) return null;

  const handleSelectOrder = (order: (typeof dueOrders)[number]) => {
    setSelectedOrderId(order.id);
    setAmount(order.remaining.toFixed(2));
  };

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

      const collectorId = receivedByFounderId || currentFounderId;
      if (!collectorId) {
        throw new Error("Please select who received the payment.");
      }

      const headers = {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      };

      if (mode === "order") {
        if (!selectedOrder) {
          throw new Error("Please select an order with a balance due.");
        }
        const res = await fetch(`/api/v1/commercial/orders/${selectedOrder.id}/record-payment`, {
          method: "POST",
          headers,
          body: JSON.stringify({
            amount: amount.trim(),
            payment_method: paymentMethod,
            collected_by_founder_id: collectorId,
            received_on: receivedOn,
            idempotency_key: idempotencyKey || makeIdempotencyKey(),
          }),
        });
        if (res.status === 401) {
          clearAuthSession();
          onUnauthorized();
          return;
        }
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          throw new Error(err.detail || "Failed to record payment.");
        }
        onSuccess(`Recorded payment of ${formatLKR(amount)} for ${selectedOrder.order_number}.`);
      } else {
        const res = await fetch("/api/v1/commercial/payments/direct", {
          method: "POST",
          headers,
          body: JSON.stringify({
            customer_name: customerName.trim(),
            description: description.trim(),
            service_type: serviceType,
            amount: amount.trim(),
            payment_method: paymentMethod,
            collected_by_founder_id: collectorId,
            received_on: receivedOn,
            idempotency_key: idempotencyKey || makeIdempotencyKey(),
          }),
        });
        if (res.status === 401) {
          clearAuthSession();
          onUnauthorized();
          return;
        }
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          throw new Error(err.detail || "Failed to record direct payment.");
        }
        onSuccess(`Recorded payment of ${formatLKR(amount)} from ${customerName.trim()}.`);
      }

      setOrderSearch("");
      setSelectedOrderId("");
      setAmount("");
      setCustomerName("");
      setDescription("");
      setShowMore(false);
      onClose();
    } catch (err: any) {
      onError(err.message || "Could not record payment.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-sm z-50 flex items-end sm:items-center justify-center p-0 sm:p-4">
      <div className="bg-white rounded-t-2xl sm:rounded-xl max-w-md w-full shadow-2xl border border-slate-200 overflow-hidden max-h-[92vh] flex flex-col">
        <div className="p-4 border-b border-slate-200 flex items-center justify-between shrink-0">
          <h3 className="font-bold text-sm text-slate-900">Add payment</h3>
          <button
            type="button"
            onClick={onClose}
            className="text-slate-400 hover:text-slate-700 p-1 cursor-pointer"
            aria-label="Close"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-4 sm:p-5 space-y-4 text-xs overflow-y-auto">
          {/* Mode Switch */}
          <div className="grid grid-cols-2 gap-1.5 bg-slate-100 p-1 rounded-lg">
            <button
              type="button"
              onClick={() => setMode("order")}
              className={`py-1.5 rounded-md font-semibold transition cursor-pointer ${
                mode === "order" ? "bg-white text-slate-900 shadow-xs" : "text-slate-600"
              }`}
            >
              For an order
            </button>
            <button
              type="button"
              onClick={() => {
                setMode("direct");
                setSelectedOrderId("");
              }}
              className={`py-1.5 rounded-md font-semibold transition cursor-pointer ${
                mode === "direct" ? "bg-white text-slate-900 shadow-xs" : "text-slate-600"
              }`}
            >
              Payment without order
            </button>
          </div>

          {mode === "order" ? (
            <div className="space-y-2">
              <label className="block font-semibold text-slate-700">
                Select order with balance due
              </label>
              <div className="relative">
                <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  placeholder="Search by order # or customer name..."
                  value={orderSearch}
                  onChange={(e) => setOrderSearch(e.target.value)}
                  className="w-full pl-8 pr-3 py-2 border border-slate-300 rounded-lg text-xs text-slate-900"
                />
              </div>

              <div className="max-h-40 overflow-y-auto border border-slate-200 rounded-lg divide-y divide-slate-100">
                {filteredOrders.length === 0 ? (
                  <p className="p-3 text-center text-slate-400">
                    No unpaid orders match your search.
                  </p>
                ) : (
                  filteredOrders.map((order) => {
                    const active = order.id === selectedOrderId;
                    return (
                      <button
                        key={order.id}
                        type="button"
                        onClick={() => handleSelectOrder(order)}
                        className={`w-full text-left px-3 py-2 transition cursor-pointer ${
                          active ? "bg-blue-50" : "hover:bg-slate-50"
                        }`}
                      >
                        <div className="flex justify-between items-center gap-2">
                          <span className="font-mono font-bold text-slate-900">
                            {order.order_number}
                          </span>
                          <span className="font-mono font-bold text-orange-600">
                            Due {formatLKR(order.remaining)}
                          </span>
                        </div>
                        <div className="flex justify-between items-center gap-2 text-[11px] text-slate-500 mt-0.5">
                          <span className="truncate">{order.customer_name}</span>
                          <span className="shrink-0 font-mono">
                            Total {formatLKR(order.total)} · Paid {formatLKR(order.paid)}
                          </span>
                        </div>
                      </button>
                    );
                  })
                )}
              </div>

              {selectedOrder && (
                <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200 grid grid-cols-3 gap-2 text-center">
                  <div>
                    <span className="block text-[10px] text-slate-500">Total</span>
                    <span className="font-mono font-bold text-slate-900">{formatLKR(selectedOrder.total)}</span>
                  </div>
                  <div>
                    <span className="block text-[10px] text-slate-500">Paid</span>
                    <span className="font-mono font-bold text-emerald-700">{formatLKR(selectedOrder.paid)}</span>
                  </div>
                  <div>
                    <span className="block text-[10px] text-slate-500">Remaining</span>
                    <span className="font-mono font-bold text-orange-600">{formatLKR(selectedOrder.remaining)}</span>
                  </div>
                </div>
              )}
            </div>
          ) : (
            <div className="space-y-3">
              <div>
                <label className="block font-semibold text-slate-700 mb-1">
                  Customer name
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Nimal Perera"
                  value={customerName}
                  onChange={(e) => setCustomerName(e.target.value)}
                  className="w-full border border-slate-300 rounded-lg px-3 py-2 text-slate-900"
                />
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">
                  Description
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Quick PLA reprint"
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  className="w-full border border-slate-300 rounded-lg px-3 py-2 text-slate-900"
                />
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">
                  Service type
                </label>
                <select
                  value={serviceType}
                  onChange={(e) => setServiceType(e.target.value)}
                  className="w-full border border-slate-300 rounded-lg px-3 py-2 bg-white text-slate-900"
                >
                  {SERVICE_TYPES.map((st) => (
                    <option key={st.value} value={st.value}>
                      {st.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          )}

          {/* Amount & Payment Method */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block font-semibold text-slate-700 mb-1">
                Amount (Rs.)
              </label>
              <input
                type="number"
                step="0.01"
                min="0.01"
                required
                placeholder="0.00"
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                className="w-full border border-slate-300 rounded-lg px-3 py-2 font-mono text-sm text-slate-900"
              />
            </div>

            <div>
              <label className="block font-semibold text-slate-700 mb-1">
                Payment method
              </label>
              <select
                value={paymentMethod}
                onChange={(e) => setPaymentMethod(e.target.value)}
                className="w-full border border-slate-300 rounded-lg px-3 py-2 bg-white text-slate-900"
              >
                {PAYMENT_METHODS.map((pm) => (
                  <option key={pm} value={pm}>
                    {pm}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Received by */}
          <div>
            <label className="block font-semibold text-slate-700 mb-1">
              Received by
            </label>
            <select
              value={receivedByFounderId}
              onChange={(e) => setReceivedByFounderId(e.target.value)}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 bg-white text-slate-900"
            >
              {founders.map((f) => (
                <option key={f.id} value={f.id}>
                  {f.display_name}
                  {f.id === currentFounderId ? " (you)" : ""}
                </option>
              ))}
            </select>
            <p className="text-[11px] text-slate-500 mt-1">
              Recorded by: <strong>{recordedByName}</strong>
            </p>
          </div>

          {/* More options */}
          <button
            type="button"
            onClick={() => setShowMore((v) => !v)}
            className="flex items-center space-x-1 font-semibold text-slate-600 hover:text-slate-900 cursor-pointer"
          >
            {showMore ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
            <span>More options</span>
          </button>

          {showMore && (
            <div className="pt-1 border-t border-slate-100">
              <label className="block font-semibold text-slate-700 mb-1">
                Date
              </label>
              <input
                type="date"
                value={receivedOn}
                onChange={(e) => setReceivedOn(e.target.value)}
                className="w-full border border-slate-300 rounded-lg px-3 py-2 bg-white text-slate-900"
              />
            </div>
          )}

          <div className="pt-2 flex justify-end space-x-2">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 border border-slate-300 rounded-lg font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting || (mode === "order" && !selectedOrder)}
              className="px-4 py-2 bg-emerald-600 hover:bg-emerald-500 text-white rounded-lg font-bold disabled:opacity-50 cursor-pointer"
            >
              {submitting ? "Saving..." : "Save payment"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
