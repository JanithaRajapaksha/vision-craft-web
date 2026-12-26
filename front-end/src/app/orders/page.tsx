"use client";

import { useState, useEffect, useRef } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import Image from "next/image";
import { Sidebar } from "@/components/layout/sidebar";
import { Header } from "@/components/layout/header";
import { formatLKR } from "@/lib/utils";
import { buildWhatsAppUrl } from "@/lib/whatsapp";
import { downloadBlob, generateInvoicePdfBlob, sendInvoiceToWhatsApp } from "@/lib/invoice-pdf";
import { getStoredUser, getStoredToken, isFounder, AuthUser } from "@/lib/auth";
import {
  ShoppingBag,
  Clock,
  CheckCircle2,
  AlertCircle,
  RotateCw,
  Layers,
  Cpu,
  Phone,
  User as UserIcon,
  Search,
  PackageCheck,
  Truck,
  Check,
  X,
  CreditCard,
  FileText,
  Receipt,
  Printer,
  Download,
  ShieldAlert,
  ArrowRight,
  Edit,
} from "lucide-react";

interface OrderItem {
  id: string;
  order_id: string;
  slicing_job_id?: string;
  title: string;
  description?: string;
  material: string;
  layer_height_mm: string;
  filament_grams: string;
  estimated_hours: string;
  quantity: number;
  unit_price_lkr: string;
  total_price_lkr: string;
}

interface Order {
  id: string;
  order_number: string;
  order_type?: string;
  quotation_id?: string;
  client_id?: string;
  customer_name: string;
  customer_phone?: string;
  customer_email?: string;
  status: string;
  payment_status: string;
  paid_amount_lkr: string;
  payment_method?: string;
  payment_collected_by?: string;
  paid_at?: string;
  total_amount_lkr: string;
  estimated_amount_lkr?: string;
  final_amount_lkr?: string;
  price_revision_notes?: string;
  price_revisions?: any[];
  technical_details?: any;
  approved_by_partner?: string;
  invoice_id?: string;
  invoice?: Invoice;
  notes?: string;
  assigned_partner: string;
  created_at: string;
  items: OrderItem[];
}

interface QuotationItem {
  id: string;
  title: string;
  material: string;
  filament_grams?: string;
  estimated_hours?: string;
  quantity: number;
  unit_price_lkr: string;
  total_price_lkr: string;
}

interface Invoice {
  id: string;
  invoice_number: string;
  quotation_id?: string | null;
  order_id?: string | null;
  customer_name: string;
  customer_phone?: string;
  customer_email?: string;
  subtotal_lkr: string;
  discount_lkr: string;
  total_amount_lkr: string;
  status: string;
  issue_date: string;
  due_date: string;
  notes?: string;
  created_by_partner: string;
  created_at: string;
}

interface Quotation {
  id: string;
  quotation_number: string;
  customer_name: string;
  customer_phone?: string;
  customer_email?: string;
  status: string;
  subtotal_lkr: string;
  total_amount_lkr: string;
  estimated_amount_lkr: string;
  final_amount_lkr?: string;
  price_revision_notes?: string;
  technical_details?: any;
  estimate_notice: string;
  valid_until: string;
  notes?: string;
  created_by_partner: string;
  created_at: string;
  items: QuotationItem[];
  invoice?: Invoice;
}

interface FounderOption {
  id: string;
  user_id: string;
  display_name: string;
}

interface PaymentReceipt {
  id: string;
  receipt_number: string;
  collected_by_founder_id: string;
  collected_by_name?: string;
  amount: string;
  payment_method: string;
  payment_date: string;
  voided_at?: string;
  void_reason?: string;
}

