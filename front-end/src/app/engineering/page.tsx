"use client";

import { useState, useEffect, useRef } from "react";
import Link from "next/link";
import { Sidebar } from "@/components/layout/sidebar";
import { Header } from "@/components/layout/header";
import { PCBViewer, DrillHoleData, PadData } from "@/components/3d/pcb-viewer";
import { formatLKR } from "@/lib/utils";
import { getStoredUser, getStoredToken, isFounder, AuthUser } from "@/lib/auth";
import {
  Cpu,
  UploadCloud,
  FileCode,
  DollarSign,
  Box,
  CheckCircle2,
  AlertCircle,
  Sparkles,
  Eye,
  FileText,
  ShoppingBag,
  Printer,
  Copy,
  Check,
  X,
  Plus,
  Minus,
  Layers,
  ArrowRight,
  Info,
} from "lucide-react";

interface PCBAnalysis {
  board_name: string;
  width_mm: number;
  length_mm: number;
  thickness_mm: number;
  area_cm2: number;
  layer_count: number;
  hole_count: number;
  top_pad_count: number;
  bottom_pad_count: number;
  rate_per_cm2_lkr: string;
  calculated_price_lkr: string;
  formula_applied: string;
  identified_layers: Record<string, string>;
  drills: DrillHoleData[];
  top_pads: PadData[];
  bottom_pads: PadData[];
  top_layer_image_base64?: string;
  bottom_layer_image_base64?: string;
  outline_layer_image_base64?: string;
  drill_layer_image_base64?: string;
  drill_drawing_layer_image_base64?: string;
  slot_count?: number;
}

