"use client";

import { useState, useEffect } from "react";
import Link from "next/link";
import { Sidebar } from "@/components/layout/sidebar";
import { Header } from "@/components/layout/header";
import { STLViewer } from "@/components/3d/stl-viewer";
import { formatLKR } from "@/lib/utils";
import { buildWhatsAppUrl, BUSINESS_WHATSAPP_NUMBER } from "@/lib/whatsapp";
import { getStoredUser, getStoredToken, isFounder, AuthUser } from "@/lib/auth";
import {
  Layers,
  UploadCloud,
  FileCode,
  Clock,
  Weight,
  DollarSign,
  Box,
  Download,
  Play,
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
  Info,
} from "lucide-react";

interface DimensionsMM {
  x: number;
  y: number;
  z: number;
}

interface SlicingResult {
  job_id: string;
  cad_model_id: string;
  filename: string;
  dimensions_mm: DimensionsMM;
  volume_cm3: string;
  triangle_count: number;
  layer_height_mm: string;
  infill_percentage: number;
  material: string;
  support_enabled: boolean;
  has_supports?: boolean;
  support_grams?: string;
  support_volume_cm3?: string;
  filament_used_grams: string;
  filament_used_length_mm: string;
  estimated_duration_seconds: number;
  estimated_duration_formatted: string;
  layer_count: number;
  // Internal fields (returned to founders/staff only)
  rate_per_gram_lkr?: string;
  calculated_price_lkr?: string;
  suggested_price_lkr?: string;
  formula_applied?: string;
  gcode_download_url?: string;
  created_at: string;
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
  unit_price_lkr?: string;
  total_price_lkr?: string;
}

interface Quotation {
  id: string;
  quotation_number: string;
  customer_name: string;
  customer_phone?: string;
  customer_email?: string;
  status: string;
  subtotal_lkr?: string;
  discount_lkr?: string;
  total_amount_lkr?: string;
  final_amount_lkr?: string | null;
  valid_until: string;
  notes?: string;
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
  status: string;
  total_amount_lkr: string;
  notes?: string;
  assigned_partner: string;
  created_at: string;
  items: OrderItem[];
}

