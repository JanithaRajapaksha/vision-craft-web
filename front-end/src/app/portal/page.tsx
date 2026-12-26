"use client";

import { useState, useEffect, useRef } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import Image from "next/image";
import { getStoredUser, getStoredToken, clearAuthSession, AuthUser, isFounder } from "@/lib/auth";
import { formatLKR } from "@/lib/utils";
import { downloadBlob, generateInvoicePdfBlob } from "@/lib/invoice-pdf";
import { ThemeToggle } from "@/components/theme/theme-toggle";
import {
  FileText,
  ShoppingBag,
  PlusCircle,
  Cpu,
  Layers,
  LogOut,
  User,
  Clock,
  CheckCircle2,
  AlertCircle,
  Truck,
  RefreshCw,
  Phone,
  Mail,
  ShieldCheck,
  X,
  Printer,
  Receipt,
  Download,
  Check,
} from "lucide-react";

interface QuotationItem {
  id: string;
  title: string;
  material: string;
  filament_grams?: string;
  quantity: number;
  unit_price_lkr?: string;
  total_price_lkr?: string;
}

interface CustomerInvoice {
  id: string;
  invoice_number: string;
  quotation_id: string;
  customer_name: string;
  customer_phone?: string;
  customer_email?: string;
  subtotal_lkr?: string;
  discount_lkr?: string;
  total_amount_lkr: string;
  status: string;
  issue_date: string;
  due_date: string;
  notes?: string;
  created_by_partner: string;
  created_at: string;
}

interface CustomerQuotation {
  id: string;
  quotation_number: string;
  status: string;
  subtotal_lkr?: string;
  total_amount_lkr?: string;
  estimated_amount_lkr?: string;
  final_amount_lkr?: string | null;
  price_revision_notes?: string;
  estimate_notice?: string;
  valid_until: string;
  notes?: string;
  created_at: string;
  items: QuotationItem[];
  invoice?: CustomerInvoice;
}

interface OrderItem {
  id: string;
  title: string;
  material: string;
  quantity: number;
  unit_price_lkr?: string;
  total_price_lkr?: string;
}

interface CustomerOrder {
  id: string;
  order_number: string;
  status: string;
  payment_status: string;
  paid_amount_lkr?: string;
  total_amount_lkr?: string;
  final_amount_lkr?: string | null;
  created_at: string;
  items: OrderItem[];
}