interface QuotationItem {
  id: string;
  quotation_id: string;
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

interface Quotation {
  id: string;
  quotation_number: string;
  customer_name: string;
  customer_phone?: string;
  customer_email?: string;
  status: string;
  subtotal_lkr: string;
  discount_lkr: string;
  total_amount_lkr: string;
  estimated_amount_lkr?: string;
  valid_until: string;
  notes?: string;
  estimate_notice?: string;
  created_by_partner: string;
  created_at: string;
  items: QuotationItem[];
}

interface OrderItem {
  id: string;
  order_id: string;
  title: string;
  material: string;
  quantity: number;
  unit_price_lkr: string;
  total_price_lkr: string;
}

interface Order {
  id: string;
  order_number: string;
  customer_name: string;
  customer_phone?: string;
  customer_email?: string;
  status: string;
  payment_status: string;
  paid_amount_lkr: string;
  total_amount_lkr: string;
  assigned_partner: string;
  notes?: string;
  created_at: string;
  items: OrderItem[];
}

const PARTNERS = ["Janitha", "Melanka", "Lalitha", "Thakshila"];

export default function EngineeringPCBPage() {
  const [currentPartner, setCurrentPartner] = useState("Janitha");
  const [currentUser, setCurrentUser] = useState<AuthUser | null>(null);

  // PCB Analysis State
  const [analysis, setAnalysis] = useState<PCBAnalysis | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  // CNC Milling Parameters: Single-Sided Copper-Clad Board Only
  const [ratePerCm2, setRatePerCm2] = useState<number>(15.0);
  const boardType = "SINGLE"; // Single-sided CNC milling exclusively

  // Founder Rate Management Modal
  const [isRateModalOpen, setIsRateModalOpen] = useState(false);
  const [newRateInput, setNewRateInput] = useState<string>("15.00");
  const [updatingRate, setUpdatingRate] = useState(false);

  // Commercial Modals
  const [isQuoteModalOpen, setIsQuoteModalOpen] = useState(false);
  const [isOrderModalOpen, setIsOrderModalOpen] = useState(false);
  const [createdQuotation, setCreatedQuotation] = useState<Quotation | null>(null);
  const [createdOrder, setCreatedOrder] = useState<Order | null>(null);
  const [quoteSuccessOpen, setQuoteSuccessOpen] = useState(false);
  const [orderSuccessOpen, setOrderSuccessOpen] = useState(false);
  const [copiedQuote, setCopiedQuote] = useState(false);
  const [copiedOrder, setCopiedOrder] = useState(false);

  // Form Fields
  const [customerName, setCustomerName] = useState("");
  const [customerPhone, setCustomerPhone] = useState("");
  const [customerEmail, setCustomerEmail] = useState("");
  const [orderQuantity, setOrderQuantity] = useState<number>(1);
  const [assignedPartner, setAssignedPartner] = useState("Janitha");
  const [orderNotes, setOrderNotes] = useState("");
  const [commercialSubmitting, setCommercialSubmitting] = useState(false);

  const fileInputRef = useRef<HTMLInputElement>(null);

  // Fetch internal rate from business setting
  const fetchConfiguredRate = async (): Promise<number> => {
    try {
      const res = await fetch("/api/v1/pcb/settings/milling-rate");
      if (res.ok) {
        const data = await res.json();
        const rate = parseFloat(data.milling_rate_per_cm2_lkr) || 15.0;
        setRatePerCm2(rate);
        setNewRateInput(rate.toFixed(2));
        return rate;
      }
    } catch (err) {
      // Fallback
    }
    return 15.0;
  };

  // Load User & Benchmark Board on initial mount
  useEffect(() => {
    const user = getStoredUser();
    setCurrentUser(user);
    if (user) {
      setCustomerName(user.full_name || "");
      setCustomerEmail(user.email || "");
      if (user.phone) setCustomerPhone(user.phone);
    }
    fetchConfiguredRate().then((rate) => {
      loadBenchmarkBoard(rate);
    });
  }, []);

  // 1-Click Benchmark Board Loader
  const loadBenchmarkBoard = async (rateOverride?: number) => {
    setAnalyzing(true);
    setErrorMessage(null);
    try {
      const rate = rateOverride || ratePerCm2;
      const res = await fetch(
        `/api/v1/pcb/sample-board?rate_per_cm2_lkr=${rate}&pcb_thickness_mm=1.6`,
        { method: "POST" }
      );
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: "Failed to generate sample PCB." }));
        throw new Error(err.detail || "Sample PCB failed to generate.");
      }
      const data: PCBAnalysis = await res.json();
      setAnalysis(data);
    } catch (err: any) {
      console.error(err);
      setErrorMessage(err.message || "Failed to load benchmark PCB.");
    } finally {
      setAnalyzing(false);
    }
  };

  // Founder updates internal business milling rate
  const handleUpdateMillingRate = async (e: React.FormEvent) => {
    e.preventDefault();
    setUpdatingRate(true);
    try {
      const token = getStoredToken();
      const res = await fetch("/api/v1/pcb/settings/milling-rate", {
        method: "PUT",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ milling_rate_per_cm2_lkr: parseFloat(newRateInput) }),
      });
      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || "Failed to update milling rate");
      }
      const data = await res.json();
      const updated = parseFloat(data.milling_rate_per_cm2_lkr);
      setRatePerCm2(updated);
      setIsRateModalOpen(false);
      if (analysis) {
        const calcPrice = Math.max(500, analysis.area_cm2 * updated);
        setAnalysis({
          ...analysis,
          rate_per_cm2_lkr: updated.toFixed(2),
          calculated_price_lkr: calcPrice.toFixed(2),
          formula_applied: `${analysis.area_cm2} cm² × ${updated.toFixed(2)} LKR/cm² (Single-Sided CNC Board Milling)`,
        });
      }
      alert("Business milling rate updated successfully for future calculations.");
    } catch (err: any) {
      alert("Error updating milling rate: " + err.message);
    } finally {
      setUpdatingRate(false);
    }
  };

  // Upload and analyze Gerber Archive (.zip) or loose Gerber files for CNC Milling
  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files || files.length === 0) return;

    setAnalyzing(true);
    setErrorMessage(null);

    try {
      const formData = new FormData();
      for (let i = 0; i < files.length; i++) {
        formData.append("files", files[i]);
      }
      formData.append("rate_per_cm2_lkr", ratePerCm2.toString());
      formData.append("pcb_thickness_mm", "1.6");
      formData.append("solder_mask_color", "Bare Copper");

      const res = await fetch("/api/v1/pcb/upload-and-analyze", {
        method: "POST",
        body: formData,
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: "Failed to parse Gerber files." }));
        throw new Error(err.detail || "Unable to extract PCB layers from upload.");
      }

      const data: PCBAnalysis = await res.json();
      setAnalysis(data);
    } catch (err: any) {
      console.error("PCB parse error:", err);
      setErrorMessage(err.message || "Failed to parse Gerber files.");
    } finally {
      setAnalyzing(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  // Create Quotation (Estimate)
  const handleCreateQuotation = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!analysis) return;

    setCommercialSubmitting(true);
    try {
      const token = getStoredToken();
      const headers: Record<string, string> = { "Content-Type": "application/json" };
      if (token) headers["Authorization"] = `Bearer ${token}`;

      const res = await fetch("/api/v1/pcb/quotation", {
        method: "POST",
        headers,
        body: JSON.stringify({
          board_name: analysis.board_name,
          customer_name: customerName,
          customer_phone: customerPhone || undefined,
          customer_email: customerEmail || undefined,
          width_mm: analysis.width_mm,
          length_mm: analysis.length_mm,
          area_cm2: analysis.area_cm2,
          layer_count: analysis.layer_count,
          thickness_mm: 1.6,
          solder_mask_color: "Bare Copper CNC",
          quantity: orderQuantity,
          rate_per_cm2_lkr: analysis.rate_per_cm2_lkr,
          unit_price_lkr: analysis.calculated_price_lkr,
          notes: orderNotes || undefined,
          created_by_partner: isFounder(currentUser) ? currentPartner : "Website Estimate Request",
        }),
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: "Failed to create quotation." }));
        throw new Error(err.detail || "Quotation creation failed.");
      }

      const quoteData: Quotation = await res.json();
      setCreatedQuotation(quoteData);
      setIsQuoteModalOpen(false);
      setQuoteSuccessOpen(true);
    } catch (err: any) {
      alert("Quotation Error: " + err.message);
    } finally {
      setCommercialSubmitting(false);
    }
  };

  // Add PCB directly to Production Order (Founders & Customers / Guests)
  const handleAddToOrder = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!analysis) return;

    setCommercialSubmitting(true);
    try {
      const token = getStoredToken();
      const headers: Record<string, string> = {
        "Content-Type": "application/json",
      };
      if (token) {
        headers["Authorization"] = `Bearer ${token}`;
      }

      const res = await fetch("/api/v1/pcb/order", {
        method: "POST",
        headers,
        body: JSON.stringify({
          board_name: analysis.board_name,
          customer_name: customerName,
          customer_phone: customerPhone || undefined,
          customer_email: customerEmail || undefined,
          width_mm: analysis.width_mm,
          length_mm: analysis.length_mm,
          area_cm2: analysis.area_cm2,
          layer_count: 1,
          thickness_mm: 1.6,
          solder_mask_color: "Bare Copper CNC",
          quantity: orderQuantity,
          unit_price_lkr: analysis.calculated_price_lkr,
          assigned_partner: isFounder(currentUser) ? assignedPartner : "Janitha",
          notes: orderNotes || undefined,
        }),
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: "Failed to queue order." }));
        throw new Error(err.detail || "Order queueing failed.");
      }

      const orderData: Order = await res.json();
      setCreatedOrder(orderData);
      setIsOrderModalOpen(false);
      setOrderSuccessOpen(true);
    } catch (err: any) {
      alert("Order Error: " + err.message);
    } finally {
      setCommercialSubmitting(false);
    }
  };

  const copyToClipboard = (text: string, type: "quote" | "order") => {
    navigator.clipboard.writeText(text);
    if (type === "quote") {
      setCopiedQuote(true);
      setTimeout(() => setCopiedQuote(false), 2000);
    } else {
      setCopiedOrder(true);
      setTimeout(() => setCopiedOrder(false), 2000);
    }
  };

  return (
    <div className="flex h-screen bg-slate-100 overflow-hidden font-sans">
      <Sidebar onOpenQuickExpense={() => {}} />

      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        <Header
          currentPartner={currentPartner}
          onPartnerChange={setCurrentPartner}
        />

        {/* Main Studio Viewport */}
        <main className="flex-1 flex flex-col md:flex-row overflow-hidden bg-slate-900">
          {/* ========================================================================= */}
          {/* LEFT: 2D Multi-Layer PCB Milling & Toolpath Studio */}
          {/* ========================================================================= */}
          <div className="flex-1 flex flex-col relative h-[50vh] md:h-full border-b md:border-b-0 md:border-r border-slate-800 bg-slate-950">
            {/* Top Bar with Board Header and Detected Layers */}
            <div className="p-3 bg-slate-900/90 border-b border-slate-800 flex flex-wrap items-center justify-between gap-2 z-10 shrink-0">
              <div className="flex items-center space-x-2">
                <div className="p-1.5 rounded-lg bg-emerald-600/20 text-emerald-400 border border-emerald-500/30">
                  <Cpu className="w-4 h-4" />
                </div>
                <div>
                  <h2 className="text-xs font-bold text-white flex items-center space-x-2">
                    <span className="truncate max-w-[200px]">
                      {analysis ? analysis.board_name : "PCB Printing Studio"}
                    </span>
                    {analysis && (
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/30 font-mono font-normal">
                        {analysis.layer_count === 1 ? "Single-Sided" : "Double-Sided"}
                      </span>
                    )}
                  </h2>
                  <p className="text-[10px] text-slate-400">
                    CNC Copper-Clad Board Milling & Excellon Drill Toolpaths
                  </p>
                </div>
              </div>

              {/* Detected Layers Badges */}
              {analysis && (
                <div className="flex items-center space-x-1.5 text-[10px]">
                  {Object.entries(analysis.identified_layers).map(([type, fname]) => (
                    <span
                      key={type}
                      className="px-2 py-0.5 rounded bg-slate-800 text-slate-300 border border-slate-700/80 font-mono"
                      title={fname}
                    >
                      {type.replace("_", " ").toUpperCase()}
                    </span>
                  ))}
                </div>
              )}
            </div>

            {/* 2D Layer Visualizer Canvas */}
            <div className="flex-1 relative overflow-hidden flex items-center justify-center">
              {analyzing ? (
                <div className="flex flex-col items-center justify-center space-y-3 text-slate-300">
                  <div className="w-10 h-10 border-4 border-emerald-500/30 border-t-emerald-500 rounded-full animate-spin" />
                  <p className="text-xs font-bold tracking-wider uppercase text-emerald-400">
                    Extracting Gerbers & Generating Milling Layers...
                  </p>
                </div>
              ) : analysis ? (
                <PCBViewer
                  width_mm={analysis.width_mm}
                  length_mm={analysis.length_mm}
                  thickness_mm={1.6}
                  drills={analysis.drills}
                  topPads={analysis.top_pads}
                  bottomPads={analysis.bottom_pads}
                  topLayerImageBase64={analysis.top_layer_image_base64}
                  bottomLayerImageBase64={analysis.bottom_layer_image_base64}
                  outlineLayerImageBase64={analysis.outline_layer_image_base64}
                  drillLayerImageBase64={analysis.drill_layer_image_base64}
                  drillDrawingLayerImageBase64={analysis.drill_drawing_layer_image_base64}
                  slotCount={analysis.slot_count}
                  className="w-full h-full"
                />
              ) : (
                <div className="text-center p-6 text-slate-500">
                  <Cpu className="w-12 h-12 mx-auto mb-2 opacity-40 text-emerald-400" />
                  <p className="text-sm font-semibold text-slate-300">No PCB Design Loaded</p>
                  <p className="text-xs text-slate-500 mt-1">
                    Upload a Gerber ZIP package or click "Benchmark Board" to inspect CNC milling toolpaths.
                  </p>
                </div>
              )}

              {/* Error banner */}
              {errorMessage && (
                <div className="absolute top-4 inset-x-4 bg-rose-950/90 border border-rose-500 text-rose-200 px-4 py-2.5 rounded-xl text-xs flex items-center space-x-2 z-20 shadow-xl">
                  <AlertCircle className="w-4 h-4 text-rose-400 shrink-0" />
                  <span className="flex-1 font-medium">{errorMessage}</span>
                  <button onClick={() => setErrorMessage(null)} className="text-rose-400 hover:text-white">
                    <X className="w-3.5 h-3.5" />
                  </button>
                </div>
              )}
            </div>
          </div>

          {/* ========================================================================= */}
          {/* RIGHT: CNC PCB Printing Parameter Drawer */}
          {/* ========================================================================= */}
          <div className="w-full md:w-[420px] lg:w-[460px] bg-white border-l border-slate-200 flex flex-col h-[50vh] md:h-full overflow-hidden shadow-2xl shrink-0">
            {/* Drawer Header */}
            <div className="p-4 border-b border-slate-200 flex items-center justify-between bg-slate-50 shrink-0">
              <div className="flex items-center space-x-2">
                <Cpu className="w-4 h-4 text-emerald-600" />
                <h3 className="font-bold text-xs uppercase tracking-wider text-slate-800">
                  PCB Printing (CNC Milling)
                </h3>
              </div>
              <button
                type="button"
                onClick={() => loadBenchmarkBoard()}
                disabled={analyzing}
                className="flex items-center space-x-1 px-2.5 py-1 bg-emerald-50 hover:bg-emerald-100 text-emerald-700 border border-emerald-200 rounded-lg text-[11px] font-bold transition-all cursor-pointer disabled:opacity-50"
              >
                <Sparkles className="w-3 h-3 text-emerald-600" />
                <span>Benchmark Board</span>
              </button>
            </div>

            {/* Scrollable Configuration Controls */}
            <div className="flex-1 overflow-y-auto p-4 space-y-4 text-xs">
              {/* Mandatory Quotation Notice Banner */}
              <div className="bg-amber-50 border border-amber-200 rounded-xl p-3 text-amber-800 text-[11px] leading-relaxed flex items-start space-x-2 shadow-xs">
                <Info className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                <div>
                  <strong className="font-bold block text-amber-900">Quotation Estimate Notice:</strong>
                  Calculated price is an initial estimate based on board dimensions. Final pricing is confirmed after technical toolpath and machining review.
                </div>
              </div>

              {/* 1. File Upload Dropzone */}
              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1.5 uppercase tracking-wider">
                  Upload Gerber Package (.zip or .gbr)
                </label>
                <div
                  onClick={() => fileInputRef.current?.click()}
                  className="border-2 border-dashed border-slate-300 hover:border-emerald-500 rounded-xl p-4 text-center cursor-pointer transition-all bg-slate-50/70 hover:bg-emerald-50/20 group"
                >
                  <UploadCloud className="w-6 h-6 text-slate-400 group-hover:text-emerald-500 mx-auto mb-1 transition-colors" />
                  <span className="font-bold text-xs text-slate-700 block">
                    Drop Gerber Archive or Click to Browse
                  </span>
                  <span className="text-[10px] text-slate-400 block mt-0.5">
                    Supports RS-274X copper (.gtl/.gbl), outline (.gko/.gm1), and Excellon drill (.drl/.xln)
                  </span>
                  <input
                    ref={fileInputRef}
                    type="file"
                    multiple
                    accept=".zip,.gbr,.gm1,.gm2,.gko,.gtl,.gbl,.drl,.xln,.txt"
                    onChange={handleFileUpload}
                    className="hidden"
                  />
                </div>
              </div>

              {/* 2. CNC PCB Milling Specifications */}
              <div className="bg-slate-50 border border-slate-200 rounded-xl p-3.5 space-y-3">
                <span className="text-[11px] font-bold text-slate-800 uppercase tracking-wider block">
                  CNC Milling Specifications
                </span>

                {/* Substrate Info */}
                <div className="p-2.5 rounded-lg bg-white border border-slate-200 text-[11px] text-slate-700">
                  <div className="flex justify-between items-center">
                    <span className="font-medium text-slate-500">Board Material:</span>
                    <strong className="text-slate-900">FR4 Standard Copper-Clad (1.6mm)</strong>
                  </div>
                  <div className="flex justify-between items-center mt-1">
                    <span className="font-medium text-slate-500">Process:</span>
                    <strong className="text-emerald-700">High-Precision CNC Circuit Isolation</strong>
                  </div>
                </div>

                {/* Single-Sided PCBs Only Banner */}
                <div className="p-3 bg-emerald-50 border border-emerald-200 rounded-xl flex items-center justify-between">
                  <div className="flex items-center space-x-2">
                    <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                    <div>
                      <span className="font-bold text-emerald-950 text-xs block">
                        Single-Sided PCBs Only
                      </span>
                      <span className="text-[10px] text-emerald-800">
                        CNC isolation milling on 1.6mm copper-clad boards
                      </span>
                    </div>
                  </div>
                  <span className="text-[10px] bg-emerald-200/80 text-emerald-900 font-bold px-2 py-0.5 rounded-full">
                    1-Layer CNC
                  </span>
                </div>

                {/* Milling Rate Display (Internal Business Setting) */}
                <div className="p-3 bg-slate-50 border border-slate-200 rounded-xl space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] font-bold text-slate-700 uppercase tracking-wider">
                      Business Milling Rate:
                    </span>
                    <span className="text-sm font-mono font-bold text-emerald-800">
                      {ratePerCm2.toFixed(2)} LKR / cm²
                    </span>
                  </div>
                  <p className="text-[10px] text-slate-500">
                    Configured internally by VisionCraft. Minimum job charge: LKR 500.00.
                  </p>
                  {isFounder(currentUser) && (
                    <div className="pt-1.5 border-t border-slate-200 flex justify-end">
                      <button
                        type="button"
                        onClick={() => {
                          setNewRateInput(ratePerCm2.toFixed(2));
                          setIsRateModalOpen(true);
                        }}
                        className="text-[11px] text-blue-600 hover:text-blue-800 font-bold hover:underline cursor-pointer"
                      >
                        Adjust Business Rate (Founders Only)
                      </button>
                    </div>
                  )}
                </div>
              </div>

              {/* 3. Real-Time Sizing & Pricing Card */}
              {analysis && (
                <div className="bg-slate-900 text-white rounded-xl p-4 shadow-xl border border-slate-800 space-y-3">
                  <div className="flex items-center justify-between border-b border-slate-800 pb-2">
                    <div className="flex items-center space-x-1.5">
                      <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
                      <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                        Board Sizing & Area
                      </span>
                    </div>
                    <span className="font-mono text-xs text-emerald-400 font-bold">
                      {analysis.area_cm2} cm²
                    </span>
                  </div>

                  <div className="grid grid-cols-2 gap-2 text-xs">
                    <div className="bg-slate-800/80 p-2.5 rounded-lg border border-slate-700/60">
                      <span className="text-[10px] text-slate-400 block font-medium">
                        Width × Length
                      </span>
                      <span className="font-mono font-bold text-white text-sm">
                        {analysis.width_mm} × {analysis.length_mm} mm
                      </span>
                    </div>

                    <div className="bg-slate-800/80 p-2.5 rounded-lg border border-slate-700/60">
                      <span className="text-[10px] text-slate-400 block font-medium">
                        Drills & Slots
                      </span>
                      <span className="font-mono font-bold text-emerald-400 text-sm">
                        {analysis.hole_count} holes {analysis.slot_count && analysis.slot_count > 0 ? `(${analysis.slot_count} slots)` : ""}
                      </span>
                    </div>

                    <div className="bg-slate-800/80 p-2.5 rounded-lg border border-slate-700/60">
                      <span className="text-[10px] text-slate-400 block font-medium">
                        Board Substrate
                      </span>
                      <span className="font-bold text-white text-xs">
                        FR4 Copper-Clad (1.6mm)
                      </span>
                    </div>

                    <div className="bg-slate-800/80 p-2.5 rounded-lg border border-slate-700/60">
                      <span className="text-[10px] text-slate-400 block font-medium">
                        Copper Pads Total
                      </span>
                      <span className="font-mono font-bold text-amber-300 text-sm">
                        {analysis.top_pad_count + analysis.bottom_pad_count} pads
                      </span>
                    </div>
                  </div>

                  {/* Calculated Price Showcase */}
                  <div className="pt-2 border-t border-slate-800 flex items-end justify-between">
                    <div>
                      <span className="text-[10px] text-slate-400 block uppercase font-bold tracking-wider">
                        Estimated Unit Milling Price
                      </span>
                      <span className="text-[10px] text-slate-500 font-mono">
                        {analysis.formula_applied}
                      </span>
                    </div>
                    <div className="text-right">
                      <span className="text-xl font-black text-emerald-400 font-mono tracking-tight block">
                        {formatLKR(analysis.calculated_price_lkr)}
                      </span>
                    </div>
                  </div>
                </div>
              )}
            </div>

            {/* Bottom Commercial Action Buttons */}
            {analysis && (
              <div className="p-4 bg-slate-50 border-t border-slate-200 space-y-2 shrink-0">
                <div className="flex gap-2">
                  {/* [Get Estimate Quotation] Button */}
                  <button
                    type="button"
                    onClick={() => setIsQuoteModalOpen(true)}
                    className="flex-1 flex items-center justify-center space-x-1.5 py-2.5 px-3 bg-emerald-600 hover:bg-emerald-500 text-white rounded-xl font-bold text-xs shadow-md transition-all cursor-pointer"
                  >
                    <FileText className="w-4 h-4 text-white" />
                    <span>Get Estimate Quotation</span>
                  </button>

                  {/* [Place Milling Order] Button - Open to Guests & Customers */}
                  <button
                    type="button"
                    onClick={() => setIsOrderModalOpen(true)}
                    className="flex-1 flex items-center justify-center space-x-1.5 py-2.5 px-3 bg-slate-900 hover:bg-slate-800 text-white rounded-xl font-bold text-xs shadow-md transition-all cursor-pointer"
                  >
                    <ShoppingBag className="w-4 h-4 text-emerald-400" />
                    <span>Place Milling Order</span>
                  </button>
                </div>
              </div>
            )}
          </div>
        </main>
      </div>

      {/* ========================================================================= */}
      {/* 1. Modal: Create Estimated Quotation */}
      {/* ========================================================================= */}
      {isQuoteModalOpen && analysis && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 backdrop-blur-sm p-4 animate-in fade-in">
          <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 w-full max-w-md overflow-hidden flex flex-col">
            <div className="bg-slate-900 px-5 py-4 text-white flex items-center justify-between">
              <div className="flex items-center space-x-2.5">
                <div className="p-1.5 rounded-lg bg-emerald-600/30 text-emerald-400 border border-emerald-500/30">
                  <FileText className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="text-sm font-bold tracking-tight">PCB Printing Quotation Request</h3>
                  <p className="text-[11px] text-slate-400">CNC Copper-Clad Board Milling (Initial Estimate)</p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setIsQuoteModalOpen(false)}
                className="text-slate-400 hover:text-white p-1 rounded-lg transition-colors cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleCreateQuotation} className="p-5 space-y-4 text-xs">
              {/* Mandatory Estimate Warning */}
              <div className="p-2.5 bg-amber-50 border border-amber-200 rounded-lg text-amber-800 text-[11px] flex items-start space-x-2">
                <AlertCircle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                <span>
                  <strong>Notice:</strong> This quotation is an initial estimate. Final pricing may be revised after technical toolpath and machining review.
                </span>
              </div>

              {/* Board Summary Card */}
              <div className="bg-slate-50 border border-slate-200 rounded-xl p-3 flex items-center justify-between">
                <div>
                  <span className="font-bold text-slate-900 block truncate max-w-[220px]">
                    {analysis.board_name}
                  </span>
                  <span className="text-[10px] text-slate-500 font-medium">
                    {analysis.area_cm2} cm² • {boardType === "SINGLE" ? "Single-Sided" : "Double-Sided"} • FR4 1.6mm
                  </span>
                </div>
                <div className="text-right">
                  <span className="text-[10px] text-slate-400 block uppercase font-bold">Estimated Unit Price</span>
                  <span className="font-extrabold text-emerald-900 font-mono text-sm">
                    {formatLKR(analysis.calculated_price_lkr)}
                  </span>
                </div>
              </div>

              {/* Customer Inputs */}
              <div className="space-y-3">
                <div>
                  <label className="block text-[11px] font-bold text-slate-700 mb-1">
                    Customer / Company Name <span className="text-rose-500">*</span>
                  </label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. Kasun Perera / Apex Robotics"
                    value={customerName}
                    onChange={(e) => setCustomerName(e.target.value)}
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-emerald-500 focus:outline-none"
                  />
                </div>

                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="block text-[11px] font-bold text-slate-700 mb-1">
                      WhatsApp / Phone
                    </label>
                    <input
                      type="text"
                      placeholder="+94 77 ..."
                      value={customerPhone}
                      onChange={(e) => setCustomerPhone(e.target.value)}
                      className="w-full px-3 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-emerald-500 focus:outline-none"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-bold text-slate-700 mb-1">
                      Email
                    </label>
                    <input
                      type="email"
                      placeholder="client@email.com"
                      value={customerEmail}
                      onChange={(e) => setCustomerEmail(e.target.value)}
                      className="w-full px-3 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-emerald-500 focus:outline-none"
                    />
                  </div>
                </div>

                {/* Quantity Stepper */}
                <div className="border border-slate-200 rounded-xl p-3 bg-emerald-50/40 flex items-center justify-between">
                  <div>
                    <span className="block font-bold text-slate-900 text-xs">Quantity (pcs)</span>
                    <span className="text-[10px] text-slate-500">Board milling count</span>
                  </div>
                  <div className="flex items-center space-x-2">
                    <button
                      type="button"
                      onClick={() => setOrderQuantity(Math.max(1, orderQuantity - 1))}
                      className="w-7 h-7 flex items-center justify-center rounded-lg bg-white border border-slate-300 hover:bg-slate-100 font-bold cursor-pointer"
                    >
                      <Minus className="w-3.5 h-3.5 text-slate-700" />
                    </button>
                    <input
                      type="number"
                      min={1}
                      max={500}
                      value={orderQuantity}
                      onChange={(e) => setOrderQuantity(Math.max(1, parseInt(e.target.value) || 1))}
                      className="w-12 text-center py-1 border border-slate-300 rounded-lg font-bold font-mono text-xs bg-white"
                    />
                    <button
                      type="button"
                      onClick={() => setOrderQuantity(orderQuantity + 1)}
                      className="w-7 h-7 flex items-center justify-center rounded-lg bg-white border border-slate-300 hover:bg-slate-100 font-bold cursor-pointer"
                    >
                      <Plus className="w-3.5 h-3.5 text-slate-700" />
                    </button>
                  </div>
                </div>

                {/* Total Preview */}
                <div className="flex justify-between items-center px-1">
                  <span className="text-xs font-bold text-slate-600">Estimated Total:</span>
                  <span className="text-base font-extrabold text-emerald-900 font-mono">
                    {formatLKR(
                      (parseFloat(analysis.calculated_price_lkr) * orderQuantity).toFixed(2)
                    )}
                  </span>
                </div>

                <div>
                  <label className="block text-[11px] font-bold text-slate-700 mb-1">
                    Special Milling Instructions
                  </label>
                  <textarea
                    rows={2}
                    placeholder="e.g. Isolation width requirements, slot tolerances..."
                    value={orderNotes}
                    onChange={(e) => setOrderNotes(e.target.value)}
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-emerald-500 focus:outline-none"
                  />
                </div>
              </div>

              <div className="pt-2 flex items-center justify-end space-x-2">
                <button
                  type="button"
                  onClick={() => setIsQuoteModalOpen(false)}
                  className="px-4 py-2 border border-slate-300 rounded-lg text-slate-700 hover:bg-slate-100 font-bold cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={commercialSubmitting}
                  className="px-5 py-2 bg-emerald-600 hover:bg-emerald-500 text-white rounded-lg font-bold shadow-md transition-all cursor-pointer disabled:opacity-50 flex items-center space-x-1.5"
                >
                  <FileText className="w-4 h-4" />
                  <span>{commercialSubmitting ? "Submitting..." : "Submit Quotation Request"}</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ========================================================================= */}
      {/* 2. Modal: Direct Order (Founders & Customers / Guests) */}
      {/* ========================================================================= */}
      {isOrderModalOpen && analysis && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 backdrop-blur-sm p-4 animate-in fade-in">
          <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 w-full max-w-md overflow-hidden flex flex-col">
            <div className="bg-slate-900 px-5 py-4 text-white flex items-center justify-between">
              <div className="flex items-center space-x-2.5">
                <div className="p-1.5 rounded-lg bg-emerald-600/30 text-emerald-400 border border-emerald-500/30">
                  <ShoppingBag className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="text-sm font-bold tracking-tight">
                    {isFounder(currentUser) ? "Queue PCB Milling Order" : "Place PCB Milling Order"}
                  </h3>
                  <p className="text-[11px] text-slate-400">Single-sided CNC copper-clad board milling</p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setIsOrderModalOpen(false)}
                className="text-slate-400 hover:text-white p-1 rounded-lg transition-colors cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleAddToOrder} className="p-5 space-y-4 text-xs">
              <div className="bg-emerald-50/60 border border-emerald-200 rounded-xl p-3 flex items-center justify-between">
                <div>
                  <span className="font-bold text-slate-900 block truncate max-w-[220px]">
                    {analysis.board_name}
                  </span>
                  <span className="text-[10px] text-emerald-800 font-medium">
                    {analysis.area_cm2} cm² • Single-Sided FR4 Copper-Clad
                  </span>
                </div>
                <div className="text-right">
                  <span className="text-[10px] text-slate-400 block uppercase font-bold">Estimated Unit Price</span>
                  <span className="font-extrabold text-emerald-900 font-mono text-sm">
                    {formatLKR(analysis.calculated_price_lkr)}
                  </span>
                </div>
              </div>

              <div className="space-y-3">
                <div>
                  <label className="block text-[11px] font-bold text-slate-700 mb-1">
                    Customer / Company Name <span className="text-rose-500">*</span>
                  </label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. Kasun Perera / Apex Robotics"
                    value={customerName}
                    onChange={(e) => setCustomerName(e.target.value)}
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-emerald-500 focus:outline-none"
                  />
                </div>

                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="block text-[11px] font-bold text-slate-700 mb-1">
                      WhatsApp / Phone
                    </label>
                    <input
                      type="text"
                      placeholder="+94 77 ..."
                      value={customerPhone}
                      onChange={(e) => setCustomerPhone(e.target.value)}
                      className="w-full px-3 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-emerald-500 focus:outline-none"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-bold text-slate-700 mb-1">
                      Email Address
                    </label>
                    <input
                      type="email"
                      placeholder="client@email.com"
                      value={customerEmail}
                      onChange={(e) => setCustomerEmail(e.target.value)}
                      className="w-full px-3 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-emerald-500 focus:outline-none"
                    />
                  </div>
                </div>

                {isFounder(currentUser) && (
                  <div>
                    <label className="block text-[11px] font-bold text-slate-700 mb-1">
                      Assigned Partner
                    </label>
                    <select
                      value={assignedPartner}
                      onChange={(e) => setAssignedPartner(e.target.value)}
                      className="w-full px-3 py-2 border border-slate-300 rounded-lg text-xs bg-white focus:ring-2 focus:ring-emerald-500 focus:outline-none font-medium"
                    >
                      {PARTNERS.map((p) => (
                        <option key={p} value={p}>
                          {p}
                        </option>
                      ))}
                    </select>
                  </div>
                )}

                {/* Quantity Stepper */}
                <div className="border border-slate-200 rounded-xl p-3 bg-slate-50 flex items-center justify-between">
                  <div>
                    <span className="block font-bold text-slate-900 text-xs">Quantity (pcs)</span>
                    <span className="text-[10px] text-slate-500">Milling batch count</span>
                  </div>
                  <div className="flex items-center space-x-2">
                    <button
                      type="button"
                      onClick={() => setOrderQuantity(Math.max(1, orderQuantity - 1))}
                      className="w-7 h-7 flex items-center justify-center rounded-lg bg-white border border-slate-300 hover:bg-slate-100 font-bold cursor-pointer"
                    >
                      <Minus className="w-3.5 h-3.5 text-slate-700" />
                    </button>
                    <input
                      type="number"
                      min={1}
                      max={500}
                      value={orderQuantity}
                      onChange={(e) => setOrderQuantity(Math.max(1, parseInt(e.target.value) || 1))}
                      className="w-12 text-center py-1 border border-slate-300 rounded-lg font-bold font-mono text-xs bg-white"
                    />
                    <button
                      type="button"
                      onClick={() => setOrderQuantity(orderQuantity + 1)}
                      className="w-7 h-7 flex items-center justify-center rounded-lg bg-white border border-slate-300 hover:bg-slate-100 font-bold cursor-pointer"
                    >
                      <Plus className="w-3.5 h-3.5 text-slate-700" />
                    </button>
                  </div>
                </div>

                {/* Total Value */}
                <div className="flex justify-between items-center px-1">
                  <span className="text-xs font-bold text-slate-600">Estimated Total Amount:</span>
                  <span className="text-base font-extrabold text-slate-900 font-mono">
                    {formatLKR(
                      (parseFloat(analysis.calculated_price_lkr) * orderQuantity).toFixed(2)
                    )}
                  </span>
                </div>

                <div>
                  <label className="block text-[11px] font-bold text-slate-700 mb-1">
                    Production Notes / Delivery Instructions
                  </label>
                  <textarea
                    rows={2}
                    placeholder="e.g. Urgent prototype delivery by Friday..."
                    value={orderNotes}
                    onChange={(e) => setOrderNotes(e.target.value)}
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-emerald-500 focus:outline-none"
                  />
                </div>
              </div>

              <div className="pt-2 flex items-center justify-end space-x-2">
                <button
                  type="button"
                  onClick={() => setIsOrderModalOpen(false)}
                  className="px-4 py-2 border border-slate-300 rounded-lg text-slate-700 hover:bg-slate-100 font-bold cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={commercialSubmitting}
                  className="px-5 py-2 bg-emerald-600 hover:bg-emerald-500 text-white rounded-lg font-bold shadow-md transition-all cursor-pointer disabled:opacity-50 flex items-center space-x-1.5"
                >
                  <ShoppingBag className="w-4 h-4" />
                  <span>{commercialSubmitting ? "Submitting..." : "Submit PCB Order"}</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ========================================================================= */}
      {/* 3. Success Modal: Quotation Created */}
      {/* ========================================================================= */}
      {quoteSuccessOpen && createdQuotation && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 backdrop-blur-sm p-4 animate-in fade-in">
          <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 w-full max-w-lg overflow-hidden flex flex-col">
            <div className="bg-emerald-600 px-5 py-4 text-white flex items-center justify-between">
              <div className="flex items-center space-x-2">
                <CheckCircle2 className="w-5 h-5 text-white" />
                <h3 className="text-sm font-bold">Estimated Quotation Submitted</h3>
              </div>
              <button
                onClick={() => setQuoteSuccessOpen(false)}
                className="text-emerald-100 hover:text-white p-1 cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-6 space-y-4 text-xs">
              <div className="text-center py-2">
                <span className="text-[10px] font-bold text-slate-400 uppercase tracking-widest block">
                  Quotation Number
                </span>
                <div className="flex items-center justify-center space-x-2 mt-1">
                  <span className="text-2xl font-black font-mono text-slate-900">
                    {createdQuotation.quotation_number}
                  </span>
                  <button
                    onClick={() => copyToClipboard(createdQuotation.quotation_number, "quote")}
                    className="p-1.5 rounded-lg border border-slate-200 hover:bg-slate-100 text-slate-600 cursor-pointer"
                    title="Copy Quote Number"
                  >
                    {copiedQuote ? (
                      <Check className="w-4 h-4 text-emerald-600" />
                    ) : (
                      <Copy className="w-4 h-4" />
                    )}
                  </button>
                </div>
              </div>

              <div className="p-2.5 bg-amber-50 border border-amber-200 rounded-lg text-amber-800 text-[11px]">
                {createdQuotation.estimate_notice || "Notice: This quotation is an initial estimate. The final price may change after technical toolpath review."}
              </div>

              <div className="bg-slate-50 border border-slate-200 rounded-xl p-4 space-y-2">
                <div className="flex justify-between">
                  <span className="text-slate-500">Customer:</span>
                  <strong className="text-slate-900">{createdQuotation.customer_name}</strong>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Item:</span>
                  <strong className="text-slate-900 truncate max-w-[200px]">
                    {createdQuotation.items[0]?.title}
                  </strong>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Quantity:</span>
                  <strong className="text-slate-900">{createdQuotation.items[0]?.quantity} pcs</strong>
                </div>
                <div className="flex justify-between border-t border-slate-200 pt-2 text-sm font-bold">
                  <span className="text-slate-700">Estimated Total:</span>
                  <span className="text-emerald-900 font-mono">
                    {formatLKR(createdQuotation.estimated_amount_lkr || createdQuotation.total_amount_lkr)}
                  </span>
                </div>
              </div>

              <div className="pt-2 flex items-center justify-between">
                <Link
                  href="/portal"
                  className="px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white rounded-lg font-bold"
                >
                  View in Customer Portal
                </Link>
                <button
                  type="button"
                  onClick={() => setQuoteSuccessOpen(false)}
                  className="px-5 py-2 bg-slate-900 hover:bg-slate-800 text-white rounded-lg font-bold cursor-pointer"
                >
                  Done
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* ========================================================================= */}
      {/* 4. Success Modal: Order Queued */}
      {/* ========================================================================= */}
      {orderSuccessOpen && createdOrder && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 backdrop-blur-sm p-4 animate-in fade-in">
          <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 w-full max-w-lg overflow-hidden flex flex-col">
            <div className="bg-slate-900 px-5 py-4 text-white flex items-center justify-between">
              <div className="flex items-center space-x-2">
                <CheckCircle2 className="w-5 h-5 text-emerald-400" />
                <h3 className="text-sm font-bold">PCB Milling Order Received</h3>
              </div>
              <button
                onClick={() => setOrderSuccessOpen(false)}
                className="text-slate-400 hover:text-white p-1 cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-6 space-y-4 text-xs">
              <div className="text-center py-2">
                <span className="text-[10px] font-bold text-slate-400 uppercase tracking-widest block">
                  Production Order Reference
                </span>
                <div className="flex items-center justify-center space-x-2 mt-1">
                  <span className="text-2xl font-black font-mono text-emerald-600">
                    {createdOrder.order_number}
                  </span>
                  <button
                    onClick={() => copyToClipboard(createdOrder.order_number, "order")}
                    className="p-1.5 rounded-lg border border-slate-200 hover:bg-slate-100 text-slate-600 cursor-pointer"
                    title="Copy Order Number"
                  >
                    {copiedOrder ? (
                      <Check className="w-4 h-4 text-emerald-600" />
                    ) : (
                      <Copy className="w-4 h-4" />
                    )}
                  </button>
                </div>
              </div>

              <div className="bg-slate-50 border border-slate-200 rounded-xl p-4 space-y-2">
                <div className="flex justify-between">
                  <span className="text-slate-500">Customer:</span>
                  <strong className="text-slate-900">{createdOrder.customer_name}</strong>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Process:</span>
                  <strong className="text-emerald-700">Single-Sided CNC Board Milling</strong>
                </div>
                <div className="flex justify-between border-t border-slate-200 pt-2 text-sm font-bold">
                  <span className="text-slate-700">Estimated Total:</span>
                  <span className="text-emerald-900 font-mono">
                    {formatLKR(createdOrder.total_amount_lkr)}
                  </span>
                </div>
              </div>

              {!currentUser && (
                <div className="p-3 bg-blue-50 border border-blue-200 rounded-xl text-blue-900 text-xs space-y-2">
                  <p className="font-semibold text-blue-950">📋 Notice for Guest Customers:</p>
                  <p className="text-[11px] text-blue-800 leading-relaxed">
                    Our engineering founders will review your Gerber traces and drill coordinates to verify CNC isolation toolpaths before finalizing your bill.
                  </p>
                  <p className="text-[11px] text-blue-800 leading-relaxed">
                    Keep your reference <strong>{createdOrder.order_number}</strong> handy. We encourage you to create a customer account to track your orders, quotations, and download official invoices.
                  </p>
                  <div className="pt-1">
                    <Link
                      href="/register"
                      className="inline-flex items-center px-3 py-1.5 bg-blue-600 hover:bg-blue-500 text-white rounded-lg text-xs font-bold transition-all shadow-sm"
                    >
                      Create Account to Track Order
                    </Link>
                  </div>
                </div>
              )}

              {currentUser && !isFounder(currentUser) && (
                <div className="p-3 bg-emerald-50 border border-emerald-200 rounded-xl text-emerald-900 text-xs">
                  <p className="font-semibold text-emerald-950">Order successfully submitted!</p>
                  <p className="text-[11px] text-emerald-800 mt-1">
                    Track CNC milling progress, revisions, and invoices in your Customer Portal.
                  </p>
                  <div className="mt-2">
                    <Link
                      href="/portal"
                      className="inline-flex items-center px-3 py-1.5 bg-emerald-600 hover:bg-emerald-500 text-white rounded-lg text-xs font-bold transition-all"
                    >
                      Open Customer Portal
                    </Link>
                  </div>
                </div>
              )}

              <div className="pt-2 flex items-center justify-between">
                {isFounder(currentUser) ? (
                  <Link
                    href="/orders"
                    className="flex items-center space-x-1.5 px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white rounded-lg font-bold shadow-sm"
                  >
                    <ShoppingBag className="w-4 h-4" />
                    <span>Go to Orders Dashboard</span>
                    <ArrowRight className="w-3.5 h-3.5 ml-1" />
                  </Link>
                ) : (
                  <div />
                )}
                <button
                  type="button"
                  onClick={() => setOrderSuccessOpen(false)}
                  className="px-5 py-2 bg-slate-900 hover:bg-slate-800 text-white rounded-lg font-bold cursor-pointer"
                >
                  Done
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* ========================================================================= */}
      {/* 5. Modal: Adjust Internal Business Milling Rate (Founders Only) */}
      {/* ========================================================================= */}
      {isRateModalOpen && isFounder(currentUser) && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 backdrop-blur-sm p-4 animate-in fade-in">
          <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 w-full max-w-sm overflow-hidden flex flex-col">
            <div className="bg-slate-900 px-5 py-4 text-white flex items-center justify-between">
              <div className="flex items-center space-x-2">
                <DollarSign className="w-5 h-5 text-emerald-400" />
                <h3 className="text-sm font-bold">Business Milling Rate</h3>
              </div>
              <button
                onClick={() => setIsRateModalOpen(false)}
                className="text-slate-400 hover:text-white p-1 cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleUpdateMillingRate} className="p-5 space-y-4 text-xs">
              <div className="p-3 bg-amber-50 border border-amber-200 rounded-xl text-amber-900 text-[11px]">
                <p className="font-bold">⚠️ Founders Configuration Only</p>
                <p className="mt-1 text-amber-800">
                  Changing this rate will update all future PCB price estimates. It will not silently alter previously issued quotations or active orders.
                </p>
              </div>

              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1">
                  Milling Rate (LKR per cm²) <span className="text-rose-500">*</span>
                </label>
                <div className="relative">
                  <input
                    type="number"
                    step="0.01"
                    min="1"
                    max="500"
                    required
                    value={newRateInput}
                    onChange={(e) => setNewRateInput(e.target.value)}
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm font-mono font-bold focus:ring-2 focus:ring-emerald-500 focus:outline-none"
                  />
                  <span className="absolute right-3 top-2.5 text-xs text-slate-400 font-mono">
                    LKR/cm²
                  </span>
                </div>
                <span className="text-[10px] text-slate-500 mt-1 block">
                  Current rate: {ratePerCm2.toFixed(2)} LKR/cm²
                </span>
              </div>

              <div className="pt-2 flex items-center justify-end space-x-2">
                <button
                  type="button"
                  onClick={() => setIsRateModalOpen(false)}
                  className="px-4 py-2 border border-slate-300 rounded-lg text-slate-700 hover:bg-slate-100 font-bold cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={updatingRate}
                  className="px-5 py-2 bg-emerald-600 hover:bg-emerald-500 text-white rounded-lg font-bold shadow-md transition-all cursor-pointer disabled:opacity-50"
                >
                  {updatingRate ? "Saving..." : "Save Rate"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
