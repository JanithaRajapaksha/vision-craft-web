"use client";

import { useState, useEffect, useRef } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import Image from "next/image";
import { Sidebar } from "@/components/layout/sidebar";
import { Header } from "@/components/layout/header";
import { formatLKR } from "@/lib/utils";
import { buildWhatsAppUrl } from "@/lib/whatsapp";
import {
  downloadBlob,
  generateInvoicePdfBlob,
  sharePdfFileOnly,
} from "@/lib/invoice-pdf";
import {
  SendEmailModal,
  EmailLogItem,
} from "@/components/commercial/send-email-modal";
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
  Mail,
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
  slicing_job_id?: string;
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
  const [readyInvoicePdf, setReadyInvoicePdf] = useState<Blob | null>(null);
  const [lastInvoiceEmailLog, setLastInvoiceEmailLog] = useState<EmailLogItem | null>(null);

  // Email Sending Modal (shared for Quotation & Invoice)
  const [emailModalTarget, setEmailModalTarget] = useState<{
    type: "quotation" | "invoice";
    id: string;
    number: string;
    customerName: string;
    defaultEmail?: string | null;
  } | null>(null);

  // Pre-generate Invoice PDF on modal open so mobile Share PDF fires inside the tap gesture
  useEffect(() => {
    if (!viewInvoice) {
      setReadyInvoicePdf(null);
      setLastInvoiceEmailLog(null);
      return;
    }
    let cancelled = false;
    setReadyInvoicePdf(null);
    setLastInvoiceEmailLog(null);
    const token = getStoredToken();
    if (token) {
      fetch(`/api/v1/commercial/invoices/${viewInvoice.id}/email-logs`, {
        headers: { Authorization: `Bearer ${token}` },
      })
        .then((r) => (r.ok ? r.json() : []))
        .then((logs) => {
          if (!cancelled && Array.isArray(logs) && logs.length > 0) {
            setLastInvoiceEmailLog(logs[0]);
          }
        })
        .catch(() => {});
    }
    setInvoicePdfBusy(true);
    const timer = setTimeout(async () => {
      if (!invoiceSheetRef.current || cancelled) {
        if (!cancelled) setInvoicePdfBusy(false);
        return;
      }
      try {
        const blob = await generateInvoicePdfBlob(invoiceSheetRef.current);
        if (!cancelled) setReadyInvoicePdf(blob);
      } catch (err: any) {
        if (!cancelled) {
          setInvoiceShareHint("Could not pre-generate PDF preview: " + (err?.message || "Unknown error"));
        }
      } finally {
        if (!cancelled) setInvoicePdfBusy(false);
      }
    }, 250);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [viewInvoice]);

  // Quotation PDF Preview & WhatsApp Send Modal
  const [viewQuote, setViewQuote] = useState<{
    quote: Quotation;
    reference: string;
    customerName: string;
    customerContact: string;
    itemTitle: string;
    itemMeta: string;
    total: number;
  } | null>(null);
  const quoteSheetRef = useRef<HTMLDivElement | null>(null);
  const [quotePdfBusy, setQuotePdfBusy] = useState(false);
  const [quoteShareHint, setQuoteShareHint] = useState<string | null>(null);
  const [readyQuotePdf, setReadyQuotePdf] = useState<Blob | null>(null);
  const [lastQuoteEmailLog, setLastQuoteEmailLog] = useState<EmailLogItem | null>(null);

  // Pre-generate Quotation PDF on modal open so mobile navigator.share() & window.open()
  // execute synchronously inside the user's tap gesture (fixes iOS Safari / Android Chrome blocks).
  useEffect(() => {
    if (!viewQuote) {
      setReadyQuotePdf(null);
      setLastQuoteEmailLog(null);
      return;
    }
    let cancelled = false;
    setReadyQuotePdf(null);
    setLastQuoteEmailLog(null);
    const token = getStoredToken();
    if (token) {
      fetch(`/api/v1/commercial/quotations/${viewQuote.quote.id}/email-logs`, {
        headers: { Authorization: `Bearer ${token}` },
      })
        .then((r) => (r.ok ? r.json() : []))
        .then((logs) => {
          if (!cancelled && Array.isArray(logs) && logs.length > 0) {
            setLastQuoteEmailLog(logs[0]);
          }
        })
        .catch(() => {});
    }
    setQuotePdfBusy(true);
    const timer = setTimeout(async () => {
      if (!quoteSheetRef.current || cancelled) {
        if (!cancelled) setQuotePdfBusy(false);
        return;
      }
      try {
        const blob = await generateInvoicePdfBlob(quoteSheetRef.current);
        if (!cancelled) setReadyQuotePdf(blob);
      } catch (err: any) {
        if (!cancelled) {
          setQuoteShareHint("Could not pre-generate PDF preview: " + (err?.message || "Unknown error"));
        }
      } finally {
        if (!cancelled) setQuotePdfBusy(false);
      }
    }, 250);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [viewQuote]);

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
            Production Orders & Commercial Management is reserved exclusively for Vision Craft Co-Founders.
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

  // Build one unified list of Jobs/Orders (deduplicating quotes already linked to an order)
  type JobFilter = "ALL" | "NEEDS_PRICE" | "TO_PRINT" | "UNPAID" | "DONE";
  const jobFilter: JobFilter =
    filterStatus === "NEEDS_PRICE" ||
    filterStatus === "TO_PRINT" ||
    filterStatus === "UNPAID" ||
    filterStatus === "DONE"
      ? (filterStatus as JobFilter)
      : "ALL";

  const linkedQuotationIds = new Set(
    orders.map((o) => o.quotation_id).filter(Boolean) as string[]
  );

  type UnifiedJob = {
    key: string;
    reference: string;
    customerName: string;
    customerContact: string;
    isPCB: boolean;
    itemTitle: string;
    itemMeta: string;
    createdAt: string;
    stage: "NEEDS_PRICE" | "READY_TO_INVOICE" | "QUEUED" | "COMPLETED" | "DELIVERED";
    total: number;
    paid: number;
    balance: number;
    paymentStatus: string;
    paymentCollectedBy?: string;
    paymentMethod?: string;
    paidAt?: string;
    order?: Order;
    quote?: Quotation;
    invoice?: Invoice;
    slicingJobId?: string;
  };

  const unifiedJobs: UnifiedJob[] = [
    ...orders.map((o): UnifiedJob => {
      const total = parseFloat(o.total_amount_lkr || "0") || 0;
      const paid = parseFloat(o.paid_amount_lkr || "0") || 0;
      const balance = Math.max(0, total - paid);
      const isPCB = o.order_type === "PCB_PRINTING";
      const inv =
        o.invoice ||
        invoices.find((i) => i.order_id === o.id || (o.invoice_id && i.id === o.invoice_id));
      const stage: UnifiedJob["stage"] =
        o.status === "DELIVERED"
          ? "DELIVERED"
          : o.status === "COMPLETED"
          ? "COMPLETED"
          : total <= 0 && !o.final_amount_lkr
          ? "NEEDS_PRICE"
          : "QUEUED";
      return {
        key: `order-${o.id}`,
        reference: o.order_number,
        customerName: o.customer_name,
        customerContact: o.customer_phone || o.customer_email || "",
        isPCB,
        itemTitle: o.items[0]?.title || "Custom Job",
        itemMeta: `Qty ${o.items[0]?.quantity || 1} · ${o.items[0]?.material || "Standard"}`,
        createdAt: o.created_at,
        stage,
        total,
        paid,
        balance,
        paymentStatus: o.payment_status,
        paymentCollectedBy: o.payment_collected_by,
        paymentMethod: o.payment_method,
        paidAt: o.paid_at,
        order: o,
        invoice: inv,
        slicingJobId: o.items?.find((it) => it.slicing_job_id)?.slicing_job_id,
      };
    }),
    ...quotations
      .filter((q) => !linkedQuotationIds.has(q.id) && !invoices.some((i) => i.quotation_id === q.id && i.order_id))
      .map((q): UnifiedJob => {
        const td = q.technical_details || {};
        const isPCB =
          Boolean(td.is_pcb_request) ||
          (q.items || []).some(
            (it) =>
              (it.material || "").toLowerCase().includes("pcb") ||
              (it.title || "").toLowerCase().includes("pcb")
          );
        const finalVal = parseFloat(q.final_amount_lkr || "0") || 0;
        const estVal = parseFloat(q.estimated_amount_lkr || "0") || 0;
        const total = finalVal > 0 ? finalVal : parseFloat(q.total_amount_lkr || "0") || 0;
        const inv = q.invoice || invoices.find((i) => i.quotation_id === q.id);
        const stage: UnifiedJob["stage"] =
          inv || q.status === "INVOICED"
            ? "QUEUED"
            : finalVal > 0 || total > 0
            ? "READY_TO_INVOICE"
            : "NEEDS_PRICE";
        const metaParts = [
          `Qty ${q.items[0]?.quantity || 1}`,
          q.items[0]?.material || td.material || (isPCB ? "Single-Sided PCB" : "PLA+"),
        ];
        if (td.filament_grams || q.items[0]?.filament_grams) {
          metaParts.push(`${td.filament_grams || q.items[0]?.filament_grams} g`);
        }
        if (td.estimated_duration_formatted) {
          metaParts.push(td.estimated_duration_formatted);
        }
        if (stage === "NEEDS_PRICE" && (td.suggested_price_lkr || estVal > 0)) {
          metaParts.push(`Est. ${formatLKR(td.suggested_price_lkr || estVal)}`);
        }
        return {
          key: `quote-${q.id}`,
          reference: q.quotation_number,
          customerName: q.customer_name,
          customerContact: q.customer_phone || q.customer_email || "",
          isPCB,
          itemTitle: td.cad_filename || q.items[0]?.title || (isPCB ? "PCB Job" : "3D Print"),
          itemMeta: metaParts.join(" · "),
          createdAt: q.created_at,
          stage,
          total,
          paid: 0,
          balance: total,
          paymentStatus: "UNPAID",
          quote: q,
          invoice: inv,
          slicingJobId: q.items?.find((it) => it.slicing_job_id)?.slicing_job_id,
        };
      }),
  ].sort((a, b) => new Date(b.createdAt).getTime() - new Date(a.createdAt).getTime());

  const counts = {
    ALL: unifiedJobs.length,
    NEEDS_PRICE: unifiedJobs.filter((j) => j.stage === "NEEDS_PRICE" || j.stage === "READY_TO_INVOICE").length,
    TO_PRINT: unifiedJobs.filter((j) => j.stage === "QUEUED" || j.stage === "COMPLETED").length,
    UNPAID: unifiedJobs.filter((j) => j.total > 0 && j.balance > 0 && j.invoice).length,
    DONE: unifiedJobs.filter((j) => j.stage === "DELIVERED").length,
  };

  const filteredJobs = unifiedJobs.filter((j) => {
    const q = searchQuery.trim().toLowerCase();
    const matchesSearch =
      !q ||
      j.reference.toLowerCase().includes(q) ||
      j.customerName.toLowerCase().includes(q) ||
      j.itemTitle.toLowerCase().includes(q);
    if (!matchesSearch) return false;
    if (jobFilter === "NEEDS_PRICE") return j.stage === "NEEDS_PRICE" || j.stage === "READY_TO_INVOICE";
    if (jobFilter === "TO_PRINT") return j.stage === "QUEUED" || j.stage === "COMPLETED";
    if (jobFilter === "UNPAID") return j.total > 0 && j.balance > 0 && Boolean(j.invoice);
    if (jobFilter === "DONE") return j.stage === "DELIVERED";
    return true;
  });

  const stageBadge = (stage: UnifiedJob["stage"], isPCB: boolean) => {
    switch (stage) {
      case "NEEDS_PRICE":
        return { label: "Needs Price", cls: "bg-amber-50 text-amber-800 border-amber-200" };
      case "READY_TO_INVOICE":
        return { label: "Ready to Invoice", cls: "bg-blue-50 text-blue-800 border-blue-200" };
      case "QUEUED":
        return { label: isPCB ? "To Mill" : "To Print", cls: "bg-indigo-50 text-indigo-800 border-indigo-200" };
      case "COMPLETED":
        return { label: "Ready to Deliver", cls: "bg-emerald-50 text-emerald-800 border-emerald-200" };
      case "DELIVERED":
        return { label: "Delivered", cls: "bg-slate-100 text-slate-700 border-slate-200" };
    }
  };

  return (
    <div className="flex min-h-screen lg:h-screen lg:overflow-hidden bg-slate-100 font-sans">
      <Sidebar />

      <div className="flex-1 flex flex-col min-w-0 lg:h-screen lg:overflow-hidden">
        <Header currentPartner={currentPartner} />

        {/* Subheader */}
        <div className="bg-white border-b border-slate-200 px-4 sm:px-6 py-3.5 flex flex-wrap items-center justify-between gap-3 shrink-0">
          <div className="flex items-center space-x-3">
            <div className="p-2 bg-slate-900 text-white rounded-lg shadow-sm">
              <ShoppingBag className="w-5 h-5 text-emerald-400" />
            </div>
            <div>
              <h1 className="text-base font-bold text-slate-900 tracking-tight">
                Orders
              </h1>
              <p className="text-xs text-slate-500">
                One list from quote request to invoice, payment, and delivery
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

        {/* Simple Filter Bar */}
        <div className="px-4 sm:px-6 py-3 bg-white border-b border-slate-200 flex flex-wrap items-center justify-between gap-3 shrink-0">
          <div className="flex items-center gap-1.5 overflow-x-auto text-xs">
            {(
              [
                { key: "ALL", label: "All" },
                { key: "NEEDS_PRICE", label: "Needs Price" },
                { key: "TO_PRINT", label: "To Print" },
                { key: "UNPAID", label: "Unpaid" },
                { key: "DONE", label: "Done" },
              ] as const
            ).map((pill) => (
              <button
                key={pill.key}
                type="button"
                onClick={() => setFilterStatus(pill.key)}
                className={`px-3 py-1.5 rounded-lg border text-xs font-semibold cursor-pointer whitespace-nowrap transition ${
                  jobFilter === pill.key
                    ? "bg-slate-900 text-white border-slate-900"
                    : "bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100"
                }`}
              >
                {pill.label} ({counts[pill.key]})
              </button>
            ))}
          </div>

          <div className="relative w-full sm:w-64">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Search order #, customer, item..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full pl-8 pr-3 py-1.5 text-xs border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>
        </div>

        {/* Unified Orders Table */}
        <div className="flex-1 overflow-y-auto p-4 sm:p-6">
          {filteredJobs.length === 0 ? (
            <div className="bg-white rounded-xl border border-slate-200 p-12 text-center text-slate-500">
              <ShoppingBag className="w-8 h-8 text-slate-300 mx-auto mb-2" />
              <span className="text-xs font-semibold block">No orders here yet</span>
              <p className="text-[11px] text-slate-400 mt-1">
                New 3D printing and PCB quote requests appear here automatically.
              </p>
            </div>
          ) : (
            <div className="bg-white rounded-xl border border-slate-200 overflow-x-auto shadow-sm">
              <table className="w-full min-w-[920px] text-left text-xs">
                <thead className="bg-slate-50 text-slate-600 uppercase text-[10px] tracking-wider border-b border-slate-200 font-bold">
                  <tr>
                    <th className="py-3 px-4">Order #</th>
                    <th className="py-3 px-4">Customer</th>
                    <th className="py-3 px-4">Item</th>
                    <th className="py-3 px-4">Amount &amp; Payment</th>
                    <th className="py-3 px-4 text-center">Stage</th>
                    <th className="py-3 px-4 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filteredJobs.map((job) => {
                    const badge = stageBadge(job.stage, job.isPCB);
                    return (
                      <tr key={job.key} className="hover:bg-slate-50/80 transition">
                        <td className="py-3 px-4">
                          <span className="font-mono font-bold text-slate-900 block">
                            {job.reference}
                          </span>
                          <span
                            className={`inline-block px-1.5 py-0.5 rounded text-[10px] font-bold mt-0.5 border ${
                              job.isPCB
                                ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                                : "bg-blue-50 text-blue-700 border-blue-200"
                            }`}
                          >
                            {job.isPCB ? "PCB" : "3D Print"}
                          </span>
                        </td>

                        <td className="py-3 px-4">
                          <span className="font-bold text-slate-900 block">{job.customerName}</span>
                          {job.customerContact && (
                            <span className="text-[10px] text-slate-400 block">{job.customerContact}</span>
                          )}
                        </td>

                        <td className="py-3 px-4">
                          <span className="font-medium text-slate-800 block truncate max-w-[210px]">
                            {job.itemTitle}
                          </span>
                          <span className="text-[10px] text-slate-500 block">{job.itemMeta}</span>
                        </td>

                        <td className="py-3 px-4">
                          {job.total > 0 ? (
                            <div className="space-y-0.5">
                              <div className="flex items-center gap-2">
                                <span className="font-mono font-bold text-slate-900">
                                  {formatLKR(job.total.toFixed(2))}
                                </span>
                                {job.invoice && (
                                  <span
                                    className={`px-1.5 py-0.5 rounded text-[10px] font-bold border ${
                                      job.paymentStatus === "PAID"
                                        ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                                        : job.paymentStatus === "PARTIALLY_PAID"
                                        ? "bg-amber-50 text-amber-700 border-amber-200"
                                        : "bg-rose-50 text-rose-700 border-rose-200"
                                    }`}
                                  >
                                    {job.paymentStatus === "PARTIALLY_PAID"
                                      ? "Partial"
                                      : job.paymentStatus === "PAID"
                                      ? "Paid"
                                      : "Unpaid"}
                                  </span>
                                )}
                              </div>
                              {job.invoice && job.balance > 0 && (
                                <span className="text-[10px] text-rose-600 font-mono block">
                                  Due: {formatLKR(job.balance.toFixed(2))}
                                </span>
                              )}
                              {job.paymentCollectedBy && (
                                <span className="text-[10px] text-slate-400 block">
                                  Collected by {job.paymentCollectedBy}
                                </span>
                              )}
                            </div>
                          ) : (
                            <span className="text-[11px] text-slate-400 font-medium">
                              Not priced yet
                            </span>
                          )}
                        </td>

                        <td className="py-3 px-4 text-center">
                          <span className={`px-2 py-0.5 rounded text-[10px] font-bold border whitespace-nowrap ${badge.cls}`}>
                            {badge.label}
                          </span>
                        </td>

                        <td className="py-3 px-4">
                          <div className="flex flex-wrap items-center justify-end gap-1.5">
                            {/* Download Customer STL (renamed with customer, filename, timestamp) */}
                            {job.slicingJobId && !job.isPCB && (
                              <button
                                type="button"
                                onClick={async () => {
                                  try {
                                    const token = getStoredToken();
                                    const params = new URLSearchParams();
                                    if (job.customerName) {
                                      params.set("customer_name", job.customerName);
                                    }
                                    const res = await fetch(
                                      `/api/v1/3d-printing/jobs/${job.slicingJobId}/stl?${params.toString()}`,
                                      {
                                        headers: token ? { Authorization: `Bearer ${token}` } : {},
                                      }
                                    );
                                    if (!res.ok) {
                                      const errText = await res.text();
                                      throw new Error(errText || "Failed to download STL");
                                    }
                                    const cd = res.headers.get("content-disposition") || "";
                                    const match = cd.match(/filename="([^"]+)"/);
                                    const fallbackName = `${job.customerName}_${job.itemTitle}.stl`.replace(/[^A-Za-z0-9._-]+/g, "_");
                                    const filename = match ? match[1] : fallbackName;
                                    const blob = await res.blob();
                                    downloadBlob(blob, filename);
                                  } catch (err: any) {
                                    alert(err?.message || "Could not download STL file.");
                                  }
                                }}
                                title="Download customer STL (renamed with customer name & timestamp)"
                                className="px-2.5 py-1 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 border border-indigo-200 rounded text-[11px] font-semibold flex items-center gap-1 cursor-pointer"
                              >
                                <Download className="w-3 h-3" />
                                <span>STL</span>
                              </button>
                            )}

                            {/* Quote actions */}
                            {job.quote && !job.invoice && (
                              <button
                                type="button"
                                onClick={() => {
                                  setRevisionQuote(job.quote!);
                                  setRevisedAmount(
                                    job.quote!.final_amount_lkr ||
                                      job.quote!.technical_details?.suggested_price_lkr ||
                                      (parseFloat(job.quote!.estimated_amount_lkr || "0") > 0
                                        ? job.quote!.estimated_amount_lkr
                                        : "")
                                  );
                                  setRevisionNotes(job.quote!.price_revision_notes || "");
                                }}
                                className="px-2.5 py-1 bg-slate-100 hover:bg-slate-200 text-slate-800 rounded text-[11px] font-semibold cursor-pointer"
                              >
                                {job.stage === "NEEDS_PRICE" ? "Set Price" : "Revise Price"}
                              </button>
                            )}

                            {job.quote && !job.invoice && job.stage === "READY_TO_INVOICE" && (
                              <>
                                <button
                                  type="button"
                                  onClick={() => {
                                    setQuoteShareHint(null);
                                    setViewQuote({
                                      quote: job.quote!,
                                      reference: job.reference,
                                      customerName: job.customerName,
                                      customerContact: job.quote!.customer_phone || job.customerContact,
                                      itemTitle: job.itemTitle,
                                      itemMeta: job.itemMeta,
                                      total: job.total,
                                    });
                                  }}
                                  className="px-2.5 py-1 bg-blue-600 hover:bg-blue-500 text-white rounded text-[11px] font-bold flex items-center gap-1 cursor-pointer"
                                >
                                  <FileText className="w-3 h-3" />
                                  <span>Send Quote (PDF)</span>
                                </button>
                                <button
                                  type="button"
                                  onClick={() => handleGenerateInvoice(job.quote!.id)}
                                  className="px-2.5 py-1 bg-emerald-600 hover:bg-emerald-500 text-white rounded text-[11px] font-bold cursor-pointer"
                                >
                                  Issue Invoice
                                </button>
                              </>
                            )}

                            {/* Order production actions */}
                            {job.order && job.order.status === "QUEUED" && job.total > 0 && (
                              <button
                                type="button"
                                disabled={updatingId === job.order.id}
                                onClick={() => handleUpdateStatus(job.order!.id, "COMPLETED")}
                                className="px-2.5 py-1 bg-emerald-600 hover:bg-emerald-500 text-white rounded text-[11px] font-bold flex items-center gap-1 cursor-pointer"
                              >
                                <CheckCircle2 className="w-3 h-3" />
                                <span>{job.isPCB ? "Done Milling" : "Done Printing"}</span>
                              </button>
                            )}

                            {job.order && job.order.status === "COMPLETED" && (
                              <button
                                type="button"
                                disabled={updatingId === job.order.id}
                                onClick={() => handleUpdateStatus(job.order!.id, "DELIVERED")}
                                className="px-2.5 py-1 bg-blue-600 hover:bg-blue-500 text-white rounded text-[11px] font-bold flex items-center gap-1 cursor-pointer"
                              >
                                <Truck className="w-3 h-3" />
                                <span>Delivered</span>
                              </button>
                            )}

                            {/* Payment action */}
                            {job.order && job.order.payment_status !== "PAID" && job.total > 0 && (
                              <button
                                type="button"
                                onClick={() => openPaymentModal(job.order!, job.balance)}
                                className="px-2.5 py-1 bg-blue-600 hover:bg-blue-500 text-white rounded text-[11px] font-bold cursor-pointer"
                              >
                                Pay
                              </button>
                            )}

                            {/* Invoice PDF / WhatsApp action */}
                            {job.invoice && (
                              <button
                                type="button"
                                onClick={() => setViewInvoice(job.invoice!)}
                                className="px-2.5 py-1 bg-slate-900 hover:bg-slate-700 text-white rounded text-[11px] font-bold flex items-center gap-1 cursor-pointer"
                              >
                                <Receipt className="w-3 h-3" />
                                <span>Invoice</span>
                              </button>
                            )}

                            {/* Details / Review drawer for orders */}
                            {job.order && (
                              <button
                                type="button"
                                onClick={() => handleOpenOrderReview(job.order!)}
                                className="px-2.5 py-1 bg-slate-100 hover:bg-slate-200 text-slate-800 rounded text-[11px] font-semibold cursor-pointer"
                              >
                                Details
                              </button>
                            )}
                          </div>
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
                    <span className="font-semibold">Suggested Price</span>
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

      {/* Modal: Send Official Quotation PDF */}
      {viewQuote && (() => {
        const q = viewQuote.quote;
        const issueDateStr = new Date(q.created_at || Date.now()).toISOString().slice(0, 10);
        const validUntilStr = q.valid_until
          ? new Date(q.valid_until).toISOString().slice(0, 10)
          : null;
        const quoteItems =
          q.items && q.items.length > 0
            ? q.items.map((it) => {
                const qty = Math.max(1, it.quantity || 1);
                const unit = qty > 0 ? viewQuote.total / qty : viewQuote.total;
                return {
                  description: `${it.title}${it.material ? ` (${it.material})` : ""}${viewQuote.itemMeta ? ` — ${viewQuote.itemMeta}` : ""}`,
                  quantity: qty,
                  unitPrice: formatLKR(unit.toFixed(2)),
                  total: formatLKR(viewQuote.total.toFixed(2)),
                };
              })
            : [
                {
                  description: `${viewQuote.itemTitle}${viewQuote.itemMeta ? ` — ${viewQuote.itemMeta}` : ""}`,
                  quantity: 1,
                  unitPrice: formatLKR(viewQuote.total.toFixed(2)),
                  total: formatLKR(viewQuote.total.toFixed(2)),
                },
              ];
        const quoteMessage = [
          `*Vision Craft Quotation*`,
          `Ref: *${viewQuote.reference}*`,
          `Customer: ${viewQuote.customerName}`,
          `Item: ${viewQuote.itemTitle}`,
          `Details: ${viewQuote.itemMeta}`,
          `*Quoted Price: ${formatLKR(viewQuote.total.toFixed(2))}*`,
          ...(validUntilStr ? [`Valid Until: ${validUntilStr}`] : []),
          ...(q.price_revision_notes ? [`Notes: ${q.price_revision_notes}`] : []),
          ``,
          `Please reply to confirm this quote so we can proceed and issue your invoice.`,
          `Thank you for choosing Vision Craft!`,
        ].join("\n");

        return (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/70 backdrop-blur-sm p-4 animate-in fade-in">
            <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 w-full max-w-[230mm] overflow-hidden flex flex-col max-h-[92vh]">
              <div className="bg-slate-900 px-6 py-4 text-white flex items-center justify-between shrink-0 print:hidden">
                <h3 className="text-sm font-bold">Official Quotation: {viewQuote.reference}</h3>
                <button
                  onClick={() => {
                    setViewQuote(null);
                    setQuoteShareHint(null);
                  }}
                  className="text-slate-400 hover:text-white cursor-pointer"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>

              <div className="p-4 sm:p-6 overflow-auto bg-slate-100">
                <div
                  ref={quoteSheetRef}
                  className="invoice-print-sheet w-[210mm] min-w-[210mm] min-h-[297mm] mx-auto border-2 border-slate-800 p-10 text-xs text-slate-900 bg-white shadow-sm flex flex-col justify-between box-border"
                >
                  <div className="space-y-6">
                    {/* Top Header */}
                    <div className="flex flex-row justify-between items-start gap-6">
                      <div className="flex flex-col">
                        <Image
                          src="/logo.png"
                          alt="Vision Craft"
                          width={175}
                          height={84}
                          className="object-contain"
                        />
                      </div>

                      <div className="text-right space-y-1">
                        <h2 className="text-3xl font-normal tracking-wide text-slate-950">
                          QUOTATION
                        </h2>
                        <p className="text-sm font-medium text-slate-800">Date: {issueDateStr}</p>
                        {validUntilStr && (
                          <p className="text-xs font-medium text-slate-600">Valid Until: {validUntilStr}</p>
                        )}
                        <p className="text-sm font-semibold text-slate-900">
                          QUOTE REF: <span className="font-mono">{viewQuote.reference}</span>
                        </p>
                      </div>
                    </div>

                    {/* Company & Customer Address */}
                    <div className="grid grid-cols-2 gap-8 pt-1">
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
                          PREPARED FOR
                        </p>
                        <p className="font-semibold text-slate-800">{viewQuote.customerName}</p>
                        {q.customer_phone && <p className="text-slate-700">{q.customer_phone}</p>}
                        {q.customer_email && <p className="text-slate-700">{q.customer_email}</p>}
                      </div>
                    </div>

                    {/* JOB Bar */}
                    <div className="bg-gradient-to-b from-blue-100 to-blue-200/80 border border-blue-300 px-3 py-1.5 font-bold text-slate-950">
                      JOB &ndash; {viewQuote.itemTitle}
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
                          {quoteItems.map((item, idx) => (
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
                      <div className="w-[62%] border-2 border-blue-900 px-4 py-3 space-y-2">
                        <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-2 text-base font-black text-slate-950">
                          <span>QUOTED TOTAL</span>
                          <span>:</span>
                          <span className="text-right font-mono">{formatLKR(viewQuote.total.toFixed(2))}</span>
                        </div>
                        <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-2 text-xs pt-1 text-slate-800">
                          <span>Payment Terms</span>
                          <span>:</span>
                          <span className="text-right font-medium">50% In Advance on Confirmation</span>
                        </div>
                      </div>
                    </div>

                    {q.price_revision_notes && (
                      <div className="border border-slate-300 bg-slate-50 rounded p-3 text-xs text-slate-700">
                        <p className="font-bold text-slate-900 mb-1">Notes</p>
                        <p className="whitespace-pre-line">{q.price_revision_notes}</p>
                      </div>
                    )}
                  </div>

                  {/* Footer */}
                  <div className="space-y-4 pt-10 text-center">
                    <p className="italic font-bold text-slate-600 tracking-wide">
                      Please reply to confirm this quotation so we can proceed and issue your invoice.
                    </p>
                    <p className="text-[11px] text-slate-500">
                      This is a quotation, not a tax invoice. Prices remain valid until the date stated above.
                    </p>
                  </div>
                </div>
              </div>

              <div className="px-6 py-3 bg-slate-50 border-t border-slate-200 flex flex-col gap-2 shrink-0 print:hidden">
                {lastQuoteEmailLog && (
                  <div
                    className={`text-[11px] rounded-lg px-3 py-1.5 border flex flex-wrap items-center justify-between gap-2 ${
                      lastQuoteEmailLog.status === "SENT"
                        ? "text-emerald-800 bg-emerald-50 border-emerald-200"
                        : "text-rose-800 bg-rose-50 border-rose-200"
                    }`}
                  >
                    <span>
                      Last email: <strong>{lastQuoteEmailLog.status}</strong> to{" "}
                      <span className="font-mono">{lastQuoteEmailLog.recipient_email}</span>
                    </span>
                    <span className="text-[10px] opacity-80">
                      {new Date(lastQuoteEmailLog.created_at).toLocaleString()}
                    </span>
                  </div>
                )}
                {quoteShareHint && (
                  <div className="text-[11px] text-emerald-800 bg-emerald-50 border border-emerald-200 rounded-lg px-3 py-1.5">
                    {quoteShareHint}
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
                      <span>Print Quotation</span>
                    </button>
                    <button
                      type="button"
                      disabled={quotePdfBusy}
                      onClick={async () => {
                        if (!quoteSheetRef.current) return;
                        setQuoteShareHint(null);
                        try {
                          let blob = readyQuotePdf;
                          if (!blob) {
                            setQuotePdfBusy(true);
                            blob = await generateInvoicePdfBlob(quoteSheetRef.current);
                            setReadyQuotePdf(blob);
                          }
                          downloadBlob(blob, `${viewQuote.reference}.pdf`);
                        } catch (err: any) {
                          setQuoteShareHint("Could not generate PDF: " + (err?.message || "Unknown error"));
                        } finally {
                          setQuotePdfBusy(false);
                        }
                      }}
                      className="px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white rounded-lg text-xs font-bold transition flex items-center space-x-1.5 cursor-pointer disabled:opacity-50"
                    >
                      <Download className="w-3.5 h-3.5" />
                      <span>{quotePdfBusy && !readyQuotePdf ? "Preparing PDF..." : "Download PDF"}</span>
                    </button>
                    <a
                      href={buildWhatsAppUrl(quoteMessage, viewQuote.customerContact)}
                      target="_blank"
                      rel="noopener noreferrer"
                      onClick={() =>
                        setQuoteShareHint(
                          `Opened ${viewQuote.customerName}'s WhatsApp chat — after sending the message, tap "Share PDF" to send ${viewQuote.reference}.pdf.`
                        )
                      }
                      className="px-4 py-2 bg-emerald-600 hover:bg-emerald-500 text-white rounded-lg text-xs font-bold transition flex items-center space-x-1.5"
                    >
                      <span>Send Quote Message</span>
                    </a>
                    <button
                      type="button"
                      disabled={quotePdfBusy && !readyQuotePdf}
                      onClick={async () => {
                        setQuoteShareHint(null);
                        if (!readyQuotePdf) {
                          setQuoteShareHint("PDF is still preparing — wait a second and tap Share PDF again.");
                          return;
                        }
                        try {
                          const result = await sharePdfFileOnly({
                            pdfBlob: readyQuotePdf,
                            filename: `${viewQuote.reference}.pdf`,
                            title: `Vision Craft Quotation ${viewQuote.reference}`,
                          });
                          if (result === "downloaded") {
                            setQuoteShareHint(
                              `Downloaded ${viewQuote.reference}.pdf — attach/drop it into ${viewQuote.customerName}'s WhatsApp chat.`
                            );
                          }
                        } catch (err: any) {
                          setQuoteShareHint("Could not share PDF: " + (err?.message || "Unknown error"));
                        }
                      }}
                      className="px-4 py-2 bg-indigo-600 hover:bg-indigo-500 text-white rounded-lg text-xs font-bold transition flex items-center space-x-1.5 cursor-pointer disabled:opacity-50"
                    >
                      <span>{quotePdfBusy && !readyQuotePdf ? "Preparing PDF..." : "Share PDF"}</span>
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        setEmailModalTarget({
                          type: "quotation",
                          id: q.id,
                          number: viewQuote.reference,
                          customerName: viewQuote.customerName,
                          defaultEmail: q.customer_email || "",
                        })
                      }
                      className="px-4 py-2 bg-sky-600 hover:bg-sky-500 text-white rounded-lg text-xs font-bold transition flex items-center space-x-1.5 cursor-pointer"
                    >
                      <Mail className="w-3.5 h-3.5" />
                      <span>
                        {lastQuoteEmailLog?.status === "SENT" ? "Resend Email" : "Send Quotation"}
                      </span>
                    </button>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setViewQuote(null);
                      setQuoteShareHint(null);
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

      {/* Modal: View Official Invoice */}
      {viewInvoice && (() => {
        const linkedOrder = viewInvoice.order_id
          ? orders.find((o) => o.id === viewInvoice.order_id)
          : undefined;
        const linkedQuote = viewInvoice.quotation_id
          ? quotations.find((q) => q.id === viewInvoice.quotation_id)
          : undefined;
        const subtotalVal = parseFloat(viewInvoice.subtotal_lkr || "0") || 0;
        const sourceItems =
          linkedOrder && linkedOrder.items && linkedOrder.items.length > 0
            ? linkedOrder.items
            : linkedQuote && linkedQuote.items && linkedQuote.items.length > 0
            ? linkedQuote.items
            : null;
        const sourceItemsSum = sourceItems
          ? sourceItems.reduce((sum, it) => sum + (parseFloat(it.total_price_lkr || "0") || 0), 0)
          : 0;
        const lineItems: Array<{ description: string; quantity: number; unitPrice: string; total: string }> =
          sourceItems
            ? sourceItems.map((it) => {
                const qty = Math.max(1, it.quantity || 1);
                let itemTotal = parseFloat(it.total_price_lkr || "0") || 0;
                let itemUnit = parseFloat(it.unit_price_lkr || "0") || 0;

                // Fallback to invoice subtotal when quote-only items were saved with Rs. 0.00
                if (sourceItemsSum <= 0 && subtotalVal > 0 && sourceItems.length === 1) {
                  itemTotal = subtotalVal;
                  itemUnit = subtotalVal / qty;
                } else if (itemTotal <= 0 && itemUnit > 0) {
                  itemTotal = itemUnit * qty;
                } else if (itemUnit <= 0 && itemTotal > 0) {
                  itemUnit = itemTotal / qty;
                }

                return {
                  description: `${it.title}${it.material ? ` (${it.material})` : ""}`,
                  quantity: qty,
                  unitPrice: formatLKR(itemUnit.toFixed(2)),
                  total: formatLKR(itemTotal.toFixed(2)),
                };
              })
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

              <div className="p-4 sm:p-6 overflow-auto bg-slate-100">
                {/* Template-matched Vision Craft A4 Invoice Document */}
                <div
                  ref={invoiceSheetRef}
                  className="invoice-print-sheet w-[210mm] min-w-[210mm] min-h-[297mm] mx-auto border-2 border-slate-800 p-10 text-xs text-slate-900 bg-white shadow-sm flex flex-col justify-between box-border"
                >
                  <div className="space-y-6">
                  {/* Top Header */}
                  <div className="flex flex-row justify-between items-start gap-6">
                    <div className="flex flex-col">
                      <Image
                        src="/logo.png"
                        alt="Vision Craft"
                        width={175}
                        height={84}
                        className="object-contain"
                      />
                    </div>

                    <div className="text-right space-y-1">
                      <h2 className="text-3xl font-normal tracking-wide text-slate-950">
                        PRO FORMA INVOICE
                      </h2>
                      <p className="text-sm font-medium text-slate-800">{issueDateStr}</p>
                      <p className="text-sm font-semibold text-slate-900">
                        INVOICE NO: <span className="font-mono">{viewInvoice.invoice_number}</span>
                      </p>
                    </div>
                  </div>

                  {/* Company & Delivery Address */}
                  <div className="grid grid-cols-2 gap-8 pt-1">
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
                    <div className="w-[62%] border-2 border-blue-900 px-4 py-3 space-y-2">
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
                {lastInvoiceEmailLog && (
                  <div
                    className={`text-[11px] rounded-lg px-3 py-1.5 border flex flex-wrap items-center justify-between gap-2 ${
                      lastInvoiceEmailLog.status === "SENT"
                        ? "text-emerald-800 bg-emerald-50 border-emerald-200"
                        : "text-rose-800 bg-rose-50 border-rose-200"
                    }`}
                  >
                    <span>
                      Last email: <strong>{lastInvoiceEmailLog.status}</strong> to{" "}
                      <span className="font-mono">{lastInvoiceEmailLog.recipient_email}</span>
                    </span>
                    <span className="text-[10px] opacity-80">
                      {new Date(lastInvoiceEmailLog.created_at).toLocaleString()}
                    </span>
                  </div>
                )}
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
                      disabled={invoicePdfBusy && !readyInvoicePdf}
                      onClick={async () => {
                        if (!invoiceSheetRef.current) return;
                        setInvoiceShareHint(null);
                        try {
                          let blob = readyInvoicePdf;
                          if (!blob) {
                            setInvoicePdfBusy(true);
                            blob = await generateInvoicePdfBlob(invoiceSheetRef.current);
                            setReadyInvoicePdf(blob);
                          }
                          downloadBlob(blob, `${viewInvoice.invoice_number}.pdf`);
                        } catch (err: any) {
                          setInvoiceShareHint("Could not generate PDF: " + (err?.message || "Unknown error"));
                        } finally {
                          setInvoicePdfBusy(false);
                        }
                      }}
                      className="px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white rounded-lg text-xs font-bold transition flex items-center space-x-1.5 cursor-pointer disabled:opacity-50"
                    >
                      <Download className="w-3.5 h-3.5" />
                      <span>{invoicePdfBusy && !readyInvoicePdf ? "Preparing PDF..." : "Download PDF"}</span>
                    </button>
                    <a
                      href={buildWhatsAppUrl(
                        [
                          `*Vision Craft Pro Forma Invoice*`,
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
                        ].join("\n"),
                        viewInvoice.customer_phone
                      )}
                      target="_blank"
                      rel="noopener noreferrer"
                      onClick={() =>
                        setInvoiceShareHint(
                          `Opened ${viewInvoice.customer_name}'s WhatsApp chat — after sending the message, tap "Share PDF" to send ${viewInvoice.invoice_number}.pdf.`
                        )
                      }
                      className="px-4 py-2 bg-emerald-600 hover:bg-emerald-500 text-white rounded-lg text-xs font-bold transition flex items-center space-x-1.5"
                    >
                      <span>Send Invoice Message</span>
                    </a>
                    <button
                      type="button"
                      disabled={invoicePdfBusy && !readyInvoicePdf}
                      onClick={async () => {
                        setInvoiceShareHint(null);
                        if (!readyInvoicePdf) {
                          setInvoiceShareHint("PDF is still preparing — wait a second and tap Share PDF again.");
                          return;
                        }
                        try {
                          const result = await sharePdfFileOnly({
                            pdfBlob: readyInvoicePdf,
                            filename: `${viewInvoice.invoice_number}.pdf`,
                            title: `Vision Craft Invoice ${viewInvoice.invoice_number}`,
                          });
                          if (result === "downloaded") {
                            setInvoiceShareHint(
                              `Downloaded ${viewInvoice.invoice_number}.pdf — attach/drop it into ${viewInvoice.customer_name}'s WhatsApp chat.`
                            );
                          }
                        } catch (err: any) {
                          setInvoiceShareHint("Could not share PDF: " + (err?.message || "Unknown error"));
                        }
                      }}
                      className="px-4 py-2 bg-indigo-600 hover:bg-indigo-500 text-white rounded-lg text-xs font-bold transition flex items-center space-x-1.5 cursor-pointer disabled:opacity-50"
                    >
                      <span>{invoicePdfBusy && !readyInvoicePdf ? "Preparing PDF..." : "Share PDF"}</span>
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        setEmailModalTarget({
                          type: "invoice",
                          id: viewInvoice.id,
                          number: viewInvoice.invoice_number,
                          customerName: viewInvoice.customer_name,
                          defaultEmail: viewInvoice.customer_email || "",
                        })
                      }
                      className="px-4 py-2 bg-sky-600 hover:bg-sky-500 text-white rounded-lg text-xs font-bold transition flex items-center space-x-1.5 cursor-pointer"
                    >
                      <Mail className="w-3.5 h-3.5" />
                      <span>
                        {lastInvoiceEmailLog?.status === "SENT" ? "Resend Email" : "Send Invoice"}
                      </span>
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
                    {selectedReviewOrder.order_type === "PCB_PRINTING" ? "Single-Sided PCB Fabrication" : "FDM 3D Printing"} • Customer: {selectedReviewOrder.customer_name}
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
                        {(() => {
                          const linkedQ = selectedReviewOrder.quotation_id
                            ? quotations.find((q) => q.id === selectedReviewOrder.quotation_id)
                            : undefined;
                          const td = selectedReviewOrder.technical_details || linkedQ?.technical_details || {};
                          const x = td.dimensions_x_mm ?? td.width_mm ?? linkedQ?.technical_details?.dimensions_x_mm;
                          const y = td.dimensions_y_mm ?? td.depth_mm ?? linkedQ?.technical_details?.dimensions_y_mm;
                          const z = td.dimensions_z_mm ?? td.height_mm ?? linkedQ?.technical_details?.dimensions_z_mm;
                          const fmt = (v: unknown) => {
                            const n = parseFloat(String(v ?? ""));
                            if (!Number.isFinite(n) || n <= 0) return "-";
                            return Number.isInteger(n) ? String(n) : n.toFixed(1).replace(/\.0$/, "");
                          };
                          return `${fmt(x)} × ${fmt(y)} × ${fmt(z)} mm`;
                        })()}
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
                        ? "Suggested Price"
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

      {/* Modal: Send Quotation or Invoice via Gmail SMTP */}
      {emailModalTarget && (
        <SendEmailModal
          open={true}
          documentType={emailModalTarget.type}
          documentId={emailModalTarget.id}
          documentNumber={emailModalTarget.number}
          customerName={emailModalTarget.customerName}
          defaultEmail={emailModalTarget.defaultEmail}
          pdfBlob={emailModalTarget.type === "quotation" ? readyQuotePdf : readyInvoicePdf}
          pdfGenerating={emailModalTarget.type === "quotation" ? quotePdfBusy : invoicePdfBusy}
          onClose={() => setEmailModalTarget(null)}
          onSent={(log) => {
            if (emailModalTarget.type === "quotation") {
              setLastQuoteEmailLog(log);
            } else {
              setLastInvoiceEmailLog(log);
            }
          }}
        />
      )}
    </div>
  );
}