export default function CustomerPortalPage() {
  const router = useRouter();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [activeTab, setActiveTab] = useState<"quotations" | "invoices" | "orders" | "profile">("quotations");

  const [quotations, setQuotations] = useState<CustomerQuotation[]>([]);
  const [orders, setOrders] = useState<CustomerOrder[]>([]);
  const [invoices, setInvoices] = useState<CustomerInvoice[]>([]);
  const [loading, setLoading] = useState(true);

  // Invoice Inspection Modal
  const [selectedInvoice, setSelectedInvoice] = useState<CustomerInvoice | null>(null);
  const portalInvoiceRef = useRef<HTMLDivElement | null>(null);
  const [portalPdfBusy, setPortalPdfBusy] = useState(false);

  // New Request Modal State
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [serviceType, setServiceType] = useState("3D_PRINTING");
  const [requestTitle, setRequestTitle] = useState("");
  const [requestDescription, setRequestDescription] = useState("");
  const [requestQuantity, setRequestQuantity] = useState(1);
  const [requestNotes, setRequestNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [actionLoadingId, setActionLoadingId] = useState<string | null>(null);
  const [submitFeedback, setSubmitFeedback] = useState<{ type: "success" | "error"; text: string } | null>(null);

  useEffect(() => {
    const currentUser = getStoredUser();
    const token = getStoredToken();

    if (!currentUser || !token) {
      router.push("/login?redirect=/portal");
      return;
    }

    setUser(currentUser);
    fetchCustomerData(token);
  }, [router]);

  const fetchCustomerData = async (token: string) => {
    try {
      setLoading(true);
      const headers = { Authorization: `Bearer ${token}` };

      // 1. Fetch Customer Quotations
      const quotesRes = await fetch("/api/v1/commercial/my-quotations", { headers });
      if (quotesRes.ok) {
        const qData = await quotesRes.json();
        setQuotations(qData);
      }

      // 2. Fetch Customer Orders
      const ordersRes = await fetch("/api/v1/commercial/my-orders", { headers });
      if (ordersRes.ok) {
        const oData = await ordersRes.json();
        setOrders(oData);
      }

      // 3. Fetch Customer Invoices
      const invoicesRes = await fetch("/api/v1/commercial/my-invoices", { headers });
      if (invoicesRes.ok) {
        const iData = await invoicesRes.json();
        setInvoices(iData);
      }
    } catch (err) {
      console.error("Failed to load customer records:", err);
    } finally {
      setLoading(false);
    }
  };

  // Accept Initial Estimated Quotation to proceed to technical review
  const handleAcceptEstimate = async (quotationId: string) => {
    setActionLoadingId(quotationId);
    try {
      const token = getStoredToken();
      const res = await fetch(`/api/v1/commercial/quotations/${quotationId}/accept-estimate`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error("Failed to accept estimate.");
      const updated = await res.json();
      setQuotations((prev) => prev.map((q) => (q.id === quotationId ? updated : q)));
    } catch (err: any) {
      alert(err.message || "Could not accept estimate.");
    } finally {
      setActionLoadingId(null);
    }
  };

  // Customer Approves Revised Price
  const handleApproveRevisedPrice = async (quotationId: string) => {
    setActionLoadingId(quotationId);
    try {
      const token = getStoredToken();
      const res = await fetch(`/api/v1/commercial/quotations/${quotationId}/customer-confirm-revision`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ confirmed: true }),
      });
      if (!res.ok) throw new Error("Failed to approve revised price.");
      const updated = await res.json();
      setQuotations((prev) => prev.map((q) => (q.id === quotationId ? updated : q)));
    } catch (err: any) {
      alert(err.message || "Could not approve price.");
    } finally {
      setActionLoadingId(null);
    }
  };

  const handleCreateRequest = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setSubmitFeedback(null);

    const token = getStoredToken();
    if (!token) return;

    try {
      const res = await fetch("/api/v1/commercial/customer-request", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          service_type: serviceType,
          title: requestTitle.trim(),
          description: requestDescription.trim(),
          quantity: requestQuantity,
          notes: requestNotes.trim() || undefined,
        }),
      });

      if (!res.ok) {
        const errorData = await res.json();
        throw new Error(errorData.detail || "Failed to submit request.");
      }

      setSubmitFeedback({
        type: "success",
        text: "Your request has been submitted successfully! Our engineering team will review it and calculate your initial quotation.",
      });

      // Clear form & refresh
      setRequestTitle("");
      setRequestDescription("");
      setRequestQuantity(1);
      setRequestNotes("");
      await fetchCustomerData(token);

      setTimeout(() => {
        setIsModalOpen(false);
        setSubmitFeedback(null);
      }, 2000);
    } catch (err: any) {
      setSubmitFeedback({
        type: "error",
        text: err.message || "Failed to submit inquiry. Please try again.",
      });
    } finally {
      setSubmitting(false);
    }
  };

  const handleSignOut = () => {
    clearAuthSession();
    router.push("/");
  };

  if (!user) {
    return (
      <div className="min-h-screen bg-slate-900 flex items-center justify-center">
        <div className="w-8 h-8 border-2 border-blue-500 border-t-transparent rounded-full animate-spin" />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col font-sans">
      {/* Top Header */}
      <header className="bg-slate-900 border-b border-slate-800 text-white sticky top-0 z-30">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
          <div className="flex items-center space-x-4">
            <Link href="/" className="flex items-center space-x-2.5">
              <div className="w-8 h-8 rounded-lg overflow-hidden bg-slate-800 flex items-center justify-center shrink-0 border border-slate-700 shadow-md">
                <Image
                  src="/logo-icon.png"
                  alt="VisionCraft"
                  width={32}
                  height={32}
                  className="object-contain"
                  priority
                />
              </div>
              <span className="font-bold text-base tracking-tight text-white">
                VisionCraft
              </span>
            </Link>

            <nav className="hidden md:flex items-center space-x-1 pl-4 border-l border-slate-800 text-xs">
              <Link href="/" className="text-slate-400 hover:text-white px-2.5 py-1.5 rounded-lg transition">
                Home
              </Link>
              <Link href="/3d-printing" className="text-slate-400 hover:text-white px-2.5 py-1.5 rounded-lg transition">
                3D Printing
              </Link>
              <Link href="/engineering" className="text-slate-400 hover:text-white px-2.5 py-1.5 rounded-lg transition">
                PCB Printing
              </Link>
            </nav>
          </div>

          <div className="flex items-center space-x-3">
            <ThemeToggle variant="dark" />
            {isFounder(user) && (
              <Link
                href="/admin"
                className="text-xs font-semibold px-2.5 py-1 bg-amber-500/20 text-amber-300 border border-amber-500/30 rounded-full hover:bg-amber-500/30 transition"
              >
                Accounts &rarr;
              </Link>
            )}

            <div className="flex items-center space-x-2 bg-slate-800/80 px-3 py-1.5 rounded-lg border border-slate-700/60 text-xs">
              <div className="w-6 h-6 rounded-full bg-blue-600 text-white font-bold flex items-center justify-center text-[11px]">
                {user.full_name.charAt(0)}
              </div>
              <span className="text-slate-200 font-medium hidden sm:inline">{user.full_name}</span>
            </div>

            <button
              onClick={handleSignOut}
              className="p-1.5 text-slate-400 hover:text-rose-400 hover:bg-slate-800 rounded-lg transition cursor-pointer"
              title="Sign Out"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </div>
      </header>

      {/* Main Container */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {/* Welcome Banner */}
        <div className="bg-gradient-to-r from-blue-900 to-slate-900 rounded-2xl p-6 md:p-8 text-white shadow-lg mb-8 border border-blue-800/40 relative overflow-hidden">
          <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-6">
            <div>
              <div className="inline-flex items-center space-x-2 bg-blue-500/20 border border-blue-400/30 px-3 py-1 rounded-full text-xs font-medium text-blue-300 mb-3">
                <ShieldCheck className="w-3.5 h-3.5" />
                <span>Verified Customer Portal</span>
              </div>
              <h1 className="text-2xl md:text-3xl font-extrabold tracking-tight">
                Welcome back, {user.full_name}
              </h1>
              <p className="text-slate-300 text-sm mt-1 max-w-xl">
                Submit 3D models for automated slicing, track your CNC PCB printing jobs, review quotation estimates, and download official invoices.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <button
                onClick={() => setIsModalOpen(true)}
                className="px-4 py-2.5 bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold rounded-xl shadow-md transition flex items-center space-x-2 cursor-pointer"
              >
                <PlusCircle className="w-4 h-4" />
                <span>Request Custom Quote</span>
              </button>
              <Link
                href="/3d-printing"
                className="px-4 py-2.5 bg-slate-800/90 hover:bg-slate-700 text-slate-200 text-xs font-semibold rounded-xl border border-slate-700 transition flex items-center space-x-2"
              >
                <Layers className="w-4 h-4 text-blue-400" />
                <span>Upload 3D STL Model</span>
              </Link>
            </div>
          </div>
        </div>

        {/* Navigation Tabs */}
        <div className="flex border-b border-slate-200 mb-6 space-x-6 overflow-x-auto text-xs sm:text-sm font-semibold">
          <button
            onClick={() => setActiveTab("quotations")}
            className={`pb-3.5 flex items-center space-x-2 transition border-b-2 cursor-pointer whitespace-nowrap ${
              activeTab === "quotations"
                ? "border-blue-600 text-blue-600 font-bold"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <FileText className="w-4 h-4" />
            <span>Quotes ({quotations.length})</span>
          </button>

          <button
            onClick={() => setActiveTab("invoices")}
            className={`pb-3.5 flex items-center space-x-2 transition border-b-2 cursor-pointer whitespace-nowrap ${
              activeTab === "invoices"
                ? "border-blue-600 text-blue-600 font-bold"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <Receipt className="w-4 h-4" />
            <span>Invoices ({invoices.length})</span>
          </button>

          <button
            onClick={() => setActiveTab("orders")}
            className={`pb-3.5 flex items-center space-x-2 transition border-b-2 cursor-pointer whitespace-nowrap ${
              activeTab === "orders"
                ? "border-blue-600 text-blue-600 font-bold"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <ShoppingBag className="w-4 h-4" />
            <span>Orders ({orders.length})</span>
          </button>

          <button
            onClick={() => setActiveTab("profile")}
            className={`pb-3.5 flex items-center space-x-2 transition border-b-2 cursor-pointer whitespace-nowrap ${
              activeTab === "profile"
                ? "border-blue-600 text-blue-600 font-bold"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <User className="w-4 h-4" />
            <span>Profile</span>
          </button>
        </div>

        {/* ========================================================================= */}
        {/* Tab 1: Quotations (Estimated -> Technical Review -> Confirmed) */}
        {/* ========================================================================= */}
        {activeTab === "quotations" && (
          <div>
            {loading ? (
              <div className="bg-white rounded-xl border border-slate-200 p-12 text-center text-slate-500">
                <RefreshCw className="w-6 h-6 animate-spin mx-auto text-blue-500 mb-2" />
                <span className="text-xs">Loading quotation estimates...</span>
              </div>
            ) : quotations.length === 0 ? (
              <div className="bg-white rounded-xl border border-slate-200 p-12 text-center">
                <div className="w-12 h-12 bg-blue-50 text-blue-600 rounded-full flex items-center justify-center mx-auto mb-3">
                  <FileText className="w-6 h-6" />
                </div>
                <h3 className="text-base font-bold text-slate-800">No Quotations Yet</h3>
                <p className="text-xs text-slate-500 max-w-md mx-auto mt-1 mb-6">
                  You haven't requested any quotations yet. Upload a 3D STL model for instant slicing or inspect a Gerber file for CNC PCB printing.
                </p>
                <button
                  onClick={() => setIsModalOpen(true)}
                  className="px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold rounded-lg shadow-sm transition cursor-pointer"
                >
                  Submit a Quotation Request
                </button>
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {quotations.map((quote) => {
                  const isDraftOrPending = quote.status === "DRAFT" || quote.status === "PENDING_REVIEW";
                  const isAccepted = quote.status === "ESTIMATE_ACCEPTED";
                  const isPriceRevised = quote.status === "PRICE_REVISED";
                  const isConfirmed = quote.status === "CONFIRMED";
                  const isInvoiced = quote.status === "INVOICED" || Boolean(quote.invoice);

                  return (
                    <div
                      key={quote.id}
                      className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm hover:shadow-md transition flex flex-col justify-between"
                    >
                      <div>
                        {/* Header: Number & Status Badge */}
                        <div className="flex items-center justify-between mb-3">
                          <span className="font-mono text-xs font-bold text-blue-700 bg-blue-50 px-2 py-0.5 rounded border border-blue-200">
                            {quote.quotation_number}
                          </span>
                          <span
                            className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
                              isInvoiced
                                ? "bg-emerald-100 text-emerald-800 border border-emerald-300"
                                : isConfirmed
                                ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                                : isPriceRevised
                                ? "bg-amber-100 text-amber-800 border border-amber-300 animate-pulse"
                                : isAccepted
                                ? "bg-blue-100 text-blue-800 border border-blue-200"
                                : "bg-slate-100 text-slate-700"
                            }`}
                          >
                            {isInvoiced
                              ? "OFFICIAL INVOICE ISSUED"
                              : isConfirmed
                              ? "PRICE AGREED"
                              : isPriceRevised
                              ? "FINAL QUOTE READY (ACTION NEEDED)"
                              : isAccepted
                              ? "IN REVIEW"
                              : !quote.final_amount_lkr && !quote.total_amount_lkr
                              ? "QUOTE REQUESTED (AWAITING PRICE)"
                              : "INITIAL ESTIMATE"}
                          </span>
                        </div>

                        {/* Items Summary */}
                        <div className="space-y-2 mb-3">
                          {quote.items.map((item) => (
                            <div key={item.id} className="text-xs">
                              <span className="font-semibold text-slate-800 block">{item.title}</span>
                              <div className="text-slate-500 text-[11px] flex items-center flex-wrap gap-2 mt-0.5">
                                <span>Qty: {item.quantity}</span>
                                <span>•</span>
                                <span>{item.material}</span>
                                {parseFloat(item.filament_grams || "0") > 0 && (
                                  <>
                                    <span>•</span>
                                    <span>{item.filament_grams} g</span>
                                  </>
                                )}
                              </div>
                            </div>
                          ))}
                        </div>

                        {/* Notice */}
                        <div className="p-2.5 bg-amber-50/70 border border-amber-200/80 rounded-lg text-amber-900 text-[11px] leading-relaxed mb-3">
                          <span className="font-bold block text-amber-950">Notice:</span>
                          {quote.estimate_notice || "Our team will review your request and send you the final price."}
                        </div>

                        {/* Final Quote Ready Notice */}
                        {isPriceRevised && quote.final_amount_lkr && (
                          <div className="p-3 bg-blue-50 border border-blue-200 rounded-lg text-xs space-y-1.5 mb-3">
                            <div className="flex items-center justify-between">
                              <strong className="text-blue-900">Final Quote Sent</strong>
                              <span className="font-mono font-bold text-blue-700">
                                {formatLKR(quote.final_amount_lkr)}
                              </span>
                            </div>
                            {quote.price_revision_notes && (
                              <p className="text-[11px] text-blue-800 font-medium">
                                Notes: {quote.price_revision_notes}
                              </p>
                            )}
                          </div>
                        )}
                      </div>

                      {/* Footer & Actions */}
                      <div className="pt-3 border-t border-slate-100 space-y-2.5">
                        <div className="flex items-center justify-between">
                          <div>
                            <span className="text-[10px] text-slate-400 block uppercase font-bold">
                              {quote.final_amount_lkr ? "Final Price" : quote.total_amount_lkr ? "Estimated Amount" : "Price"}
                            </span>
                            {quote.final_amount_lkr || quote.total_amount_lkr ? (
                              <span className="font-mono text-base font-black text-slate-900">
                                {formatLKR(quote.final_amount_lkr || quote.total_amount_lkr!)}
                              </span>
                            ) : (
                              <span className="text-xs font-semibold text-slate-500">
                                Pending review
                              </span>
                            )}
                          </div>
                          <span className="text-[10px] text-slate-400">
                            {new Date(quote.created_at).toLocaleDateString()}
                          </span>
                        </div>

                        {/* Workflow Action Buttons */}
                        <div className="pt-1">
                          {isDraftOrPending && (quote.final_amount_lkr || quote.total_amount_lkr) && (
                            <button
                              type="button"
                              onClick={() => handleAcceptEstimate(quote.id)}
                              disabled={actionLoadingId === quote.id}
                              className="w-full py-2 px-3 bg-blue-600 hover:bg-blue-500 text-white rounded-lg text-xs font-bold transition shadow-xs cursor-pointer disabled:opacity-50 flex items-center justify-center space-x-1.5"
                            >
                              <Check className="w-3.5 h-3.5" />
                              <span>{actionLoadingId === quote.id ? "Accepting..." : "Accept Estimate & Request Review"}</span>
                            </button>
                          )}

                          {isDraftOrPending && !quote.final_amount_lkr && !quote.total_amount_lkr && (
                            <div className="py-2 text-center text-[11px] font-semibold text-slate-600 bg-slate-50 rounded-lg border border-slate-200">
                              Awaiting quote from our team.
                            </div>
                          )}

                          {isPriceRevised && quote.final_amount_lkr && (
                            <button
                              type="button"
                              onClick={() => handleApproveRevisedPrice(quote.id)}
                              disabled={actionLoadingId === quote.id}
                              className="w-full py-2 px-3 bg-emerald-600 hover:bg-emerald-500 text-white rounded-lg text-xs font-bold transition shadow-xs cursor-pointer disabled:opacity-50 flex items-center justify-center space-x-1.5"
                            >
                              <CheckCircle2 className="w-3.5 h-3.5" />
                              <span>{actionLoadingId === quote.id ? "Approving..." : "Approve Final Price"}</span>
                            </button>
                          )}

                          {isAccepted && (
                            <div className="py-2 text-center text-[11px] font-semibold text-blue-700 bg-blue-50 rounded-lg border border-blue-100">
                              Estimate accepted. Engineering team is verifying toolpaths & geometry.
                            </div>
                          )}

                          {isConfirmed && !isInvoiced && (
                            <div className="py-2 text-center text-[11px] font-semibold text-emerald-800 bg-emerald-50 rounded-lg border border-emerald-200">
                              Final price agreed! Business is preparing your official invoice.
                            </div>
                          )}

                          {isInvoiced && quote.invoice && (
                            <button
                              type="button"
                              onClick={() => setSelectedInvoice(quote.invoice!)}
                              className="w-full py-2 px-3 bg-emerald-600 hover:bg-emerald-500 text-white rounded-lg text-xs font-bold transition shadow-xs cursor-pointer flex items-center justify-center space-x-1.5"
                            >
                              <Receipt className="w-3.5 h-3.5" />
                              <span>View Official Invoice ({quote.invoice.invoice_number})</span>
                            </button>
                          )}
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}

        {/* ========================================================================= */}
        {/* Tab 2: Official Invoices */}
        {/* ========================================================================= */}
        {activeTab === "invoices" && (
          <div>
            {loading ? (
              <div className="bg-white rounded-xl border border-slate-200 p-12 text-center text-slate-500">
                <RefreshCw className="w-6 h-6 animate-spin mx-auto text-blue-500 mb-2" />
                <span className="text-xs">Loading official invoices...</span>
              </div>
            ) : invoices.length === 0 ? (
              <div className="bg-white rounded-xl border border-slate-200 p-12 text-center">
                <div className="w-12 h-12 bg-emerald-50 text-emerald-600 rounded-full flex items-center justify-center mx-auto mb-3">
                  <Receipt className="w-6 h-6" />
                </div>
                <h3 className="text-base font-bold text-slate-800">No Invoices Issued Yet</h3>
                <p className="text-xs text-slate-500 max-w-md mx-auto mt-1 mb-6">
                  Official final invoices are issued once quotation estimates and technical specifications are approved by both parties.
                </p>
                <button
                  onClick={() => setActiveTab("quotations")}
                  className="px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold rounded-lg shadow-sm transition cursor-pointer"
                >
                  View Quotations
                </button>
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {invoices.map((inv) => (
                  <div
                    key={inv.id}
                    className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm hover:shadow-md transition flex flex-col justify-between"
                  >
                    <div>
                      <div className="flex items-center justify-between mb-3">
                        <span className="font-mono text-xs font-bold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded border border-emerald-200">
                          {inv.invoice_number}
                        </span>
                        <span
                          className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
                            inv.status === "PAID"
                              ? "bg-emerald-100 text-emerald-800 border border-emerald-200"
                              : "bg-amber-100 text-amber-800 border border-amber-200"
                          }`}
                        >
                          {inv.status}
                        </span>
                      </div>

                      <div className="space-y-1.5 text-xs text-slate-600 mb-3">
                        <div className="flex justify-between">
                          <span className="text-slate-400">Customer:</span>
                          <strong className="text-slate-800">{inv.customer_name}</strong>
                        </div>
                        <div className="flex justify-between">
                          <span className="text-slate-400">Issue Date:</span>
                          <span>{new Date(inv.issue_date).toLocaleDateString()}</span>
                        </div>
                        <div className="flex justify-between">
                          <span className="text-slate-400">Payment Due:</span>
                          <span>{new Date(inv.due_date).toLocaleDateString()}</span>
                        </div>
                      </div>
                    </div>

                    <div className="pt-3 border-t border-slate-100 flex items-center justify-between">
                      <div>
                        <span className="text-[10px] text-slate-400 block uppercase font-bold">Total Amount Due</span>
                        <span className="font-mono text-base font-black text-slate-900">
                          {formatLKR(inv.total_amount_lkr)}
                        </span>
                      </div>

                      <button
                        type="button"
                        onClick={() => setSelectedInvoice(inv)}
                        className="py-1.5 px-3 bg-slate-900 hover:bg-slate-800 text-white rounded-lg text-xs font-bold transition flex items-center space-x-1.5 cursor-pointer"
                      >
                        <Printer className="w-3.5 h-3.5" />
                        <span>View / Print</span>
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* ========================================================================= */}
        {/* Tab 3: Production Orders */}
        {/* ========================================================================= */}
        {activeTab === "orders" && (
          <div>
            {loading ? (
              <div className="bg-white rounded-xl border border-slate-200 p-12 text-center text-slate-500">
                <RefreshCw className="w-6 h-6 animate-spin mx-auto text-blue-500 mb-2" />
                <span className="text-xs">Loading active orders...</span>
              </div>
            ) : orders.length === 0 ? (
              <div className="bg-white rounded-xl border border-slate-200 p-12 text-center">
                <div className="w-12 h-12 bg-blue-50 text-blue-600 rounded-full flex items-center justify-center mx-auto mb-3">
                  <ShoppingBag className="w-6 h-6" />
                </div>
                <h3 className="text-base font-bold text-slate-800">No Production Orders</h3>
                <p className="text-xs text-slate-500 max-w-md mx-auto mt-1 mb-6">
                  You do not have any active manufacturing orders. Once your quotation is approved, it appears here for production tracking.
                </p>
                <Link
                  href="/3d-printing"
                  className="px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold rounded-lg shadow-sm transition inline-block"
                >
                  Configure a 3D Print Job
                </Link>
              </div>
            ) : (
              <div className="space-y-4">
                {orders.map((order) => (
                  <div
                    key={order.id}
                    className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm hover:shadow-md transition"
                  >
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between pb-4 border-b border-slate-100 gap-2">
                      <div className="flex items-center space-x-3">
                        <span className="font-mono text-sm font-bold text-slate-900 bg-slate-100 px-2.5 py-1 rounded-md border border-slate-200">
                          {order.order_number}
                        </span>
                        <span className="text-xs text-slate-500">
                          {new Date(order.created_at).toLocaleDateString()}
                        </span>
                      </div>

                      <div className="flex items-center space-x-2">
                        <span
                          className={`text-xs font-bold px-2.5 py-1 rounded-full ${
                            order.status === "DELIVERED"
                              ? "bg-slate-100 text-slate-700"
                              : order.status === "COMPLETED"
                              ? "bg-emerald-100 text-emerald-800"
                              : "bg-blue-100 text-blue-800"
                          }`}
                        >
                          {order.status === "QUEUED" ? "In Production Queue" : order.status}
                        </span>
                      </div>
                    </div>

                    <div className="py-4 space-y-2">
                      {order.items.map((it) => (
                        <div key={it.id} className="flex justify-between items-center text-xs">
                          <div>
                            <span className="font-bold text-slate-800 block">{it.title}</span>
                            <span className="text-slate-500 text-[11px]">Material: {it.material}</span>
                          </div>
                          <span className="font-mono text-slate-700">{it.quantity} pcs</span>
                        </div>
                      ))}
                    </div>

                    <div className="pt-3 border-t border-slate-100 flex justify-between items-center text-xs">
                      <div>
                        <span className="text-slate-400 block uppercase font-bold text-[10px]">
                          {order.total_amount_lkr ? "Total Amount" : "Price"}
                        </span>
                        {order.total_amount_lkr ? (
                          <span className="font-mono font-black text-sm text-slate-900">
                            {formatLKR(order.total_amount_lkr)}
                          </span>
                        ) : (
                          <span className="text-xs font-semibold text-slate-500">
                            Pending review
                          </span>
                        )}
                      </div>
                      {order.total_amount_lkr ? (
                        <span className="text-emerald-700 font-bold bg-emerald-50 px-2.5 py-1 rounded-md border border-emerald-200">
                          {order.payment_status}
                        </span>
                      ) : (
                        <span className="text-slate-600 font-bold bg-slate-100 px-2.5 py-1 rounded-md border border-slate-200">
                          AWAITING QUOTE
                        </span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* ========================================================================= */}
        {/* Tab 4: Account Profile */}
        {/* ========================================================================= */}
        {activeTab === "profile" && (
          <div className="bg-white rounded-xl border border-slate-200 p-6 max-w-xl">
            <h3 className="text-sm font-bold text-slate-900 uppercase tracking-wider mb-4">
              Customer Account Details
            </h3>
            <div className="space-y-3 text-xs">
              <div className="flex justify-between py-2 border-b border-slate-100">
                <span className="text-slate-500 font-medium">Full Name:</span>
                <strong className="text-slate-900">{user.full_name}</strong>
              </div>
              <div className="flex justify-between py-2 border-b border-slate-100">
                <span className="text-slate-500 font-medium">Email Address:</span>
                <strong className="text-slate-900">{user.email}</strong>
              </div>
              <div className="flex justify-between py-2 border-b border-slate-100">
                <span className="text-slate-500 font-medium">Phone:</span>
                <strong className="text-slate-900">{user.phone || "Not provided"}</strong>
              </div>
              <div className="flex justify-between py-2 border-b border-slate-100">
                <span className="text-slate-500 font-medium">Account Role:</span>
                <span className="px-2 py-0.5 rounded bg-blue-50 text-blue-700 font-bold border border-blue-200">
                  {user.role}
                </span>
              </div>
            </div>
          </div>
        )}
      </main>

      {/* ========================================================================= */}
      {/* Official Invoice Modal (Printable & Downloadable) */}
      {/* ========================================================================= */}
      {selectedInvoice && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/70 backdrop-blur-sm p-4 animate-in fade-in">
          <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 w-full max-w-[230mm] overflow-hidden flex flex-col max-h-[92vh]">
            {/* Header Toolbar */}
            <div className="bg-slate-900 px-6 py-4 text-white flex items-center justify-between shrink-0 print:hidden">
              <div className="flex items-center space-x-2">
                <Receipt className="w-5 h-5 text-emerald-400" />
                <h3 className="text-sm font-bold">Official Final Invoice: {selectedInvoice.invoice_number}</h3>
              </div>
              <button
                onClick={() => setSelectedInvoice(null)}
                className="text-slate-400 hover:text-white p-1 rounded cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {/* Printable Invoice Body */}
            <div className="p-4 sm:p-6 overflow-y-auto bg-slate-100">
              <div
                ref={portalInvoiceRef}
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
                    <p className="text-sm font-medium text-slate-800">
                      {new Date(selectedInvoice.issue_date).toISOString().slice(0, 10)}
                    </p>
                    <p className="text-sm font-semibold text-slate-900">
                      INVOICE NO: <span className="font-mono">{selectedInvoice.invoice_number}</span>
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
                    <p className="font-semibold text-slate-800">{selectedInvoice.customer_name}</p>
                    {selectedInvoice.customer_phone && (
                      <p className="text-slate-700">{selectedInvoice.customer_phone}</p>
                    )}
                    {selectedInvoice.customer_email && (
                      <p className="text-slate-700">{selectedInvoice.customer_email}</p>
                    )}
                  </div>
                </div>

                {/* JOB Bar */}
                <div className="bg-gradient-to-b from-blue-100 to-blue-200/80 border border-blue-300 px-3 py-1.5 font-bold text-slate-950">
                  JOB &ndash; {selectedInvoice.invoice_number}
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
                      <tr className="border-t border-blue-200">
                        <td className="py-2.5 px-3 border-r border-blue-200 text-slate-800">
                          Manufacturing &amp; Prototyping Services as per Quote
                        </td>
                        <td className="py-2.5 px-3 text-center border-r border-blue-200 font-mono">1</td>
                        <td className="py-2.5 px-3 text-right border-r border-blue-200 font-mono">
                          {formatLKR(selectedInvoice.total_amount_lkr)}
                        </td>
                        <td className="py-2.5 px-3 text-right font-mono font-semibold">
                          {formatLKR(selectedInvoice.total_amount_lkr)}
                        </td>
                      </tr>
                    </tbody>
                  </table>
                </div>

                {/* Totals Box */}
                <div className="flex justify-end">
                  <div className="w-full sm:w-[62%] border-2 border-blue-900 px-4 py-3 space-y-2">
                    <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-2 text-base font-black text-slate-950">
                      <span>GRAND TOTAL</span>
                      <span>:</span>
                      <span className="text-right font-mono">{formatLKR(selectedInvoice.total_amount_lkr)}</span>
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

            {/* Footer Buttons */}
            <div className="px-6 py-3 bg-slate-50 border-t border-slate-200 flex flex-wrap justify-between items-center gap-2 shrink-0 print:hidden">
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => window.print()}
                  className="px-4 py-2 bg-slate-900 hover:bg-slate-800 text-white rounded-lg text-xs font-bold transition flex items-center space-x-1.5 cursor-pointer"
                >
                  <Printer className="w-3.5 h-3.5" />
                  <span>Print Official Invoice</span>
                </button>
                <button
                  type="button"
                  disabled={portalPdfBusy}
                  onClick={async () => {
                    if (!portalInvoiceRef.current) return;
                    setPortalPdfBusy(true);
                    try {
                      const blob = await generateInvoicePdfBlob(portalInvoiceRef.current);
                      downloadBlob(blob, `${selectedInvoice.invoice_number}.pdf`);
                    } catch (err: any) {
                      alert("Could not generate PDF: " + (err?.message || "Unknown error"));
                    } finally {
                      setPortalPdfBusy(false);
                    }
                  }}
                  className="px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white rounded-lg text-xs font-bold transition flex items-center space-x-1.5 cursor-pointer disabled:opacity-50"
                >
                  <Download className="w-3.5 h-3.5" />
                  <span>{portalPdfBusy ? "Generating..." : "Download PDF"}</span>
                </button>
              </div>
              <button
                type="button"
                onClick={() => setSelectedInvoice(null)}
                className="px-4 py-2 border border-slate-300 text-slate-700 hover:bg-slate-100 rounded-lg text-xs font-bold cursor-pointer"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Modal: Custom Quotation Inquiry */}
      {isModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 backdrop-blur-sm p-4 animate-in fade-in">
          <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 w-full max-w-lg overflow-hidden flex flex-col">
            <div className="bg-slate-900 px-6 py-4 text-white flex items-center justify-between">
              <div className="flex items-center space-x-2">
                <PlusCircle className="w-5 h-5 text-blue-400" />
                <h3 className="text-sm font-bold">Request Engineering Quotation</h3>
              </div>
              <button
                onClick={() => setIsModalOpen(false)}
                className="text-slate-400 hover:text-white p-1 rounded cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleCreateRequest} className="p-6 space-y-4 text-xs">
              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1">
                  Engineering Service Category
                </label>
                <select
                  value={serviceType}
                  onChange={(e) => setServiceType(e.target.value)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg bg-white font-medium focus:ring-2 focus:ring-blue-500 focus:outline-none"
                >
                  <option value="3D_PRINTING">3D Printing (FDM Prototyping)</option>
                  <option value="PCB_PRINTING">PCB Printing (CNC Circuit Milling)</option>
                  <option value="CUSTOM_ENCLOSURE">Custom Enclosure / Casing</option>
                  <option value="ELECTRONIC_PROJECT">Electronic Project Consultation</option>
                  <option value="3D_MODELING">3D CAD Modeling & Engineering</option>
                </select>
              </div>

              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1">
                  Project Title <span className="text-rose-500">*</span>
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Robot Chassis or Custom Sensor Enclosure"
                  value={requestTitle}
                  onChange={(e) => setRequestTitle(e.target.value)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:outline-none"
                />
              </div>

              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1">
                  Quantity (Units)
                </label>
                <input
                  type="number"
                  min={1}
                  max={500}
                  value={requestQuantity}
                  onChange={(e) => setRequestQuantity(Math.max(1, parseInt(e.target.value) || 1))}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg font-mono focus:ring-2 focus:ring-blue-500 focus:outline-none"
                />
              </div>

              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1">
                  Technical Description & Specifications
                </label>
                <textarea
                  rows={3}
                  required
                  placeholder="Describe your design, dimensions, material preferences (PLA+, PETG, FR4 PCB), and tolerances..."
                  value={requestDescription}
                  onChange={(e) => setRequestDescription(e.target.value)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:outline-none"
                />
              </div>

              {submitFeedback && (
                <div className={`p-3 rounded-lg text-xs font-medium flex items-center space-x-2 ${
                  submitFeedback.type === "success"
                    ? "bg-emerald-50 text-emerald-800 border border-emerald-200"
                    : "bg-rose-50 text-rose-800 border border-rose-200"
                }`}>
                  {submitFeedback.type === "success" ? (
                    <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                  ) : (
                    <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />
                  )}
                  <span>{submitFeedback.text}</span>
                </div>
              )}

              <div className="pt-2 flex justify-end space-x-2">
                <button
                  type="button"
                  onClick={() => setIsModalOpen(false)}
                  className="px-4 py-2 border border-slate-300 rounded-lg text-slate-700 hover:bg-slate-100 font-bold cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="px-5 py-2 bg-blue-600 hover:bg-blue-500 text-white rounded-lg font-bold shadow-md transition disabled:opacity-50 cursor-pointer"
                >
                  {submitting ? "Submitting..." : "Submit Inquiry"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