export default function OrdersPage() {
  const router = useRouter();
  const [currentPartner, setCurrentPartner] = useState("Janitha");
  const [mainTab, setMainTab] = useState<"orders" | "quotations" | "invoices">("orders");
  const [accessDenied, setAccessDenied] = useState(false);
  const [currentUser, setCurrentUser] = useState<AuthUser | null>(null);

  // Orders State
  const [orders, setOrders] = useState<Order[]>([]);
  const [quotations, setQuotations] = useState<Quotation[]>([]);
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [founders, setFounders] = useState<FounderOption[]>([]);
  const [loading, setLoading] = useState(true);
  const [updatingId, setUpdatingId] = useState<string | null>(null);
  const [filterStatus, setFilterStatus] = useState<string>("ALL");
  const [filterPayment, setFilterPayment] = useState<string>("ALL");
  const [searchQuery, setSearchQuery] = useState("");

  // Payment Collection Modal State
  const [paymentModalOrder, setPaymentModalOrder] = useState<Order | null>(null);
  const [paymentAmount, setPaymentAmount] = useState<string>("");
  const [selectedCollectorId, setSelectedCollectorId] = useState<string>("");
  const [selectedMethod, setSelectedMethod] = useState<string>("Bank Transfer");
  const [paymentReceivedOn, setPaymentReceivedOn] = useState<string>(() => new Date().toISOString().slice(0, 10));
  const [paymentIdempotencyKey, setPaymentIdempotencyKey] = useState<string>("");
  const [paymentReceipts, setPaymentReceipts] = useState<PaymentReceipt[]>([]);

  // Order Technical Review Modal State
  const [selectedReviewOrder, setSelectedReviewOrder] = useState<Order | null>(null);
  const [orderRevisedAmount, setOrderRevisedAmount] = useState<string>("");
  const [orderRevisionNotes, setOrderRevisionNotes] = useState<string>("");
  const [orderRevisionSubmitting, setOrderRevisionSubmitting] = useState(false);

  // Price Revision Modal State (Quotations)
  const [revisionQuote, setRevisionQuote] = useState<Quotation | null>(null);
  const [revisedAmount, setRevisedAmount] = useState("");
  const [revisionNotes, setRevisionNotes] = useState("");
  const [revisionSubmitting, setRevisionSubmitting] = useState(false);

  // Invoice Inspection Modal
  const [viewInvoice, setViewInvoice] = useState<Invoice | null>(null);
  const invoiceSheetRef = useRef<HTMLDivElement | null>(null);
  const [invoicePdfBusy, setInvoicePdfBusy] = useState(false);
  const [invoiceShareHint, setInvoiceShareHint] = useState<string | null>(null);

  // Issue Final Invoice Modal (with discount support for orders > Rs. 10,000)
  const [issueInvoiceTarget, setIssueInvoiceTarget] = useState<{
    type: "order" | "quotation";
    id: string;
    ref: string;
    customerName: string;
    subtotal: number;
  } | null>(null);
  const [invoiceDiscountInput, setInvoiceDiscountInput] = useState<string>("0");
  const [invoiceIssueNotes, setInvoiceIssueNotes] = useState<string>("");
  const [invoiceIssuing, setInvoiceIssuing] = useState(false);

  useEffect(() => {
    const user = getStoredUser();
    const token = getStoredToken();

    if (!token || !user) {
      router.push("/login?redirect=/orders");
      return;
    }

    if (!isFounder(user)) {
      setAccessDenied(true);
      setLoading(false);
      return;
    }

    setCurrentUser(user);
    fetchAllData();
  }, [router]);

  const fetchAllData = async () => {
    setLoading(true);
    const token = getStoredToken();
    const headers = { Authorization: `Bearer ${token}` };

    try {
      // 1. Orders
      const ordRes = await fetch("/api/v1/commercial/orders?limit=100", { headers });
      if (ordRes.ok) setOrders(await ordRes.json());

      // 2. Quotations
      const quoRes = await fetch("/api/v1/commercial/quotations?limit=100", { headers });
      if (quoRes.ok) setQuotations(await quoRes.json());

      // 3. Invoices
      const invRes = await fetch("/api/v1/commercial/invoices?limit=100", { headers });
      if (invRes.ok) setInvoices(await invRes.json());

      // 4. Founders (for strict collected_by_founder_id selection)
      const fRes = await fetch("/api/v1/founders", { headers });
      if (fRes.ok) {
        const fData: FounderOption[] = await fRes.json();
        setFounders(fData);
        if (fData.length > 0 && !selectedCollectorId) {
          setSelectedCollectorId(fData[0].id);
        }
      }
    } catch (err) {
      console.error("Failed to load commercial data:", err);
    } finally {
      setLoading(false);
    }
  };

  const openPaymentModal = async (order: Order, balance: number) => {
    setPaymentModalOrder(order);
    setPaymentAmount(balance.toFixed(2));
    setPaymentReceivedOn(new Date().toISOString().slice(0, 10));
    setPaymentIdempotencyKey(
      typeof crypto !== "undefined" && crypto.randomUUID
        ? crypto.randomUUID()
        : `pay-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`
    );
    if (!selectedCollectorId && founders.length > 0) {
      const me = founders.find((f) => f.user_id === currentUser?.id);
      setSelectedCollectorId(me ? me.id : founders[0].id);
    }
    try {
      const token = getStoredToken();
      const res = await fetch(`/api/v1/commercial/orders/${order.id}/payments`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.ok) setPaymentReceipts(await res.json());
      else setPaymentReceipts([]);
    } catch {
      setPaymentReceipts([]);
    }
  };

  const handleVoidReceipt = async (receiptId: string) => {
    const reason = prompt("Enter reason to void this payment receipt:");
    if (!reason || reason.trim().length < 2) return;
    try {
      const token = getStoredToken();
      const res = await fetch(`/api/v1/commercial/payments/${receiptId}/void`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ reason: reason.trim() }),
      });
      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || "Failed to void receipt.");
      }
      const updated: Order = await res.json();
      setOrders((prev) => prev.map((o) => (o.id === updated.id ? updated : o)));
      setPaymentModalOrder(updated);
      const rcptRes = await fetch(`/api/v1/commercial/orders/${updated.id}/payments`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (rcptRes.ok) setPaymentReceipts(await rcptRes.json());
      fetchAllData();
    } catch (err: any) {
      alert(err.message || "Could not void payment.");
    }
  };

  // Update Production Status
  const handleUpdateStatus = async (orderId: string, newStatus: string) => {
    setUpdatingId(orderId);
    try {
      const token = getStoredToken();
      const res = await fetch(`/api/v1/commercial/orders/${orderId}/status`, {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ status: newStatus }),
      });
      if (!res.ok) throw new Error("Failed to update status.");
      const updated: Order = await res.json();
      setOrders((prev) => prev.map((o) => (o.id === orderId ? updated : o)));
    } catch (err: any) {
      alert(err.message || "Could not update order status.");
    } finally {
      setUpdatingId(null);
    }
  };

  // Submit Payment Collection (Supports Partial & Full Payments via Shared Events)
  const handleSubmitPayment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!paymentModalOrder) return;
    if (!selectedCollectorId) {
      alert("Please select the founder who collected the payment.");
      return;
    }
    setUpdatingId(paymentModalOrder.id);
    try {
      const token = getStoredToken();
      const res = await fetch(`/api/v1/commercial/orders/${paymentModalOrder.id}/record-payment`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          amount: paymentAmount.trim(),
          collected_by_founder_id: selectedCollectorId,
          payment_method: selectedMethod,
          received_on: paymentReceivedOn,
          idempotency_key: paymentIdempotencyKey,
        }),
      });
      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || "Failed to record payment.");
      }
      const updated: Order = await res.json();
      setOrders((prev) => prev.map((o) => (o.id === paymentModalOrder.id ? updated : o)));
      setPaymentModalOrder(null);
      setPaymentReceipts([]);
      fetchAllData();
    } catch (err: any) {
      alert(err.message || "Failed to record payment.");
    } finally {
      setUpdatingId(null);
    }
  };

  const handleOpenOrderReview = (order: Order) => {
    setSelectedReviewOrder(order);
    setOrderRevisedAmount(order.final_amount_lkr || order.total_amount_lkr);
    setOrderRevisionNotes(order.price_revision_notes || "");
  };

  const handleReviseOrderPrice = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedReviewOrder) return;
    setOrderRevisionSubmitting(true);
    try {
      const token = getStoredToken();
      const res = await fetch(`/api/v1/commercial/orders/${selectedReviewOrder.id}/revise-price`, {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          final_amount_lkr: parseFloat(orderRevisedAmount),
          price_revision_notes: orderRevisionNotes.trim() || undefined,
        }),
      });
      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || "Failed to revise order price");
      }
      const updated: Order = await res.json();
      setSelectedReviewOrder(updated);
      setOrders((prev) => prev.map((o) => (o.id === updated.id ? updated : o)));
      alert("Order price revised! The revised amount must be approved by the customer before invoicing.");
    } catch (err: any) {
      alert("Error: " + err.message);
    } finally {
      setOrderRevisionSubmitting(false);
    }
  };

  const handleGenerateOrderInvoice = (orderId: string) => {
    const order = orders.find((o) => o.id === orderId) || (selectedReviewOrder?.id === orderId ? selectedReviewOrder : null);
    const subtotal = order ? parseFloat(order.final_amount_lkr || order.total_amount_lkr || "0") : 0;
    setInvoiceDiscountInput("0");
    setInvoiceIssueNotes(order?.notes || "");
    setIssueInvoiceTarget({
      type: "order",
      id: orderId,
      ref: order?.order_number || orderId,
      customerName: order?.customer_name || "Customer",
      subtotal: isNaN(subtotal) ? 0 : subtotal,
    });
  };

  // Submit Price Revision
  const handleRevisePriceSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!revisionQuote) return;
    setRevisionSubmitting(true);
    try {
      const token = getStoredToken();
      const res = await fetch(`/api/v1/commercial/quotations/${revisionQuote.id}/revise-price`, {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          final_amount_lkr: parseFloat(revisedAmount),
          price_revision_notes: revisionNotes.trim() || undefined,
        }),
      });
      if (!res.ok) throw new Error("Failed to revise quotation price.");
      const updatedQuote: Quotation = await res.json();
      setQuotations((prev) => prev.map((q) => (q.id === revisionQuote.id ? updatedQuote : q)));
      setRevisionQuote(null);
    } catch (err: any) {
      alert(err.message || "Could not revise price.");
    } finally {
      setRevisionSubmitting(false);
    }
  };

  // Generate Official Invoice from Confirmed Quote
  const handleGenerateInvoice = (quotationId: string) => {
    const quote = quotations.find((q) => q.id === quotationId);
    const subtotal = quote ? parseFloat(quote.final_amount_lkr || quote.total_amount_lkr || "0") : 0;
    setInvoiceDiscountInput("0");
    setInvoiceIssueNotes(quote?.notes || "");
    setIssueInvoiceTarget({
      type: "quotation",
      id: quotationId,
      ref: quote?.quotation_number || quotationId,
      customerName: quote?.customer_name || "Customer",
      subtotal: isNaN(subtotal) ? 0 : subtotal,
    });
  };

  const handleConfirmIssueInvoice = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!issueInvoiceTarget) return;

    const canDiscount = issueInvoiceTarget.subtotal > 10000;
    const rawDiscount = canDiscount ? parseFloat(invoiceDiscountInput || "0") : 0;
    if (isNaN(rawDiscount) || rawDiscount < 0) {
      alert("Discount must be 0 or a positive amount.");
      return;
    }
    if (rawDiscount > 0 && !canDiscount) {
      alert("Discounts can only be issued for orders above Rs. 10,000.00.");
      return;
    }
    if (rawDiscount >= issueInvoiceTarget.subtotal) {
      alert("Discount must be less than the order subtotal.");
      return;
    }

    setInvoiceIssuing(true);
    setUpdatingId(issueInvoiceTarget.id);
    try {
      const token = getStoredToken();
      const url =
        issueInvoiceTarget.type === "order"
          ? `/api/v1/commercial/orders/${issueInvoiceTarget.id}/generate-invoice`
          : `/api/v1/commercial/quotations/${issueInvoiceTarget.id}/generate-invoice`;
      const res = await fetch(url, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          due_days: 14,
          discount_lkr: rawDiscount,
          notes: invoiceIssueNotes.trim() || undefined,
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to generate official invoice.");
      }
      const inv: Invoice = await res.json();
      setInvoices((prev) => [inv, ...prev]);
      await fetchAllData();
      if (issueInvoiceTarget.type === "order" && selectedReviewOrder && selectedReviewOrder.id === issueInvoiceTarget.id) {
        setSelectedReviewOrder({
          ...selectedReviewOrder,
          invoice_id: inv.id,
          invoice: inv,
          total_amount_lkr: inv.total_amount_lkr,
          final_amount_lkr: inv.total_amount_lkr,
        });
      }
      setIssueInvoiceTarget(null);
      setViewInvoice(inv);
    } catch (err: any) {
      alert(err.message || "Invoice generation failed.");
    } finally {
      setInvoiceIssuing(false);
      setUpdatingId(null);
    }
  };

  if (accessDenied) {
    return (
      <div className="min-h-screen bg-slate-900 flex items-center justify-center p-4">
        <div className="max-w-md w-full bg-slate-800 border border-slate-700 rounded-xl p-8 text-center text-white shadow-2xl">
          <div className="w-16 h-16 bg-red-500/20 text-red-400 rounded-full flex items-center justify-center mx-auto mb-4">
            <ShieldAlert className="w-8 h-8" />
          </div>
          <h2 className="text-2xl font-bold mb-2">Access Restricted</h2>
          <p className="text-slate-400 text-sm mb-6">
            Production Orders & Commercial Management is reserved exclusively for VisionCraft Co-Founders.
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

  // Filtered orders
  const filteredOrders = orders.filter((o) => {
    const matchesStatus = filterStatus === "ALL" || o.status === filterStatus;
    const matchesPayment =
      filterPayment === "ALL" ||
      (filterPayment === "PAID" && o.payment_status === "PAID") ||
      (filterPayment === "UNPAID" && o.payment_status !== "PAID");
    const matchesSearch =
      searchQuery === "" ||
      o.order_number.toLowerCase().includes(searchQuery.toLowerCase()) ||
      o.customer_name.toLowerCase().includes(searchQuery.toLowerCase());
    return matchesStatus && matchesPayment && matchesSearch;
  });

  return (
    <div className="flex min-h-screen lg:h-screen lg:overflow-hidden bg-slate-100 font-sans">
      <Sidebar />

      <div className="flex-1 flex flex-col min-w-0 lg:h-screen lg:overflow-hidden">
        <Header currentPartner={currentPartner} />

        {/* Studio Subheader Toolbar */}
        <div className="bg-white border-b border-slate-200 px-4 sm:px-6 py-3.5 flex flex-wrap items-center justify-between gap-3 shrink-0">
          <div className="flex items-center space-x-3">
            <div className="p-2 bg-slate-900 text-white rounded-lg shadow-sm">
              <ShoppingBag className="w-5 h-5 text-emerald-400" />
            </div>
            <div>
              <h1 className="text-base font-bold text-slate-900 tracking-tight">
                Orders &amp; Quotes
              </h1>
              <p className="text-xs text-slate-500">
                Set prices, issue invoices, record payments, and track delivery
              </p>
            </div>
          </div>

          <div className="flex items-center space-x-2">
            <button
              type="button"
              onClick={fetchAllData}
              disabled={loading}
              className="flex items-center space-x-1.5 px-3 py-1.5 bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-semibold rounded-lg border border-slate-200 transition-colors cursor-pointer"
            >
              <RotateCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
              <span>Refresh</span>
            </button>
            <Link
              href="/3d-printing"
              className="flex items-center space-x-1.5 px-3 py-1.5 bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold rounded-lg shadow-sm transition-all"
            >
              <Layers className="w-3.5 h-3.5" />
              <span>New 3D Print</span>
            </Link>
          </div>
        </div>

        {/* Main Section Navigation Tabs */}
        <div className="bg-slate-50 border-b border-slate-200 px-4 sm:px-6 flex space-x-5 overflow-x-auto text-xs sm:text-sm font-semibold shrink-0">
          <button
            onClick={() => setMainTab("orders")}
            className={`py-3 flex items-center space-x-2 border-b-2 cursor-pointer transition whitespace-nowrap ${
              mainTab === "orders"
                ? "border-blue-600 text-blue-600 font-bold"
                : "border-transparent text-slate-500 hover:text-slate-900"
            }`}
          >
            <ShoppingBag className="w-4 h-4" />
            <span>Orders ({orders.length})</span>
          </button>

          <button
            onClick={() => setMainTab("quotations")}
            className={`py-3 flex items-center space-x-2 border-b-2 cursor-pointer transition whitespace-nowrap ${
              mainTab === "quotations"
                ? "border-blue-600 text-blue-600 font-bold"
                : "border-transparent text-slate-500 hover:text-slate-900"
            }`}
          >
            <FileText className="w-4 h-4" />
            <span>Quotes ({quotations.length})</span>
          </button>

          <button
            onClick={() => setMainTab("invoices")}
            className={`py-3 flex items-center space-x-2 border-b-2 cursor-pointer transition whitespace-nowrap ${
              mainTab === "invoices"
                ? "border-blue-600 text-blue-600 font-bold"
                : "border-transparent text-slate-500 hover:text-slate-900"
            }`}
          >
            <Receipt className="w-4 h-4" />
            <span>Invoices ({invoices.length})</span>
          </button>
        </div>

        {/* TAB 1: PRODUCTION ORDERS */}
        {mainTab === "orders" && (
          <div className="flex-1 flex flex-col min-h-0 overflow-hidden">
            {/* Filter Toolbar */}
            <div className="px-6 py-3 bg-white border-b border-slate-200 flex flex-wrap items-center justify-between gap-3 shrink-0">
              <div className="flex items-center space-x-2 text-xs">
                {["ALL", "QUEUED", "COMPLETED", "DELIVERED"].map((st) => (
                  <button
                    key={st}
                    onClick={() => setFilterStatus(st)}
                    className={`px-3 py-1.5 rounded-lg border text-xs font-semibold cursor-pointer ${
                      filterStatus === st
                        ? "bg-slate-900 text-white border-slate-900"
                        : "bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100"
                    }`}
                  >
                    {st === "ALL" ? `All (${orders.length})` : st}
                  </button>
                ))}
              </div>

              <div className="relative w-64">
                <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  placeholder="Search orders..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="w-full pl-8 pr-3 py-1 text-xs border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                />
              </div>
            </div>

            {/* Orders Table */}
            <div className="flex-1 overflow-y-auto p-4 sm:p-6">
              {filteredOrders.length === 0 ? (
                <div className="bg-white rounded-xl border border-slate-200 p-12 text-center text-slate-500">
                  <ShoppingBag className="w-8 h-8 text-slate-300 mx-auto mb-2" />
                  <span className="text-xs font-semibold">No matching production orders</span>
                </div>
              ) : (
                <div className="bg-white rounded-xl border border-slate-200 overflow-x-auto shadow-sm">
                  <table className="w-full min-w-[900px] text-left text-xs">
                    <thead className="bg-slate-50 text-slate-600 uppercase text-[10px] tracking-wider border-b border-slate-200 font-bold">
                      <tr>
                        <th className="py-3 px-4">Order # & Type</th>
                        <th className="py-3 px-4">Customer</th>
                        <th className="py-3 px-4">Job Item</th>
                        <th className="py-3 px-4">Payment Information</th>
                        <th className="py-3 px-4 text-center">Status</th>
                        <th className="py-3 px-4 text-center">Production Actions</th>
                        <th className="py-3 px-4 text-right">Technical Review</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {filteredOrders.map((order) => {
                        const total = parseFloat(order.total_amount_lkr) || 0;
                        const paid = parseFloat(order.paid_amount_lkr || "0") || 0;
                        const balance = Math.max(0, total - paid);
                        const isPCB = order.order_type === "PCB_PRINTING";

                        return (
                          <tr key={order.id} className="hover:bg-slate-50/80 transition">
                            <td className="py-3 px-4">
                              <span className="font-mono font-bold text-slate-900 block">
                                {order.order_number}
                              </span>
                              <span className={`inline-block px-1.5 py-0.5 rounded text-[10px] font-bold mt-0.5 ${
                                isPCB
                                  ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                                  : "bg-blue-50 text-blue-700 border border-blue-200"
                              }`}>
                                {isPCB ? "PCB CNC Milling" : "3D Printing"}
                              </span>
                            </td>

                            <td className="py-3 px-4">
                              <span className="font-bold text-slate-900 block">{order.customer_name}</span>
                              <span className="text-[10px] text-slate-400 block">{order.customer_phone || order.customer_email || "No contact"}</span>
                            </td>

                            <td className="py-3 px-4">
                              <span className="truncate block max-w-[180px] font-medium text-slate-800">
                                {order.items[0]?.title || "Custom Job"}
                              </span>
                              <span className="text-[10px] text-slate-500">
                                Qty: {order.items[0]?.quantity || 1} • {order.items[0]?.material || "Standard"}
                              </span>
                            </td>

                            {/* Payment Information */}
                            <td className="py-3 px-4">
                              <div className="space-y-1">
                                <div className="flex items-center space-x-2">
                                  <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                                    order.payment_status === "PAID"
                                      ? "bg-emerald-100 text-emerald-800 border border-emerald-200"
                                      : order.payment_status === "PARTIALLY_PAID"
                                      ? "bg-amber-100 text-amber-800 border border-amber-200"
                                      : "bg-rose-100 text-rose-800 border border-rose-200"
                                  }`}>
                                    {order.payment_status}
                                  </span>
                                  {order.payment_status !== "PAID" && total > 0 && (
                                    <button
                                      type="button"
                                      onClick={() => openPaymentModal(order, balance)}
                                      className="px-2 py-0.5 bg-blue-600 hover:bg-blue-500 text-white rounded text-[10px] font-bold cursor-pointer"
                                    >
                                      Record Payment
                                    </button>
                                  )}
                                  {total <= 0 && (
                                    <span className="text-[10px] font-semibold text-amber-700 bg-amber-50 border border-amber-200 px-1.5 py-0.5 rounded">
                                      Set final price first
                                    </span>
                                  )}
                                </div>

                                <div className="text-[11px] font-mono">
                                  <span className="text-slate-500">Total: </span>
                                  <strong className="text-slate-900">{formatLKR(total.toFixed(2))}</strong>
                                  <span className="mx-1 text-slate-300">|</span>
                                  <span className="text-slate-500">Paid: </span>
                                  <span className="text-emerald-700 font-semibold">{formatLKR(paid.toFixed(2))}</span>
                                  {balance > 0 && (
                                    <>
                                      <span className="mx-1 text-slate-300">|</span>
                                      <span className="text-slate-500">Due: </span>
                                      <span className="text-rose-700 font-bold">{formatLKR(balance.toFixed(2))}</span>
                                    </>
                                  )}
                                </div>

                                {order.payment_collected_by && (
                                  <div className="text-[10px] text-slate-500">
                                    Collector: <strong className="text-slate-800">{order.payment_collected_by}</strong> ({order.payment_method || "Cash"})
                                    {order.paid_at && (
                                      <span className="text-slate-400 ml-1">
                                        • {new Date(order.paid_at).toLocaleDateString()}
                                      </span>
                                    )}
                                  </div>
                                )}
                              </div>
                            </td>

                            {/* Status */}
                            <td className="py-3 px-4 text-center">
                              <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                                order.status === "COMPLETED"
                                  ? "bg-emerald-50 text-emerald-800 border border-emerald-200"
                                  : order.status === "DELIVERED"
                                  ? "bg-slate-100 text-slate-700 border border-slate-200"
                                  : "bg-amber-50 text-amber-800 border border-amber-200"
                              }`}>
                                {order.status}
                              </span>
                            </td>

                            {/* Button-Based Production Actions */}
                            <td className="py-3 px-4 text-center">
                              <div className="flex items-center justify-center space-x-1.5">
                                {order.status === "QUEUED" && (
                                  <>
                                    <button
                                      type="button"
                                      disabled={updatingId === order.id}
                                      onClick={() => handleUpdateStatus(order.id, "COMPLETED")}
                                      className="px-2.5 py-1 bg-emerald-600 hover:bg-emerald-500 text-white rounded text-[10px] font-bold flex items-center space-x-1 shadow-xs transition cursor-pointer"
                                    >
                                      <CheckCircle2 className="w-3 h-3" />
                                      <span>{isPCB ? "Done Milling" : "Done Printing"}</span>
                                    </button>

                                    <button
                                      type="button"
                                      disabled
                                      className="px-2.5 py-1 bg-slate-100 text-slate-400 rounded text-[10px] font-bold flex items-center space-x-1 cursor-not-allowed border border-slate-200"
                                      title="Complete production first before delivery"
                                    >
                                      <Truck className="w-3 h-3" />
                                      <span>Delivered</span>
                                    </button>
                                  </>
                                )}

                                {order.status === "COMPLETED" && (
                                  <button
                                    type="button"
                                    disabled={updatingId === order.id}
                                    onClick={() => handleUpdateStatus(order.id, "DELIVERED")}
                                    className="px-3 py-1 bg-blue-600 hover:bg-blue-500 text-white rounded text-[10px] font-bold flex items-center space-x-1 shadow-xs transition cursor-pointer"
                                  >
                                    <Truck className="w-3 h-3" />
                                    <span>Delivered</span>
                                  </button>
                                )}

                                {order.status === "DELIVERED" && (
                                  <span className="text-[10px] font-bold text-emerald-700 bg-emerald-50 px-2.5 py-1 rounded border border-emerald-200 flex items-center space-x-1">
                                    <Check className="w-3 h-3" />
                                    <span>Delivered</span>
                                  </span>
                                )}
                              </div>
                            </td>

                            {/* Review & Price Revision */}
                            <td className="py-3 px-4 text-right">
                              <button
                                type="button"
                                onClick={() => handleOpenOrderReview(order)}
                                className="px-2.5 py-1 bg-slate-900 hover:bg-slate-800 text-white rounded text-[10px] font-bold flex items-center space-x-1 ml-auto cursor-pointer"
                              >
                                <span>Review & Price</span>
                                <ArrowRight className="w-3 h-3" />
                              </button>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        )}

        {/* TAB 2: QUOTATIONS & TECHNICAL REVIEW */}
        {mainTab === "quotations" && (
          <div className="flex-1 overflow-y-auto p-4 sm:p-6">
            <div className="mb-4 bg-amber-50 border border-amber-200 rounded-xl p-3 text-amber-900 text-xs flex items-center space-x-2">
              <AlertCircle className="w-4 h-4 text-amber-600 shrink-0" />
              <span>
                <strong>Note:</strong> Set the final price before issuing an invoice. Discounts apply to orders above Rs. 10,000.
              </span>
            </div>

            <div className="bg-white rounded-xl border border-slate-200 overflow-x-auto shadow-sm">
              <table className="w-full min-w-[820px] text-left text-xs">
                <thead className="bg-slate-50 text-slate-600 uppercase text-[10px] tracking-wider border-b border-slate-200 font-bold">
                  <tr>
                    <th className="py-3 px-4">Quote #</th>
                    <th className="py-3 px-4">Customer</th>
                    <th className="py-3 px-4">Items Requested</th>
                    <th className="py-3 px-4 text-right">Suggested (Internal)</th>
                    <th className="py-3 px-4 text-right">Final Price (LKR)</th>
                    <th className="py-3 px-4 text-center">Status</th>
                    <th className="py-3 px-4 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {quotations.map((quote) => (
                    <tr key={quote.id} className="hover:bg-slate-50/80 transition">
                      <td className="py-3 px-4 font-mono font-bold text-blue-700">
                        {quote.quotation_number}
                      </td>
                      <td className="py-3 px-4">
                        <strong className="text-slate-900 block">{quote.customer_name}</strong>
                        <span className="text-[10px] text-slate-400 block">{quote.customer_email || quote.customer_phone || ""}</span>
                      </td>
                      <td className="py-3 px-4">
                        <span className="font-medium text-slate-800 block truncate max-w-[220px]">
                          {quote.technical_details?.cad_filename || quote.items[0]?.title}
                        </span>
                        <span className="text-[10px] text-slate-500 block">
                          {quote.items[0]?.material || quote.technical_details?.material} · Qty {quote.items[0]?.quantity || 1}
                          {(quote.technical_details?.filament_grams || quote.items[0]?.filament_grams) &&
                            ` · ${quote.technical_details?.filament_grams || quote.items[0]?.filament_grams} g`}
                          {quote.technical_details?.estimated_duration_formatted &&
                            ` · ${quote.technical_details.estimated_duration_formatted}`}
                        </span>
                      </td>
                      <td className="py-3 px-4 text-right font-mono text-amber-800">
                        {quote.technical_details?.suggested_price_lkr
                          ? formatLKR(quote.technical_details.suggested_price_lkr)
                          : parseFloat(quote.estimated_amount_lkr || "0") > 0
                          ? formatLKR(quote.estimated_amount_lkr)
                          : "—"}
                      </td>
                      <td className="py-3 px-4 text-right font-mono font-bold text-slate-900">
                        {quote.final_amount_lkr ? formatLKR(quote.final_amount_lkr) : "—"}
                      </td>
                      <td className="py-3 px-4 text-center">
                        <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                          quote.status === "INVOICED"
                            ? "bg-emerald-100 text-emerald-800 border border-emerald-200"
                            : quote.status === "CONFIRMED"
                            ? "bg-blue-100 text-blue-800"
                            : quote.status === "PRICE_REVISED"
                            ? "bg-amber-100 text-amber-800"
                            : "bg-slate-100 text-slate-700"
                        }`}>
                          {quote.status}
                        </span>
                      </td>
                      <td className="py-3 px-4 text-right space-x-2">
                        {/* Revise Price Button */}
                        {quote.status !== "INVOICED" && (
                          <button
                            type="button"
                            onClick={() => {
                              setRevisionQuote(quote);
                              setRevisedAmount(
                                quote.final_amount_lkr ||
                                  quote.technical_details?.suggested_price_lkr ||
                                  (parseFloat(quote.estimated_amount_lkr || "0") > 0 ? quote.estimated_amount_lkr : "")
                              );
                              setRevisionNotes(quote.price_revision_notes || "");
                            }}
                            className="px-2.5 py-1 bg-slate-100 hover:bg-slate-200 text-slate-800 rounded font-semibold text-[11px] cursor-pointer"
                          >
                            {quote.final_amount_lkr ? "Revise Price" : "Set Final Price"}
                          </button>
                        )}

                        {/* Issue Final Invoice */}
                        {quote.status === "INVOICED" && quote.invoice ? (
                          <button
                            type="button"
                            onClick={() => setViewInvoice(quote.invoice!)}
                            className="px-2.5 py-1 bg-blue-600 hover:bg-blue-500 text-white rounded font-bold text-[11px] cursor-pointer shadow-xs"
                          >
                            View {quote.invoice.invoice_number}
                          </button>
                        ) : !quote.final_amount_lkr && parseFloat(quote.total_amount_lkr || "0") <= 0 ? (
                          <span
                            className="inline-block px-2 py-1 bg-slate-100 text-slate-500 border border-slate-200 rounded font-semibold text-[10px]"
                            title="Set the final price before issuing an invoice."
                          >
                            Set price first
                          </span>
                        ) : (
                          <button
                            type="button"
                            onClick={() => handleGenerateInvoice(quote.id)}
                            className="px-2.5 py-1 bg-emerald-600 hover:bg-emerald-500 text-white rounded font-bold text-[11px] cursor-pointer shadow-xs"
                          >
                            Issue Invoice
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* TAB 3: OFFICIAL INVOICES */}
        {mainTab === "invoices" && (
          <div className="flex-1 overflow-y-auto p-6">
            <div className="bg-white rounded-xl border border-slate-200 overflow-hidden shadow-sm">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-slate-600 uppercase text-[10px] tracking-wider border-b border-slate-200 font-bold">
                  <tr>
                    <th className="py-3 px-4">Invoice #</th>
                    <th className="py-3 px-4">Customer</th>
                    <th className="py-3 px-4">Issue Date</th>
                    <th className="py-3 px-4">Due Date</th>
                    <th className="py-3 px-4 text-right">Total Amount (LKR)</th>
                    <th className="py-3 px-4 text-center">Status</th>
                    <th className="py-3 px-4 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {invoices.map((inv) => (
                    <tr key={inv.id} className="hover:bg-slate-50/80 transition">
                      <td className="py-3 px-4 font-mono font-bold text-emerald-700">
                        {inv.invoice_number}
                      </td>
                      <td className="py-3 px-4">
                        <strong className="text-slate-900 block">{inv.customer_name}</strong>
                        <span className="text-[10px] text-slate-400 block">{inv.customer_email || ""}</span>
                      </td>
                      <td className="py-3 px-4 text-slate-600">
                        {new Date(inv.issue_date).toLocaleDateString()}
                      </td>
                      <td className="py-3 px-4 text-slate-600">
                        {new Date(inv.due_date).toLocaleDateString()}
                      </td>
                      <td className="py-3 px-4 text-right font-mono font-bold text-slate-900">
                        {formatLKR(inv.total_amount_lkr)}
                      </td>
                      <td className="py-3 px-4 text-center">
                        <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                          inv.status === "PAID"
                            ? "bg-emerald-100 text-emerald-800"
                            : "bg-amber-100 text-amber-800"
                        }`}>
                          {inv.status}
                        </span>
                      </td>
                      <td className="py-3 px-4 text-right">
                        <button
                          type="button"
                          onClick={() => setViewInvoice(inv)}
                          className="px-3 py-1 bg-slate-900 hover:bg-slate-800 text-white rounded text-xs font-bold cursor-pointer"
                        >
                          View / Print
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>

      {/* Modal: Price Revision */}
      {revisionQuote && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 backdrop-blur-sm p-4 animate-in fade-in">
          <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 w-full max-w-md overflow-hidden">
            <div className="bg-slate-900 px-5 py-4 text-white flex items-center justify-between">
              <div>
                <h3 className="text-sm font-bold">Revise Quotation Price</h3>
                <p className="text-[11px] text-slate-400">{revisionQuote.quotation_number} • {revisionQuote.customer_name}</p>
              </div>
              <button onClick={() => setRevisionQuote(null)} className="text-slate-400 hover:text-white cursor-pointer">
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleRevisePriceSubmit} className="p-5 space-y-4 text-xs">
              {/* Founders-only request details & suggested price from grams */}
              <div className="bg-slate-50 border border-slate-200 rounded-xl p-3 space-y-1.5 text-[11px]">
                <div className="flex justify-between">
                  <span className="text-slate-500">File</span>
                  <strong className="text-slate-900 truncate max-w-[240px]">
                    {revisionQuote.technical_details?.cad_filename || revisionQuote.items[0]?.title}
                  </strong>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Material / Quantity</span>
                  <strong className="text-slate-900">
                    {revisionQuote.technical_details?.material || revisionQuote.items[0]?.material} · {revisionQuote.items[0]?.quantity || 1} pcs
                  </strong>
                </div>
                {(revisionQuote.technical_details?.filament_grams || revisionQuote.items[0]?.filament_grams) && (
                  <div className="flex justify-between">
                    <span className="text-slate-500">Estimated Weight</span>
                    <strong className="font-mono text-slate-900">
                      {revisionQuote.technical_details?.filament_grams || revisionQuote.items[0]?.filament_grams} g
                    </strong>
                  </div>
                )}
                {revisionQuote.technical_details?.estimated_duration_formatted && (
                  <div className="flex justify-between">
                    <span className="text-slate-500">Print Time</span>
                    <strong className="font-mono text-slate-900">
                      {revisionQuote.technical_details.estimated_duration_formatted}
                    </strong>
                  </div>
                )}
                {revisionQuote.technical_details?.suggested_price_lkr && (
                  <div className="flex justify-between pt-1.5 border-t border-slate-200 text-amber-900">
                    <span className="font-semibold">Suggested Price (founders only)</span>
                    <strong className="font-mono">
                      {formatLKR(revisionQuote.technical_details.suggested_price_lkr)}
                    </strong>
                  </div>
                )}
              </div>

              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1">
                  Final Amount (LKR)
                </label>
                <input
                  type="number"
                  step="0.01"
                  required
                  value={revisedAmount}
                  onChange={(e) => setRevisedAmount(e.target.value)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg font-mono font-bold text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
                />
              </div>

              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1">
                  Price Revision Explanation / Technical Notes
                </label>
                <textarea
                  rows={3}
                  placeholder="e.g. Adjusted after 3D slicer toolpath review for thin-wall supports and extra milling time..."
                  value={revisionNotes}
                  onChange={(e) => setRevisionNotes(e.target.value)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-blue-500 focus:outline-none"
                />
              </div>

              <div className="flex justify-end space-x-2 pt-2">
                <button
                  type="button"
                  onClick={() => setRevisionQuote(null)}
                  className="px-4 py-2 border border-slate-300 rounded-lg font-semibold cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={revisionSubmitting}
                  className="px-5 py-2 bg-blue-600 hover:bg-blue-500 text-white rounded-lg font-bold cursor-pointer disabled:opacity-50"
                >
                  {revisionSubmitting ? "Updating..." : "Save Revision"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal: Issue Final Invoice (with Discount support for orders > Rs. 10,000) */}
      {issueInvoiceTarget && (() => {
        const canDiscount = issueInvoiceTarget.subtotal > 10000;
        const parsedDiscount = canDiscount ? Math.max(0, parseFloat(invoiceDiscountInput || "0") || 0) : 0;
        const grandTotalPreview = Math.max(0, issueInvoiceTarget.subtotal - parsedDiscount);
        return (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/70 backdrop-blur-sm p-4 animate-in fade-in">
            <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 w-full max-w-md overflow-hidden">
              <div className="bg-slate-900 px-6 py-4 text-white flex items-center justify-between">
                <h3 className="text-sm font-bold">Issue Final Invoice</h3>
                <button
                  type="button"
                  onClick={() => setIssueInvoiceTarget(null)}
                  className="text-slate-400 hover:text-white cursor-pointer"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>
              <form onSubmit={handleConfirmIssueInvoice} className="p-6 space-y-4 text-xs text-slate-800">
                <div className="p-3 bg-slate-50 border border-slate-200 rounded-xl space-y-1">
                  <div className="flex justify-between">
                    <span className="text-slate-500">Reference</span>
                    <span className="font-mono font-bold text-slate-900">{issueInvoiceTarget.ref}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500">Customer</span>
                    <span className="font-bold text-slate-900">{issueInvoiceTarget.customerName}</span>
                  </div>
                  <div className="flex justify-between pt-1 border-t border-slate-200">
                    <span className="text-slate-600 font-semibold">Subtotal (LKR)</span>
                    <span className="font-mono font-bold text-slate-900">{formatLKR(issueInvoiceTarget.subtotal)}</span>
                  </div>
                </div>

                <div>
                  <label className="block text-[11px] font-bold text-slate-700 mb-1">
                    Discount (LKR)
                  </label>
                  {canDiscount ? (
                    <>
                      <input
                        type="number"
                        step="0.01"
                        min="0"
                        max={Math.max(0, issueInvoiceTarget.subtotal - 0.01)}
                        value={invoiceDiscountInput}
                        onChange={(e) => setInvoiceDiscountInput(e.target.value)}
                        className="w-full px-3 py-2 border border-slate-300 rounded-lg font-mono font-bold text-xs focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none"
                      />
                      <span className="text-[10px] text-emerald-700 block mt-1">
                        Eligible for discount (order total is above Rs. 10,000.00).
                      </span>
                    </>
                  ) : (
                    <div className="px-3 py-2 bg-slate-100 border border-slate-200 rounded-lg text-[11px] text-slate-500">
                      Discounts are only available for orders above Rs. 10,000.00.
                    </div>
                  )}
                </div>

                <div>
                  <label className="block text-[11px] font-bold text-slate-700 mb-1">
                    Job Description / Notes (Optional)
                  </label>
                  <input
                    type="text"
                    value={invoiceIssueNotes}
                    onChange={(e) => setInvoiceIssueNotes(e.target.value)}
                    placeholder="Shown in the JOB bar on the invoice"
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none"
                  />
                </div>

                <div className="p-3 bg-blue-50 border border-blue-200 rounded-xl flex justify-between items-center">
                  <span className="font-bold text-blue-950 uppercase tracking-wider text-[11px]">Grand Total</span>
                  <span className="font-mono font-black text-base text-blue-950">{formatLKR(grandTotalPreview)}</span>
                </div>

                <div className="flex justify-end gap-2 pt-2">
                  <button
                    type="button"
                    onClick={() => setIssueInvoiceTarget(null)}
                    className="px-4 py-2 border border-slate-300 text-slate-700 hover:bg-slate-100 rounded-lg text-xs font-bold cursor-pointer"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={invoiceIssuing}
                    className="px-4 py-2 bg-emerald-600 hover:bg-emerald-500 text-white rounded-lg text-xs font-bold cursor-pointer disabled:opacity-50"
                  >
                    {invoiceIssuing ? "Issuing..." : "Issue Final Invoice"}
                  </button>
                </div>
              </form>
            </div>
          </div>
        );
      })()}

      {/* Modal: View Official Invoice */}
      {viewInvoice && (() => {
        const linkedOrder = viewInvoice.order_id
          ? orders.find((o) => o.id === viewInvoice.order_id)
          : undefined;
        const linkedQuote = viewInvoice.quotation_id
          ? quotations.find((q) => q.id === viewInvoice.quotation_id)
          : undefined;
        const lineItems: Array<{ description: string; quantity: number; unitPrice: string; total: string }> =
          linkedOrder && linkedOrder.items && linkedOrder.items.length > 0
            ? linkedOrder.items.map((it) => ({
                description: `${it.title}${it.material ? ` (${it.material})` : ""}`,
                quantity: it.quantity,
                unitPrice: formatLKR(it.unit_price_lkr),
                total: formatLKR(it.total_price_lkr),
              }))
            : linkedQuote && linkedQuote.items && linkedQuote.items.length > 0
            ? linkedQuote.items.map((it) => ({
                description: `${it.title}${it.material ? ` (${it.material})` : ""}`,
                quantity: it.quantity,
                unitPrice: formatLKR(it.unit_price_lkr),
                total: formatLKR(it.total_price_lkr),
              }))
            : [
                {
                  description: viewInvoice.notes || "Prototyping & Manufacturing Services",
                  quantity: 1,
                  unitPrice: formatLKR(viewInvoice.subtotal_lkr),
                  total: formatLKR(viewInvoice.subtotal_lkr),
                },
              ];
        const discountVal = parseFloat(viewInvoice.discount_lkr || "0") || 0;
        const issueDateStr = new Date(viewInvoice.issue_date).toISOString().slice(0, 10);
        const jobLabel =
          linkedOrder?.order_number ||
          linkedQuote?.quotation_number ||
          viewInvoice.notes ||
          "Custom Manufacturing";

        return (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/70 backdrop-blur-sm p-4 animate-in fade-in">
            <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 w-full max-w-[230mm] overflow-hidden flex flex-col max-h-[92vh]">
              <div className="bg-slate-900 px-6 py-4 text-white flex items-center justify-between shrink-0 print:hidden">
                <h3 className="text-sm font-bold">Official Invoice: {viewInvoice.invoice_number}</h3>
                <button onClick={() => setViewInvoice(null)} className="text-slate-400 hover:text-white cursor-pointer">
                  <X className="w-5 h-5" />
                </button>
              </div>

              <div className="p-4 sm:p-6 overflow-y-auto bg-slate-100">
                {/* Template-matched VisionCraft A4 Invoice Document */}
                <div
                  ref={invoiceSheetRef}
                  className="invoice-print-sheet w-full max-w-[210mm] min-h-[297mm] mx-auto border-2 border-slate-800 p-8 sm:p-10 text-xs text-slate-900 bg-white shadow-sm flex flex-col justify-between"
                >
                  <div className="space-y-6">
                  {/* Top Header */}
                  <div className="flex flex-col sm:flex-row justify-between items-start gap-4">
                    <div className="flex flex-col">
                      <Image
                        src="/logo.png"
                        alt="VisionCraft"
                        width={175}
                        height={84}
                        className="object-contain"
                      />
                    </div>

                    <div className="sm:text-right space-y-1">
                      <h2 className="text-2xl sm:text-3xl font-normal tracking-wide text-slate-950">
                        PRO FORMA INVOICE
                      </h2>
                      <p className="text-sm font-medium text-slate-800">{issueDateStr}</p>
                      <p className="text-sm font-semibold text-slate-900">
                        INVOICE NO: <span className="font-mono">{viewInvoice.invoice_number}</span>
                      </p>
                    </div>
                  </div>

                  {/* Company & Delivery Address */}
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-6 pt-1">
                    <div className="space-y-1 font-bold text-slate-900 leading-relaxed">
                      <p>Vision Craft,</p>
                      <p>De mels&apos; Road,</p>
                      <p>Moratuwa, 10400</p>
                      <p>(+94) 75 433 9117 / (+94) 75 258 5027</p>
                      <p>
                        <a
                          href="mailto:vcgraphicsofficial@gmail.com"
                          className="text-blue-600 underline font-semibold"
                        >
                          vcgraphicsofficial@gmail.com
                        </a>
                      </p>
                    </div>

                    <div className="space-y-1">
                      <p className="font-bold uppercase tracking-wide text-slate-900">
                        DELIVERY ADDRESS
                      </p>
                      <p className="font-semibold text-slate-800">{viewInvoice.customer_name}</p>
                      {viewInvoice.customer_phone && (
                        <p className="text-slate-700">{viewInvoice.customer_phone}</p>
                      )}
                      {viewInvoice.customer_email && (
                        <p className="text-slate-700">{viewInvoice.customer_email}</p>
                      )}
                    </div>
                  </div>

                  {/* JOB Bar */}
                  <div className="bg-gradient-to-b from-blue-100 to-blue-200/80 border border-blue-300 px-3 py-1.5 font-bold text-slate-950">
                    JOB &ndash; {jobLabel}
                  </div>

                  {/* Line Items Table */}
                  <div className="border border-blue-300 overflow-hidden">
                    <table className="w-full text-xs border-collapse">
                      <thead>
                        <tr className="border-b border-blue-300 text-slate-950 font-bold">
                          <th className="py-2 px-3 text-center border-r border-blue-200">DESCRIPTION</th>
                          <th className="py-2 px-3 text-center border-r border-blue-200 w-24">QUANTITY</th>
                          <th className="py-2 px-3 text-center border-r border-blue-200 w-36">UNIT PRICE (LKR)</th>
                          <th className="py-2 px-3 text-center w-32">TOTAL (LKR)</th>
                        </tr>
                      </thead>
                      <tbody>
                        {lineItems.map((item, idx) => (
                          <tr key={idx} className="border-t border-blue-200">
                            <td className="py-2.5 px-3 border-r border-blue-200 text-slate-800">{item.description}</td>
                            <td className="py-2.5 px-3 text-center border-r border-blue-200 font-mono">{item.quantity}</td>
                            <td className="py-2.5 px-3 text-right border-r border-blue-200 font-mono">{item.unitPrice}</td>
                            <td className="py-2.5 px-3 text-right font-mono font-semibold">{item.total}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>

                  {/* Totals Box */}
                  <div className="flex justify-end">
                    <div className="w-full sm:w-[62%] border-2 border-blue-900 px-4 py-3 space-y-2">
                      <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-2 text-sm">
                        <span className="font-medium text-slate-900">TOTAL (LKR)</span>
                        <span className="font-bold">:</span>
                        <span className="text-right font-mono font-semibold">{formatLKR(viewInvoice.subtotal_lkr)}</span>
                      </div>
                      <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-2 text-sm">
                        <span className="font-medium text-slate-900">Discount</span>
                        <span className="font-bold">:</span>
                        <span className="text-right font-mono text-emerald-700">
                          {discountVal > 0 ? `- ${formatLKR(viewInvoice.discount_lkr)}` : formatLKR(0)}
                        </span>
                      </div>
                      <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-2 text-base font-black text-slate-950">
                        <span>GRAND TOTAL</span>
                        <span>:</span>
                        <span className="text-right font-mono">{formatLKR(viewInvoice.total_amount_lkr)}</span>
                      </div>
                      <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-2 text-xs pt-1 text-slate-800">
                        <span>Payment Terms</span>
                        <span>:</span>
                        <span className="text-right font-medium">50% In Advanced</span>
                      </div>
                    </div>
                  </div>

                  </div>

                  {/* Footer pinned to bottom of A4 sheet */}
                  <div className="space-y-8 pt-10">
                    {/* Thank you */}
                    <div className="text-center italic font-bold text-slate-600 tracking-wide">
                      THANK YOU FOR YOUR BUSINESS!
                    </div>

                    {/* Bank Details Footer */}
                    <div className="flex justify-end">
                      <div className="text-[11px] text-slate-600 space-y-1">
                        <p>Account name &ndash; M. T. N. Karunarathna</p>
                        <p>Account Number - 8026444440</p>
                        <p>Currency - LKR</p>
                        <p>Bank Name &ndash; Commercial Bank</p>
                        <p>Branch name &ndash; Wadduwa</p>
                        <p>Branch Code &ndash; 146</p>
                      </div>
                    </div>
                  </div>
                </div>
              </div>

              <div className="px-6 py-3 bg-slate-50 border-t border-slate-200 flex flex-col gap-2 shrink-0 print:hidden">
                {invoiceShareHint && (
                  <div className="text-[11px] text-emerald-800 bg-emerald-50 border border-emerald-200 rounded-lg px-3 py-1.5">
                    {invoiceShareHint}
                  </div>
                )}
                <div className="flex flex-wrap justify-between items-center gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => window.print()}
                      className="px-4 py-2 bg-slate-900 hover:bg-slate-800 text-white rounded-lg text-xs font-bold transition flex items-center space-x-1.5 cursor-pointer"
                    >
                      <Printer className="w-3.5 h-3.5" />
                      <span>Print Invoice</span>
                    </button>
                    <button
                      type="button"
                      disabled={invoicePdfBusy}
                      onClick={async () => {
                        if (!invoiceSheetRef.current) return;
                        setInvoicePdfBusy(true);
                        setInvoiceShareHint(null);
                        try {
                          const blob = await generateInvoicePdfBlob(invoiceSheetRef.current);
                          downloadBlob(blob, `${viewInvoice.invoice_number}.pdf`);
                        } catch (err: any) {
                          alert("Could not generate PDF: " + (err?.message || "Unknown error"));
                        } finally {
                          setInvoicePdfBusy(false);
                        }
                      }}
                      className="px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white rounded-lg text-xs font-bold transition flex items-center space-x-1.5 cursor-pointer disabled:opacity-50"
                    >
                      <Download className="w-3.5 h-3.5" />
                      <span>{invoicePdfBusy ? "Generating..." : "Download PDF"}</span>
                    </button>
                    <button
                      type="button"
                      disabled={invoicePdfBusy}
                      onClick={async () => {
                        if (!invoiceSheetRef.current) return;
                        const message = [
                          `*VisionCraft Pro Forma Invoice*`,
                          `Invoice No: *${viewInvoice.invoice_number}*`,
                          `Date: ${issueDateStr}`,
                          `Customer: ${viewInvoice.customer_name}`,
                          `Job: ${jobLabel}`,
                          `Total: ${formatLKR(viewInvoice.subtotal_lkr)}`,
                          ...(discountVal > 0 ? [`Discount: - ${formatLKR(viewInvoice.discount_lkr)}`] : []),
                          `*Grand Total: ${formatLKR(viewInvoice.total_amount_lkr)}*`,
                          `Payment Terms: 50% In Advanced`,
                          ``,
                          `Bank Details:`,
                          `Account name - M. T. N. Karunarathna`,
                          `Account Number - 8026444440`,
                          `Commercial Bank - Wadduwa (Branch Code: 146)`,
                          ``,
                          `THANK YOU FOR YOUR BUSINESS!`,
                        ].join("\n");
                        setInvoicePdfBusy(true);
                        setInvoiceShareHint(null);
                        try {
                          const result = await sendInvoiceToWhatsApp({
                            element: invoiceSheetRef.current,
                            invoiceNumber: viewInvoice.invoice_number,
                            message,
                            phone: viewInvoice.customer_phone,
                          });
                          if (result === "fallback") {
                            setInvoiceShareHint(
                              `Downloaded ${viewInvoice.invoice_number}.pdf and opened WhatsApp — please attach the PDF file to your message.`
                            );
                          }
                        } catch (err: any) {
                          alert("Could not prepare WhatsApp PDF: " + (err?.message || "Unknown error"));
                        } finally {
                          setInvoicePdfBusy(false);
                        }
                      }}
                      className="px-4 py-2 bg-emerald-600 hover:bg-emerald-500 text-white rounded-lg text-xs font-bold transition flex items-center space-x-1.5 cursor-pointer disabled:opacity-50"
                    >
                      <span>{invoicePdfBusy ? "Preparing PDF..." : "Send to WhatsApp (PDF)"}</span>
                    </button>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setViewInvoice(null);
                      setInvoiceShareHint(null);
                    }}
                    className="px-4 py-2 border border-slate-300 text-slate-700 hover:bg-slate-100 rounded-lg text-xs font-bold cursor-pointer"
                  >
                    Close
                  </button>
                </div>
              </div>
            </div>
          </div>
        );
      })()}

      {/* Modal: Collect Payment */}
      {paymentModalOrder && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 backdrop-blur-sm p-4 animate-in fade-in">
          <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 w-full max-w-md overflow-hidden">
            <div className="bg-slate-900 px-5 py-4 text-white flex items-center justify-between">
              <div>
                <h3 className="text-sm font-bold">Record Customer Payment</h3>
                <p className="text-[11px] text-slate-400">{paymentModalOrder.order_number} • {paymentModalOrder.customer_name}</p>
              </div>
              <button onClick={() => setPaymentModalOrder(null)} className="text-slate-400 hover:text-white cursor-pointer">
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleSubmitPayment} className="p-5 space-y-4 text-xs">
              <div className="p-3 bg-emerald-50 rounded-xl border border-emerald-200 space-y-1">
                <div className="flex justify-between items-center text-slate-700">
                  <span>Total Order Amount:</span>
                  <span className="font-mono font-bold text-slate-900">{formatLKR(paymentModalOrder.total_amount_lkr)}</span>
                </div>
                <div className="flex justify-between items-center text-slate-700">
                  <span>Already Paid:</span>
                  <span className="font-mono text-emerald-700 font-semibold">{formatLKR(paymentModalOrder.paid_amount_lkr || "0.00")}</span>
                </div>
                <div className="flex justify-between items-center text-slate-900 border-t border-emerald-200/60 pt-1 font-bold">
                  <span>Outstanding Balance:</span>
                  <span className="font-mono text-rose-700 text-sm font-black">
                    {formatLKR(Math.max(0, parseFloat(paymentModalOrder.total_amount_lkr) - parseFloat(paymentModalOrder.paid_amount_lkr || "0")).toFixed(2))}
                  </span>
                </div>
              </div>

              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1">
                  Payment Amount to Collect (LKR) <span className="text-rose-500">*</span>
                </label>
                <input
                  type="number"
                  step="0.01"
                  required
                  min="0.01"
                  value={paymentAmount}
                  onChange={(e) => setPaymentAmount(e.target.value)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg font-mono font-bold text-sm focus:ring-2 focus:ring-emerald-500 focus:outline-none"
                />
              </div>

              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1">
                  Payment Method
                </label>
                <select
                  value={selectedMethod}
                  onChange={(e) => setSelectedMethod(e.target.value)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg font-medium focus:ring-2 focus:ring-blue-500 focus:outline-none bg-white"
                >
                  <option value="Bank Transfer">Bank Transfer</option>
                  <option value="Cash">Cash</option>
                  <option value="Online">Online</option>
                </select>
              </div>

              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1">
                  Received Date
                </label>
                <input
                  type="date"
                  required
                  value={paymentReceivedOn}
                  onChange={(e) => setPaymentReceivedOn(e.target.value)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg font-medium focus:ring-2 focus:ring-blue-500 focus:outline-none bg-white"
                />
              </div>

              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1">
                  Collected By (Founder) <span className="text-rose-500">*</span>
                </label>
                <select
                  required
                  value={selectedCollectorId}
                  onChange={(e) => setSelectedCollectorId(e.target.value)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg font-medium focus:ring-2 focus:ring-blue-500 focus:outline-none bg-white"
                >
                  <option value="">Select founder...</option>
                  {founders.map((f) => (
                    <option key={f.id} value={f.id}>
                      {f.display_name}
                    </option>
                  ))}
                </select>
              </div>

              {paymentReceipts.length > 0 && (
                <div className="border-t border-slate-200 pt-3 space-y-1.5">
                  <div className="text-[10px] font-bold uppercase text-slate-500">Existing Receipts</div>
                  {paymentReceipts.map((r) => (
                    <div key={r.id} className="flex items-center justify-between bg-slate-50 px-2.5 py-1.5 rounded-lg border border-slate-200 text-[11px]">
                      <div>
                        <span className={`font-mono font-bold ${r.voided_at ? "line-through text-slate-400" : "text-slate-800"}`}>
                          {r.receipt_number} • {formatLKR(r.amount)}
                        </span>
                        <span className="block text-[10px] text-slate-500">
                          {r.collected_by_name} • {r.payment_method} {r.voided_at ? `(Voided: ${r.void_reason})` : ""}
                        </span>
                      </div>
                      {!r.voided_at && (
                        <button
                          type="button"
                          onClick={() => handleVoidReceipt(r.id)}
                          className="px-2 py-0.5 text-[10px] font-bold text-rose-700 bg-rose-50 hover:bg-rose-100 border border-rose-200 rounded cursor-pointer"
                        >
                          Void
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              )}

              <div className="flex justify-end space-x-2 pt-2">
                <button
                  type="button"
                  onClick={() => setPaymentModalOrder(null)}
                  className="px-4 py-2 border border-slate-300 rounded-lg font-semibold cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={updatingId === paymentModalOrder.id}
                  className="px-5 py-2 bg-emerald-600 hover:bg-emerald-500 text-white rounded-lg font-bold cursor-pointer disabled:opacity-50"
                >
                  {updatingId === paymentModalOrder.id ? "Recording..." : "Record Payment Receipt"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal: Order Technical Review & Final Pricing */}
      {selectedReviewOrder && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/70 backdrop-blur-sm p-4 animate-in fade-in">
          <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 w-full max-w-2xl overflow-hidden flex flex-col max-h-[90vh]">
            <div className="bg-slate-900 px-6 py-4 text-white flex items-center justify-between shrink-0">
              <div className="flex items-center space-x-3">
                <div className={`p-2 rounded-xl text-white ${
                  selectedReviewOrder.order_type === "PCB_PRINTING" ? "bg-emerald-600" : "bg-blue-600"
                }`}>
                  {selectedReviewOrder.order_type === "PCB_PRINTING" ? <Cpu className="w-5 h-5" /> : <Layers className="w-5 h-5" />}
                </div>
                <div>
                  <h3 className="text-base font-bold">
                    Order Review: {selectedReviewOrder.order_number}
                  </h3>
                  <p className="text-xs text-slate-400">
                    {selectedReviewOrder.order_type === "PCB_PRINTING" ? "Single-Sided CNC PCB Milling" : "FDM 3D Printing"} • Customer: {selectedReviewOrder.customer_name}
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setSelectedReviewOrder(null)}
                className="text-slate-400 hover:text-white p-1 rounded-lg cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-6 overflow-y-auto space-y-5 text-xs text-slate-800">
              {/* Technical Specifications Section */}
              <div className="bg-slate-50 border border-slate-200 rounded-xl p-4 space-y-3">
                <span className="text-[11px] font-bold text-slate-700 uppercase tracking-wider block">
                  Technical Specifications & Manufacturing Data
                </span>

                {selectedReviewOrder.order_type === "PCB_PRINTING" ? (
                  <div className="grid grid-cols-2 gap-3 text-xs">
                    <div>
                      <span className="text-slate-500 block">Board Name:</span>
                      <strong className="text-slate-900">{selectedReviewOrder.technical_details?.board_name || selectedReviewOrder.items[0]?.title}</strong>
                    </div>
                    <div>
                      <span className="text-slate-500 block">Manufacturing Type:</span>
                      <strong className="text-emerald-700">Single-Sided CNC Copper-Clad Board Milling (1 Layer)</strong>
                    </div>
                    <div>
                      <span className="text-slate-500 block">Board Dimensions:</span>
                      <strong className="font-mono text-slate-900">
                        {selectedReviewOrder.technical_details?.width_mm || 50} × {selectedReviewOrder.technical_details?.length_mm || 50} mm (FR4 1.6mm)
                      </strong>
                    </div>
                    <div>
                      <span className="text-slate-500 block">Calculated Milling Area:</span>
                      <strong className="font-mono text-emerald-800 font-bold">
                        {selectedReviewOrder.technical_details?.milling_area_cm2 || selectedReviewOrder.technical_details?.area_cm2 || 25} cm²
                      </strong>
                    </div>
                    <div>
                      <span className="text-slate-500 block">Configured Milling Rate:</span>
                      <strong className="font-mono text-slate-900">
                        {selectedReviewOrder.technical_details?.rate_per_cm2_lkr || "15.00"} LKR / cm²
                      </strong>
                    </div>
                    <div>
                      <span className="text-slate-500 block">Board Quantity:</span>
                      <strong className="font-mono text-slate-900">{selectedReviewOrder.items[0]?.quantity || 1} pcs</strong>
                    </div>
                  </div>
                ) : (
                  <div className="grid grid-cols-2 gap-3 text-xs">
                    <div>
                      <span className="text-slate-500 block">Model File Name:</span>
                      <strong className="text-slate-900">{selectedReviewOrder.technical_details?.filename || selectedReviewOrder.items[0]?.title}</strong>
                    </div>
                    <div>
                      <span className="text-slate-500 block">Selected Material & Color:</span>
                      <strong className="text-blue-800">
                        {selectedReviewOrder.technical_details?.material || selectedReviewOrder.items[0]?.material || "PLA+"} ({selectedReviewOrder.technical_details?.color || "Default"})
                      </strong>
                    </div>
                    <div>
                      <span className="text-slate-500 block">Model Bounding Dimensions:</span>
                      <strong className="font-mono text-slate-900">
                        {selectedReviewOrder.technical_details?.width_mm || "-"} × {selectedReviewOrder.technical_details?.depth_mm || "-"} × {selectedReviewOrder.technical_details?.height_mm || "-"} mm
                      </strong>
                    </div>
                    <div>
                      <span className="text-slate-500 block">Filament Consumption:</span>
                      <strong className="font-mono text-blue-900">
                        {selectedReviewOrder.technical_details?.filament_grams || selectedReviewOrder.items[0]?.filament_grams || "-"} g
                      </strong>
                    </div>
                    <div>
                      <span className="text-slate-500 block">Estimated Printing Duration:</span>
                      <strong className="font-mono text-slate-900">
                        {selectedReviewOrder.technical_details?.print_hours ? `${selectedReviewOrder.technical_details.print_hours} hrs` : (selectedReviewOrder.technical_details?.estimated_duration_formatted || "-")}
                      </strong>
                    </div>
                    <div>
                      <span className="text-slate-500 block">Quantity:</span>
                      <strong className="font-mono text-slate-900">{selectedReviewOrder.items[0]?.quantity || 1} pcs</strong>
                    </div>
                  </div>
                )}

                {selectedReviewOrder.notes && (
                  <div className="mt-2 pt-2 border-t border-slate-200">
                    <span className="text-slate-500 text-[11px] block font-medium">Customer Notes / Requirements:</span>
                    <p className="text-slate-700 italic">{selectedReviewOrder.notes}</p>
                  </div>
                )}
              </div>

              {/* Pricing & Revision Section */}
              <div className="border border-slate-200 rounded-xl p-4 space-y-4">
                <div className="flex justify-between items-center border-b border-slate-100 pb-3">
                  <div>
                    <span className="text-[10px] text-slate-500 uppercase font-bold tracking-wider block">
                      {selectedReviewOrder.technical_details?.suggested_price_lkr
                        ? "Suggested Price (founders only)"
                        : "Estimated Price"}
                    </span>
                    <span className="font-mono font-bold text-slate-600 text-sm">
                      {formatLKR(
                        selectedReviewOrder.technical_details?.suggested_price_lkr ||
                          selectedReviewOrder.estimated_amount_lkr ||
                          selectedReviewOrder.total_amount_lkr
                      )}
                    </span>
                  </div>

                  <div className="text-right">
                    <span className="text-[10px] text-slate-500 uppercase font-bold tracking-wider block">Current Agreed / Final Price</span>
                    <span className="font-mono font-black text-emerald-800 text-base">
                      {formatLKR(selectedReviewOrder.final_amount_lkr || selectedReviewOrder.total_amount_lkr)}
                    </span>
                  </div>
                </div>

                {/* Price Revisions History */}
                {selectedReviewOrder.price_revisions && selectedReviewOrder.price_revisions.length > 0 && (
                  <div>
                    <span className="text-[11px] font-bold text-slate-700 block mb-1">Previous Price Revisions:</span>
                    <div className="space-y-1.5">
                      {selectedReviewOrder.price_revisions.map((rev: any, idx: number) => (
                        <div key={idx} className="p-2 bg-slate-50 border border-slate-200 rounded text-[11px] flex justify-between items-center">
                          <div>
                            <span className="font-semibold text-slate-800">Revision #{rev.revision_number || idx + 1}:</span>{" "}
                            <span className="text-slate-600">{rev.notes || "Revised by founder"}</span>
                            <span className="text-[10px] text-slate-400 ml-2">by {rev.revised_by || "Founder"}</span>
                          </div>
                          <span className="font-mono font-bold text-emerald-800">{formatLKR(rev.revised_amount_lkr)}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Revise Price Form (Founders Only) */}
                <form onSubmit={handleReviseOrderPrice} className="space-y-3 pt-2">
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label className="block text-[11px] font-bold text-slate-700 mb-1">
                        Revise Price (LKR)
                      </label>
                      <input
                        type="number"
                        step="0.01"
                        required
                        value={orderRevisedAmount}
                        onChange={(e) => setOrderRevisedAmount(e.target.value)}
                        className="w-full px-3 py-1.5 border border-slate-300 rounded-lg font-mono font-bold text-xs"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] font-bold text-slate-700 mb-1">
                        Revision Notes / Reason
                      </label>
                      <input
                        type="text"
                        placeholder="e.g. Additional toolpath time for deep slots"
                        value={orderRevisionNotes}
                        onChange={(e) => setOrderRevisionNotes(e.target.value)}
                        className="w-full px-3 py-1.5 border border-slate-300 rounded-lg text-xs"
                      />
                    </div>
                  </div>
                  <button
                    type="submit"
                    disabled={orderRevisionSubmitting}
                    className="px-3.5 py-1.5 bg-slate-900 hover:bg-slate-800 text-white rounded-lg text-xs font-bold transition cursor-pointer disabled:opacity-50"
                  >
                    {orderRevisionSubmitting ? "Saving Revision..." : "Update Revised Price"}
                  </button>
                </form>
              </div>

              {/* Official Invoice Status / Issuance */}
              <div className="p-4 bg-emerald-50/60 border border-emerald-200 rounded-xl flex items-center justify-between">
                <div>
                  <span className="font-bold text-emerald-950 text-xs block">Official Invoice Status</span>
                  {selectedReviewOrder.invoice_id ? (
                    <span className="text-[11px] text-emerald-800 font-mono font-bold">
                      Issued: {selectedReviewOrder.invoice?.invoice_number || selectedReviewOrder.invoice_id}
                    </span>
                  ) : (
                    <span className="text-[11px] text-slate-600">
                      No final invoice issued yet. Customer submitted quotation estimate.
                    </span>
                  )}
                </div>

                <div>
                  {!selectedReviewOrder.invoice_id ? (
                    <button
                      type="button"
                      onClick={() => handleGenerateOrderInvoice(selectedReviewOrder.id)}
                      className="px-4 py-2 bg-emerald-600 hover:bg-emerald-500 text-white rounded-lg font-bold text-xs shadow-xs transition cursor-pointer"
                    >
                      Issue Final Invoice
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={() => {
                        if (selectedReviewOrder.invoice) {
                          setViewInvoice(selectedReviewOrder.invoice);
                        } else {
                          fetchAllData();
                        }
                      }}
                      className="px-3 py-1.5 bg-slate-900 text-white rounded-lg font-bold text-xs cursor-pointer"
                    >
                      View Invoice Document
                    </button>
                  )}
                </div>
              </div>
            </div>

            <div className="p-4 bg-slate-50 border-t border-slate-200 flex justify-end">
              <button
                type="button"
                onClick={() => setSelectedReviewOrder(null)}
                className="px-4 py-2 border border-slate-300 text-slate-700 hover:bg-slate-100 rounded-lg text-xs font-bold cursor-pointer"
              >
                Close Review
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