export default function SlicingStudioPage() {
  const [currentPartner, setCurrentPartner] = useState("Janitha");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [isDragging, setIsDragging] = useState(false);

  // VisionCraft Parameters: Layer height strictly 0.2 or 0.1, Material strictly PLA+, Rate: 25 LKR/g
  const [layerHeight, setLayerHeight] = useState("0.20");
  const [infillPercentage, setInfillPercentage] = useState(20);
  const material = "PLA+";
  const ratePerGram = "25.0";

  const [slicingResult, setSlicingResult] = useState<SlicingResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [manualQuoteRequired, setManualQuoteRequired] = useState(false);

  // Commercial States
  const [isQuoteModalOpen, setIsQuoteModalOpen] = useState(false);
  const [isOrderModalOpen, setIsOrderModalOpen] = useState(false);
  const [activeQuotation, setActiveQuotation] = useState<Quotation | null>(null);
  const [activeOrder, setActiveOrder] = useState<Order | null>(null);
  const [commercialLoading, setCommercialLoading] = useState(false);
  const [copiedNotification, setCopiedNotification] = useState(false);
  const [currentUser, setCurrentUser] = useState<AuthUser | null>(null);

  // Form Fields for Quote / Order
  const [customerName, setCustomerName] = useState("");
  const [customerPhone, setCustomerPhone] = useState("");
  const [customerEmail, setCustomerEmail] = useState("");
  const [orderQuantity, setOrderQuantity] = useState(1);
  const [commercialNotes, setCommercialNotes] = useState("");

  useEffect(() => {
    const user = getStoredUser();
    setCurrentUser(user);
    if (user) {
      setCustomerName(user.full_name || "");
      setCustomerEmail(user.email || "");
      if (user.phone) setCustomerPhone(user.phone);
    }
  }, []);

  const getAuthToken = async (): Promise<string> => {
    return getStoredToken() || "";
  };

  // Process an incoming file from picker or drag-and-drop
  const processIncomingFile = (file: File) => {
    if (!file.name.toLowerCase().endsWith(".stl")) {
      setErrorMessage(`"${file.name}" is not an .stl file. Please choose a valid .stl 3D model.`);
      setSelectedFile(null);
      return;
    }
    setSelectedFile(file);
    setPreviewUrl(null);
    setErrorMessage(null);
    setManualQuoteRequired(false);
  };

  // Handle STL File Selection via file input
  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      processIncomingFile(e.target.files[0]);
    }
  };

  // Drag and drop handlers
  const handleDragOver = (e: React.DragEvent<HTMLElement>) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(true);
  };

  const handleDragLeave = (e: React.DragEvent<HTMLElement>) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(false);
  };

  const handleDrop = (e: React.DragEvent<HTMLElement>) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(false);
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      processIncomingFile(e.dataTransfer.files[0]);
    }
  };

  // Run Slicing & Estimating
  const handleSlice = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFile) {
      setErrorMessage("Please select an .stl file to slice.");
      return;
    }

    setLoading(true);
    setErrorMessage(null);
    setManualQuoteRequired(false);

    try {
      let token = await getAuthToken();
      const formData = new FormData();
      formData.append("file", selectedFile);
      formData.append("layer_height", layerHeight);
      formData.append("infill_percentage", infillPercentage.toString());
      formData.append("material", material);

      const headers: Record<string, string> = {};
      if (token) headers["Authorization"] = `Bearer ${token}`;

      let res = await fetch("/api/v1/3d-printing/upload-and-slice", {
        method: "POST",
        headers,
        body: formData,
      });

      if (!res.ok) {
        let errorMsg = `Server error (${res.status})`;
        let isManualQuote = false;
        try {
          const err = await res.json();
          if (err && typeof err.detail === "object" && err.detail !== null) {
            isManualQuote = err.detail.code === "MANUAL_QUOTE_REQUIRED";
            errorMsg = err.detail.message || errorMsg;
          } else {
            errorMsg = err.detail || errorMsg;
          }
        } catch {
          const text = await res.text();
          if (text) errorMsg = text;
        }
        if (isManualQuote) {
          setSlicingResult(null);
          setManualQuoteRequired(true);
        }
        throw new Error(errorMsg);
      }

      const result: SlicingResult = await res.json();
      setSlicingResult(result);
    } catch (err: any) {
      setErrorMessage(err.message || "An error occurred during slicing.");
    } finally {
      setLoading(false);
    }
  };

  // Single-Click Test with Sample 20mm Cube
  const handleTestSampleCube = async () => {
    setLoading(true);
    setErrorMessage(null);
    setManualQuoteRequired(false);

    try {
      let token = await getAuthToken();
      const headers: Record<string, string> = {};
      if (token) headers["Authorization"] = `Bearer ${token}`;

      let res = await fetch(
        `/api/v1/3d-printing/sample-cube?size_mm=20.0&layer_height=${layerHeight}&infill_percentage=${infillPercentage}&material=${material}`,
        {
          method: "POST",
          headers,
        }
      );

      if (!res.ok) {
        let errorMsg = `Server error (${res.status})`;
        let isManualQuote = false;
        try {
          const err = await res.json();
          if (err && typeof err.detail === "object" && err.detail !== null) {
            isManualQuote = err.detail.code === "MANUAL_QUOTE_REQUIRED";
            errorMsg = err.detail.message || errorMsg;
          } else {
            errorMsg = err.detail || errorMsg;
          }
        } catch {
          const text = await res.text();
          if (text) errorMsg = text;
        }
        if (isManualQuote) {
          setSlicingResult(null);
          setManualQuoteRequired(true);
        }
        throw new Error(errorMsg);
      }

      const result: SlicingResult = await res.json();
      setSlicingResult(result);
      setSelectedFile(null);
      setPreviewUrl(`/api/v1/3d-printing/models/${result.cad_model_id}/stl`);
    } catch (err: any) {
      setErrorMessage(err.message || "Failed to test sample cube.");
    } finally {
      setLoading(false);
    }
  };

  // Handle Create Quotation
  const handleCreateQuotation = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!slicingResult) return;
    setCommercialLoading(true);
    setErrorMessage(null);
    try {
      let token = await getAuthToken();
      const payload = {
        slicing_job_id: slicingResult.job_id,
        customer_name: customerName.trim() || (currentUser?.full_name ?? "Prospective Client"),
        customer_phone: customerPhone.trim() || undefined,
        customer_email: customerEmail.trim() || (currentUser?.email ?? undefined),
        quantity: Number(orderQuantity) || 1,
        notes: commercialNotes.trim() || undefined,
        created_by_partner: isFounder(currentUser) ? currentPartner : "Website Slicer Request",
      };

      const headers: Record<string, string> = { "Content-Type": "application/json" };
      if (token) headers["Authorization"] = `Bearer ${token}`;

      let res = await fetch("/api/v1/commercial/quotations/from-slice", {
        method: "POST",
        headers,
        body: JSON.stringify(payload),
      });

      if (!res.ok) {
        if (res.status === 401) {
          throw new Error("Please sign in or register to submit and save your quotation request.");
        }
        const text = await res.text();
        throw new Error(text || "Failed to create quotation.");
      }

      const quote: Quotation = await res.json();
      setActiveQuotation(quote);
      setIsQuoteModalOpen(false);
      setCustomerName("");
      setCustomerPhone("");
      setCustomerEmail("");
      setOrderQuantity(1);
      setCommercialNotes("");
    } catch (err: any) {
      setErrorMessage(err.message || "Failed to create quotation.");
    } finally {
      setCommercialLoading(false);
    }
  };

  // Handle Add to Order
  const handleCreateOrder = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!slicingResult) return;
    setCommercialLoading(true);
    setErrorMessage(null);
    try {
      let token = await getAuthToken();
      const payload = {
        slicing_job_id: slicingResult.job_id,
        customer_name: customerName.trim() || (currentUser?.full_name ?? "Walk-in Customer"),
        customer_phone: customerPhone.trim() || undefined,
        customer_email: customerEmail.trim() || (currentUser?.email ?? undefined),
        quantity: Number(orderQuantity) || 1,
        notes: commercialNotes.trim() || undefined,
        assigned_partner: currentPartner,
        payment_status: "UNPAID",
      };

      const headers: Record<string, string> = {
        "Content-Type": "application/json",
      };
      if (token) {
        headers["Authorization"] = `Bearer ${token}`;
      }

      let res = await fetch("/api/v1/commercial/orders/from-slice", {
        method: "POST",
        headers,
        body: JSON.stringify(payload),
      });

      if (!res.ok) {
        const text = await res.text();
        throw new Error(text || "Failed to submit print order.");
      }

      const order: Order = await res.json();
      setActiveOrder(order);
      setIsOrderModalOpen(false);
      setCustomerName("");
      setCustomerPhone("");
      setCustomerEmail("");
      setOrderQuantity(1);
      setCommercialNotes("");
    } catch (err: any) {
      setErrorMessage(err.message || "Failed to add to order.");
    } finally {
      setCommercialLoading(false);
    }
  };

  // Copy WhatsApp Quotation Format
  const copyWhatsAppText = (quote: Quotation) => {
    const item = quote.items && quote.items[0];
    const text = `*VisionCraft 3D Printing Quotation*
Quotation No: *${quote.quotation_number}*
Client: *${quote.customer_name}*
Valid Until: ${new Date(quote.valid_until).toLocaleDateString()}

*Specification:*
- Item: ${item?.title || "FDM 3D Print"}
- Material: ${item?.material || "PLA+"} (${item?.layer_height_mm || "0.20"}mm layer height)
- Mass: ${item?.filament_grams || "0"}g per piece
- Quantity: ${item?.quantity || 1} pcs
- Unit Rate: ${formatLKR(item?.unit_price_lkr || "0")} (25.00 LKR/g)
--------------------------------------
*Total Amount: ${formatLKR(quote.total_amount_lkr || "0.00")}*

_VisionCraft Engineering Solutions, Colombo, Sri Lanka_`;

    navigator.clipboard.writeText(text);
    setCopiedNotification(true);
    setTimeout(() => setCopiedNotification(false), 2500);
  };

  return (
    <div className="flex min-h-screen lg:h-screen lg:overflow-hidden bg-slate-100">
      <Sidebar />

      <div className="flex-1 flex flex-col min-w-0 min-h-screen lg:h-screen lg:overflow-hidden">
        <Header currentPartner={currentPartner} />

        {/* Studio Subheader Bar */}
        <div className="bg-white border-b border-slate-200 px-4 sm:px-5 py-2.5 flex items-center justify-between gap-2 shrink-0">
          <div className="flex items-center space-x-3">
            <div className="flex items-center space-x-2">
              <Layers className="w-5 h-5 text-blue-600" />
              <h1 className="text-sm font-bold text-slate-900 tracking-tight">
                3D Printing
              </h1>
            </div>
            <div className="hidden sm:flex items-center space-x-2 text-[11px] text-slate-500 font-medium border-l border-slate-200 pl-3">
              <span>PLA+ only</span>
              <span>•</span>
              <span>0.2mm &amp; 0.1mm layers</span>
            </div>
          </div>

          <div className="flex items-center space-x-2">
            <button
              type="button"
              onClick={handleTestSampleCube}
              disabled={loading}
              className="flex items-center space-x-1.5 px-3 py-1.5 text-xs font-semibold text-blue-700 bg-blue-50 hover:bg-blue-100 border border-blue-200 rounded-lg shadow-sm transition-all cursor-pointer shrink-0"
            >
              <Sparkles className="w-3.5 h-3.5 text-blue-600" />
              <span>Try Sample Model</span>
            </button>
          </div>
        </div>

        {errorMessage && (
          <div
            className={`mx-4 mt-2.5 p-3 rounded-lg text-xs font-medium flex flex-wrap items-center justify-between gap-2 shrink-0 border ${
              manualQuoteRequired
                ? "bg-amber-50 border-amber-300 text-amber-900"
                : "bg-rose-50 border-rose-200 text-rose-800"
            }`}
          >
            <div className="flex items-center space-x-2">
              <AlertCircle
                className={`w-4 h-4 shrink-0 ${
                  manualQuoteRequired ? "text-amber-600" : "text-rose-600"
                }`}
              />
              <span>{errorMessage}</span>
            </div>
            {manualQuoteRequired && (
              <a
                href={buildWhatsAppUrl(
                  BUSINESS_WHATSAPP_NUMBER,
                  `Hi VisionCraft! I'd like to request a manual 3D printing quote for "${selectedFile?.name || "my STL model"}" (${layerHeight} mm, ${infillPercentage}% infill, ${material}). The file is too large for instant estimation.`
                )}
                target="_blank"
                rel="noopener noreferrer"
                className="px-3 py-1.5 bg-amber-600 hover:bg-amber-500 text-white font-bold rounded-md text-[11px] shrink-0 transition-colors"
              >
                Request Manual Quote
              </a>
            )}
          </div>
        )}

        {/* Main Studio Viewport */}
        <main className="flex-1 flex flex-col lg:flex-row lg:overflow-hidden p-3 gap-3">
          {/* Left: Interactive 3D Preview */}
          <div className="flex-1 min-w-0 h-[360px] lg:h-full bg-slate-900 rounded-xl border border-slate-800 shadow-sm flex flex-col overflow-hidden relative">
            {/* 3D Viewport Header Bar */}
            <div className="h-10 px-4 flex items-center justify-between bg-slate-800/90 border-b border-slate-700/60 shrink-0 text-slate-200">
              <div className="flex items-center space-x-2">
                <Eye className="w-4 h-4 text-blue-400" />
                <span className="text-xs font-bold text-slate-100">
                  3D Model Preview
                </span>
              </div>
              <div className="flex items-center space-x-2 text-[11px] text-slate-400 font-medium truncate max-w-xs">
                {selectedFile ? (
                  <span className="text-emerald-400 font-semibold truncate max-w-xs">
                    {selectedFile.name}
                  </span>
                ) : previewUrl ? (
                  <span className="text-blue-400 font-semibold">Sample Cube (20mm)</span>
                ) : (
                  <span>220×220mm Print Bed</span>
                )}
              </div>
            </div>

            {/* 3D Canvas Mount Point */}
            <div className="flex-1 relative w-full h-full min-h-[300px]">
              <STLViewer
                file={selectedFile}
                modelUrl={previewUrl}
                className="w-full h-full absolute inset-0"
              />
            </div>
          </div>

          {/* Right Panel: Upload, Settings & Estimate */}
          <div className="w-full lg:w-[400px] shrink-0 lg:h-full flex flex-col lg:overflow-y-auto space-y-3 pr-0.5">
            {/* Parameters & Upload Form Card */}
            <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-4 space-y-3.5 shrink-0">
              <h2 className="text-xs font-bold text-slate-900 uppercase tracking-wider flex items-center space-x-2">
                <Box className="w-4 h-4 text-blue-600" />
                <span>Print Settings</span>
              </h2>

              <form onSubmit={handleSlice} className="space-y-3 text-xs">
                {/* Drag & Drop File Zone */}
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">
                    Upload .STL 3D Model
                  </label>
                  <label
                    htmlFor="stl-upload-input"
                    onDragOver={handleDragOver}
                    onDragLeave={handleDragLeave}
                    onDrop={handleDrop}
                    className={`block border-2 border-dashed rounded-xl p-3 text-center cursor-pointer transition-all ${
                      isDragging
                        ? "border-blue-500 bg-blue-50/70 scale-[1.01]"
                        : selectedFile
                        ? "border-emerald-400 bg-emerald-50/30 hover:border-emerald-500"
                        : "border-slate-300 hover:border-blue-400 hover:bg-slate-50 bg-slate-50/50"
                    }`}
                  >
                    <input
                      type="file"
                      accept=".stl,.STL,model/stl,application/sla,application/vnd.ms-pki.stl,application/octet-stream"
                      onChange={handleFileChange}
                      className="hidden"
                      id="stl-upload-input"
                    />
                    <UploadCloud
                      className={`w-6 h-6 mx-auto mb-1 transition-colors ${
                        isDragging ? "text-blue-600 animate-bounce" : selectedFile ? "text-emerald-600" : "text-slate-400"
                      }`}
                    />
                    <div className="text-[11px] font-semibold text-blue-600 hover:text-blue-500">
                      {isDragging ? "Drop .stl file here" : "Browse or drag & drop .stl file"}
                    </div>
                    <p className="text-[10px] text-slate-500 mt-0.5 truncate">
                      {selectedFile ? (
                        <span className="font-semibold text-emerald-700 block">
                          ✓ {selectedFile.name} ({(selectedFile.size / 1024).toFixed(1)} KB)
                        </span>
                      ) : (
                        "Binary & ASCII formats supported"
                      )}
                    </p>
                  </label>
                </div>

                {/* Slicing Parameter Controls */}
                <div className="grid grid-cols-2 gap-2.5 pt-0.5">
                  {/* Layer Height (Strictly 0.2 or 0.1 mm) */}
                  <div>
                    <label className="block font-semibold text-slate-700 mb-1">
                      Layer Height
                    </label>
                    <select
                      value={layerHeight}
                      onChange={(e) => setLayerHeight(e.target.value)}
                      className="w-full border border-slate-300 rounded-md p-1.5 bg-white text-slate-800 focus:ring-2 focus:ring-blue-500 font-medium text-xs"
                    >
                      <option value="0.20">0.20 mm (Standard)</option>
                      <option value="0.10">0.10 mm (Fine Detail)</option>
                    </select>
                  </div>

                  {/* Material (Strictly PLA+) */}
                  <div>
                    <label className="block font-semibold text-slate-700 mb-1">
                      Material
                    </label>
                    <div className="p-1.5 bg-slate-100 border border-slate-200 rounded-md text-slate-800 font-semibold text-xs">
                      PLA+
                    </div>
                  </div>
                </div>

                {/* Infill Slider */}
                <div>
                  <div className="flex justify-between items-center mb-0.5">
                    <label className="font-semibold text-slate-700">
                      Infill Density: <span className="text-blue-600 font-bold">{infillPercentage}%</span>
                    </label>
                    <span className="text-[10px] text-slate-500">Grid / Gyroid</span>
                  </div>
                  <input
                    type="range"
                    min="10"
                    max="100"
                    step="5"
                    value={infillPercentage}
                    onChange={(e) => setInfillPercentage(parseInt(e.target.value))}
                    className="w-full accent-blue-600 cursor-pointer"
                  />
                  <div className="flex justify-between text-[10px] text-slate-400">
                    <span>10% Light</span>
                    <span>20% Std</span>
                    <span>50% Rigid</span>
                    <span>100% Solid</span>
                  </div>
                </div>

                {/* Support Detection */}
                <div className="pt-0.5">
                  <div className="p-2 bg-cyan-50/70 border border-cyan-200 rounded-md text-[10px] text-cyan-900 font-medium flex items-center space-x-1.5">
                    <span className="w-1.5 h-1.5 rounded-full bg-cyan-500 shrink-0"></span>
                    <span>Automatic Support Detection Enabled</span>
                  </div>
                </div>

                <div className="pt-1">
                  <button
                    type="submit"
                    disabled={loading || !selectedFile}
                    className="w-full py-2 px-4 bg-blue-600 hover:bg-blue-500 text-white font-bold text-xs rounded-lg shadow-sm flex items-center justify-center space-x-2 disabled:opacity-50 transition-all cursor-pointer"
                  >
                    <Play className="w-3.5 h-3.5 fill-white" />
                    <span>{loading ? "Calculating..." : "Calculate Weight & Time"}</span>
                  </button>
                </div>
              </form>
            </div>

            {/* Telemetry Output Card (NO customer-facing price/rate/cost) */}
            <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-4 space-y-3 shrink-0">
              <h2 className="text-xs font-bold text-slate-900 uppercase tracking-wider flex items-center space-x-2">
                <FileCode className="w-4 h-4 text-emerald-600" />
                <span>Estimated Print Summary</span>
              </h2>

              {slicingResult ? (
                <div className="space-y-3">
                  {/* Telemetry Stats Grid: Weight & Print Time */}
                  <div className="grid grid-cols-2 gap-2 text-xs">
                    <div className="bg-slate-50 p-3 rounded-lg border border-slate-200">
                      <div className="flex items-center space-x-1.5 text-slate-500 mb-0.5">
                        <Weight className="w-3.5 h-3.5 text-blue-600" />
                        <span className="font-medium text-[10px]">Estimated Weight</span>
                      </div>
                      <span className="text-base font-bold text-slate-900 font-mono">
                        {slicingResult.filament_used_grams} g
                      </span>
                    </div>

                    <div className="bg-slate-50 p-3 rounded-lg border border-slate-200">
                      <div className="flex items-center space-x-1.5 text-slate-500 mb-0.5">
                        <Clock className="w-3.5 h-3.5 text-emerald-600" />
                        <span className="font-medium text-[10px]">Print Time</span>
                      </div>
                      <span className="text-base font-bold text-slate-900 font-mono">
                        {slicingResult.estimated_duration_formatted}
                      </span>
                    </div>
                  </div>

                  {/* Founders-only suggested price preview */}
                  {isFounder(currentUser) && slicingResult.suggested_price_lkr && (
                    <div className="bg-amber-50 border border-amber-200 rounded-lg p-2.5 text-[11px] flex items-center justify-between">
                      <span className="font-semibold text-amber-900">
                        Internal Suggested Price (founders only)
                      </span>
                      <span className="font-mono font-bold text-amber-950">
                        {formatLKR(slicingResult.suggested_price_lkr)}
                      </span>
                    </div>
                  )}

                  {/* Commercial Action: Request a quote */}
                  <div className="pt-2 border-t border-slate-200/80">
                    <button
                      type="button"
                      onClick={() => {
                        setOrderQuantity(1);
                        setIsQuoteModalOpen(true);
                      }}
                      className="w-full py-2.5 px-3 bg-blue-600 hover:bg-blue-500 text-white rounded-lg text-xs font-bold flex items-center justify-center space-x-1.5 shadow-sm transition-all cursor-pointer"
                    >
                      <FileText className="w-4 h-4 text-blue-100" />
                      <span>Request a quote</span>
                    </button>
                    <p className="text-[10px] text-slate-500 text-center mt-1.5">
                      Our team will review your model and send you the final price.
                    </p>
                  </div>
                </div>
              ) : (
                <div className="py-5 px-3 flex flex-col items-center justify-center text-center border-2 border-dashed border-slate-200 rounded-xl">
                  <Layers className="w-7 h-7 text-slate-300 mb-1" />
                  <span className="font-bold text-xs text-slate-700">No Model Sliced Yet</span>
                  <p className="text-[10px] text-slate-400 mt-0.5 max-w-xs">
                    Choose an .stl model or use 1-Click Test Cube to see the estimated weight and print time.
                  </p>
                </div>
              )}
            </div>
          </div>
        </main>
      </div>

      {/* ========================================================================= */}
      {/* 1. Modal: Create Quotation */}
      {/* ========================================================================= */}
      {isQuoteModalOpen && slicingResult && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 backdrop-blur-sm p-4 animate-in fade-in">
          <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 w-full max-w-md overflow-hidden flex flex-col">
            <div className="bg-slate-900 px-5 py-4 text-white flex items-center justify-between">
              <div className="flex items-center space-x-2.5">
                <div className="p-1.5 rounded-lg bg-blue-600/30 text-blue-400 border border-blue-500/30">
                  <FileText className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="text-sm font-bold tracking-tight">Request a quote</h3>
                  <p className="text-[11px] text-slate-400">We will review your model and send you the final price</p>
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
              {!currentUser && (
                <div className="p-2.5 bg-blue-50 border border-blue-200 rounded-lg text-blue-800 text-[11px] flex items-center justify-between">
                  <span>Track your quote in the portal:</span>
                  <div className="flex items-center space-x-2 font-bold shrink-0">
                    <Link href="/login" className="text-blue-700 underline">Sign In</Link>
                    <span>•</span>
                    <Link href="/register" className="text-blue-700 underline">Register</Link>
                  </div>
                </div>
              )}

              {/* Sliced Model Summary Pill (NO price/rate) */}
              <div className="bg-slate-50 border border-slate-200 rounded-xl p-3 flex items-center justify-between">
                <div>
                  <span className="font-bold text-slate-900 block truncate max-w-[220px]">
                    {slicingResult.filename}
                  </span>
                  <span className="text-[10px] text-slate-500 font-medium">
                    {slicingResult.material} • {slicingResult.layer_height_mm}mm layers
                  </span>
                </div>
                <div className="text-right font-mono text-[11px] text-slate-700">
                  <span className="block font-bold">{slicingResult.filament_used_grams} g</span>
                  <span className="text-slate-500">{slicingResult.estimated_duration_formatted}</span>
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
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-blue-500 focus:outline-none"
                  />
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  <div>
                    <label className="block text-[11px] font-bold text-slate-700 mb-1">
                      WhatsApp / Phone <span className="text-rose-500">*</span>
                    </label>
                    <input
                      type="text"
                      required
                      placeholder="+94 77 ..."
                      value={customerPhone}
                      onChange={(e) => setCustomerPhone(e.target.value)}
                      className="w-full px-3 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-blue-500 focus:outline-none"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-bold text-slate-700 mb-1">
                      Email (Optional)
                    </label>
                    <input
                      type="email"
                      placeholder="client@email.com"
                      value={customerEmail}
                      onChange={(e) => setCustomerEmail(e.target.value)}
                      className="w-full px-3 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-blue-500 focus:outline-none"
                    />
                  </div>
                </div>

                {/* Quantity Stepper & Live Total */}
                <div className="border border-slate-200 rounded-xl p-3 bg-blue-50/40 flex items-center justify-between">
                  <div>
                    <span className="block font-bold text-slate-900 text-xs">Quantity</span>
                    <span className="text-[10px] text-slate-500">Number of printed units</span>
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

                {/* Submit Quote Button Text */}
                <div>
                  <label className="block text-[11px] font-bold text-slate-700 mb-1">
                    Special Notes / Specifications
                  </label>
                  <textarea
                    rows={2}
                    placeholder="e.g. 20% infill, black PLA+, smooth bed finish"
                    value={commercialNotes}
                    onChange={(e) => setCommercialNotes(e.target.value)}
                    className="w-full px-3 py-1.5 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-blue-500 focus:outline-none"
                  />
                </div>
              </div>

              {/* Action Buttons */}
              <div className="pt-2 flex items-center space-x-2">
                <button
                  type="button"
                  onClick={() => setIsQuoteModalOpen(false)}
                  className="flex-1 py-2 px-3 border border-slate-300 text-slate-700 font-semibold rounded-lg hover:bg-slate-50 transition-colors cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={commercialLoading}
                  className="flex-1 py-2 px-3 bg-blue-600 hover:bg-blue-500 text-white font-bold rounded-lg shadow-sm transition-all disabled:opacity-50 cursor-pointer flex items-center justify-center space-x-1.5"
                >
                  {commercialLoading ? (
                    <span>Submitting...</span>
                  ) : (
                    <>
                      <FileText className="w-3.5 h-3.5" />
                      <span>Submit Quote Request</span>
                    </>
                  )}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ========================================================================= */}
      {/* 2. Modal: Add to Active Order */}
      {/* ========================================================================= */}
      {isOrderModalOpen && slicingResult && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 backdrop-blur-sm p-4 animate-in fade-in">
          <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 w-full max-w-md overflow-hidden flex flex-col">
            <div className="bg-slate-900 px-5 py-4 text-white flex items-center justify-between">
              <div className="flex items-center space-x-2.5">
                <div className="p-1.5 rounded-lg bg-emerald-600/30 text-emerald-400 border border-emerald-500/30">
                  <ShoppingBag className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="text-sm font-bold tracking-tight">Queue Active Production Order</h3>
                  <p className="text-[11px] text-slate-400">Assigns job directly to 3D printer queue</p>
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

            <form onSubmit={handleCreateOrder} className="p-5 space-y-4 text-xs">
              {/* Sliced Model Summary */}
              <div className="bg-slate-50 border border-slate-200 rounded-xl p-3 flex items-center justify-between">
                <div>
                  <span className="font-bold text-slate-900 block truncate max-w-[220px]">
                    {slicingResult.filename}
                  </span>
                  <span className="text-[10px] text-slate-500 font-medium">
                    {slicingResult.estimated_duration_formatted} print time • {slicingResult.filament_used_grams}g
                  </span>
                </div>
                <div className="text-right">
                  <span className="text-[10px] text-slate-400 block uppercase font-bold">Weight</span>
                  <span className="font-extrabold text-slate-900 font-mono text-sm">
                    {slicingResult.filament_used_grams} g
                  </span>
                </div>
              </div>

              {/* Customer Inputs */}
              <div className="space-y-3">
                <div>
                  <label className="block text-[11px] font-bold text-slate-700 mb-1">
                    Customer Name <span className="text-rose-500">*</span>
                  </label>
                  <input
                    type="text"
                    required
                    placeholder="Customer or Project Name"
                    value={customerName}
                    onChange={(e) => setCustomerName(e.target.value)}
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-emerald-500 focus:outline-none"
                  />
                </div>

                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="block text-[11px] font-bold text-slate-700 mb-1">
                      Contact Phone / WhatsApp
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

                {/* Quantity */}
                <div className="border border-slate-200 rounded-xl p-3 bg-emerald-50/40 flex items-center justify-between">
                  <div>
                    <span className="block font-bold text-slate-900 text-xs">Batch Quantity</span>
                    <span className="text-[10px] text-slate-500">Number of copies to produce</span>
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

                {/* Production Total */}
                <div className="flex justify-between items-center px-1">
                  <span className="text-xs font-bold text-slate-600">Pricing:</span>
                  <span className="text-xs font-semibold text-slate-500">
                    Confirmed after quote review
                  </span>
                </div>

                <div>
                  <label className="block text-[11px] font-bold text-slate-700 mb-1">
                    Production Notes / Filament Color
                  </label>
                  <textarea
                    rows={2}
                    placeholder="e.g. Standard Black PLA+, smooth finish, priority print"
                    value={commercialNotes}
                    onChange={(e) => setCommercialNotes(e.target.value)}
                    className="w-full px-3 py-1.5 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-emerald-500 focus:outline-none"
                  />
                </div>
              </div>

              {/* Action Buttons */}
              <div className="pt-2 flex items-center space-x-2">
                <button
                  type="button"
                  onClick={() => setIsOrderModalOpen(false)}
                  className="flex-1 py-2 px-3 border border-slate-300 text-slate-700 font-semibold rounded-lg hover:bg-slate-50 transition-colors cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={commercialLoading}
                  className="flex-1 py-2 px-3 bg-emerald-600 hover:bg-emerald-500 text-white font-bold rounded-lg shadow-sm transition-all disabled:opacity-50 cursor-pointer flex items-center justify-center space-x-1.5"
                >
                  {commercialLoading ? (
                    <span>Queueing...</span>
                  ) : (
                    <>
                      <ShoppingBag className="w-3.5 h-3.5" />
                      <span>Confirm & Queue Order</span>
                    </>
                  )}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ========================================================================= */}
      {/* 3. Modal: Quote Request Confirmation (NO price/rate for customers) */}
      {activeQuotation && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/70 backdrop-blur-sm p-4 overflow-y-auto animate-in fade-in">
          <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 w-full max-w-md overflow-hidden flex flex-col my-auto">
            <div className="bg-slate-900 px-5 py-4 text-white flex items-center justify-between">
              <div className="flex items-center space-x-2">
                <CheckCircle2 className="w-5 h-5 text-emerald-400" />
                <span className="font-bold text-sm">Quote Request Received</span>
              </div>
              <button
                type="button"
                onClick={() => setActiveQuotation(null)}
                className="p-1 text-slate-400 hover:text-white rounded-lg cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-6 space-y-4 text-xs text-slate-800">
              <div className="text-center py-2">
                <span className="text-[10px] font-bold uppercase tracking-widest text-slate-400 block">
                  Reference Number
                </span>
                <span className="text-2xl font-black font-mono text-blue-700 block mt-1">
                  {activeQuotation.quotation_number}
                </span>
                <p className="text-xs text-slate-600 mt-2">
                  Our team will review your model and send you the final price via your provided contact details.
                </p>
              </div>

              {activeQuotation.items[0] && (
                <div className="bg-slate-50 border border-slate-200 rounded-xl p-3 space-y-1 text-xs">
                  <div className="flex justify-between">
                    <span className="text-slate-500">Model</span>
                    <span className="font-semibold text-slate-900 truncate max-w-[200px]">{activeQuotation.items[0].title}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500">Material / Qty</span>
                    <span className="font-semibold text-slate-900">{activeQuotation.items[0].material} · {activeQuotation.items[0].quantity} pcs</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500">Estimated Weight</span>
                    <span className="font-mono font-bold text-slate-900">{activeQuotation.items[0].filament_grams} g</span>
                  </div>
                </div>
              )}

              {!currentUser && (
                <div className="p-3 bg-blue-50 border border-blue-200 rounded-xl text-blue-900 flex items-center justify-between gap-2">
                  <span className="text-[11px]">Create an account to track your quote:</span>
                  <Link href="/register" className="font-bold text-blue-700 underline shrink-0">
                    Register
                  </Link>
                </div>
              )}

              <a
                href={buildWhatsAppUrl(
                  [
                    `*VisionCraft 3D Print Quote Request*`,
                    `Reference: *${activeQuotation.quotation_number}*`,
                    `Name: ${activeQuotation.customer_name}`,
                    activeQuotation.customer_phone ? `Phone: ${activeQuotation.customer_phone}` : null,
                    activeQuotation.customer_email ? `Email: ${activeQuotation.customer_email}` : null,
                    activeQuotation.items[0] ? `Model: ${activeQuotation.items[0].title}` : null,
                    activeQuotation.items[0]
                      ? `Material / Qty: ${activeQuotation.items[0].material} · ${activeQuotation.items[0].quantity} pcs`
                      : null,
                    activeQuotation.items[0] ? `Est. Weight: ${activeQuotation.items[0].filament_grams} g` : null,
                    activeQuotation.notes ? `Notes: ${activeQuotation.notes}` : null,
                    ``,
                    `Hi VisionCraft, I just submitted a 3D print quote request. Please send me the final price!`,
                  ]
                    .filter(Boolean)
                    .join("\n"),
                  BUSINESS_WHATSAPP_NUMBER
                )}
                target="_blank"
                rel="noopener noreferrer"
                className="w-full py-2.5 px-4 bg-emerald-600 hover:bg-emerald-500 text-white font-bold rounded-lg text-xs flex items-center justify-center space-x-1.5 transition"
              >
                <span>Notify on WhatsApp</span>
              </a>

              <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
                {isFounder(currentUser) ? (
                  <Link
                    href="/orders"
                    className="py-2 px-4 bg-blue-600 hover:bg-blue-500 text-white font-bold rounded-lg text-xs"
                  >
                    Review in Orders
                  </Link>
                ) : currentUser ? (
                  <Link
                    href="/portal"
                    className="py-2 px-4 bg-blue-600 hover:bg-blue-500 text-white font-bold rounded-lg text-xs"
                  >
                    Open Customer Portal
                  </Link>
                ) : null}
                <button
                  type="button"
                  onClick={() => setActiveQuotation(null)}
                  className="py-2 px-4 bg-slate-900 hover:bg-slate-800 text-white font-bold rounded-lg text-xs cursor-pointer"
                >
                  Done
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* ========================================================================= */}
      {/* 4. Modal / Toast: Active Order Confirmation */}
      {/* ========================================================================= */}
      {activeOrder && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 backdrop-blur-sm p-4 animate-in fade-in">
          <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 w-full max-w-md overflow-hidden flex flex-col">
            <div className="bg-slate-900 px-5 py-4 text-white flex items-center justify-between">
              <div className="flex items-center space-x-2.5">
                <div className="p-1.5 rounded-lg bg-emerald-600/30 text-emerald-400 border border-emerald-500/30">
                  <CheckCircle2 className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="text-sm font-bold tracking-tight">Order Request Received</h3>
                  <p className="text-[11px] text-slate-400">3D Printing Service Pipeline</p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setActiveOrder(null)}
                className="text-slate-400 hover:text-white p-1 rounded-lg transition-colors cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-5 space-y-4 text-xs">
              <div className="text-center py-2">
                <span className="text-[10px] font-bold text-slate-400 uppercase tracking-widest block">
                  Order Reference Number
                </span>
                <span className="text-2xl font-black font-mono text-emerald-600 block mt-1">
                  {activeOrder.order_number}
                </span>
                <span className="text-[11px] text-slate-500 mt-1 block">
                  Estimated Total: <strong>{formatLKR(activeOrder.total_amount_lkr)}</strong>
                </span>
              </div>

              {!currentUser && (
                <div className="p-3 bg-blue-50 border border-blue-200 rounded-xl text-blue-900 text-xs space-y-2">
                  <p className="font-semibold text-blue-950">📋 Notice for Guest Customers:</p>
                  <p className="text-[11px] text-blue-800 leading-relaxed">
                    Our team will verify slicing geometry, estimated filament mass, and print duration before issuing your final invoice.
                  </p>
                  <p className="text-[11px] text-blue-800 leading-relaxed">
                    You can track your order using reference <strong>{activeOrder.order_number}</strong>. We encourage you to create an account to view real-time production updates, revisions, and invoices.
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
                  <p className="font-semibold text-emerald-950">Your order has been queued!</p>
                  <p className="text-[11px] text-emerald-800 mt-1">
                    You can monitor its status, revisions, and download invoices directly from your Customer Portal.
                  </p>
                  <div className="mt-2.5">
                    <Link
                      href="/portal"
                      className="inline-flex items-center px-3 py-1.5 bg-emerald-600 hover:bg-emerald-500 text-white rounded-lg text-xs font-bold transition-all"
                    >
                      Open Customer Portal
                    </Link>
                  </div>
                </div>
              )}

              {isFounder(currentUser) && (
                <div className="flex justify-end pt-2">
                  <Link
                    href="/orders"
                    className="inline-flex items-center space-x-1.5 px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white rounded-lg font-bold"
                  >
                    <span>View in Orders Dashboard</span>
                  </Link>
                </div>
              )}

              <div className="flex justify-end pt-2 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => setActiveOrder(null)}
                  className="px-5 py-2 bg-slate-900 hover:bg-slate-800 text-white rounded-lg font-bold cursor-pointer"
                >
                  Done
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
