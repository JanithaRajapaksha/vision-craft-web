"use client";

import { useState, useEffect } from "react";
import Link from "next/link";
import {
  Send,
  CheckCircle2,
  AlertCircle,
  Layers,
  Cpu,
  Mail,
  MessageSquare,
  Info,
} from "lucide-react";
import { getStoredToken, getStoredUser } from "@/lib/auth";
import { CONTACT_EMAIL, WHATSAPP_URL } from "@/lib/seo";

const SERVICE_CATEGORIES = [
  { value: "3D_PRINTING", label: "3D Printing" },
  { value: "PCB_DESIGN", label: "PCB Design & Prototyping" },
  { value: "CAD_MODEL", label: "3D Modelling & CAD Design" },
  { value: "OTHER", label: "Other / Custom Engineering Project" },
] as const;

type ServiceCategoryValue = (typeof SERVICE_CATEGORIES)[number]["value"];

interface FormErrors {
  fullName?: string;
  email?: string;
  phone?: string;
  subject?: string;
  message?: string;
}

interface SubmissionSuccess {
  referenceNumber: string;
  serviceLabel: string;
  email: string;
}

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function ContactInquiryForm() {
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [serviceCategory, setServiceCategory] =
    useState<ServiceCategoryValue>("3D_PRINTING");
  const [subject, setSubject] = useState("");
  const [message, setMessage] = useState("");

  const [fieldErrors, setFieldErrors] = useState<FormErrors>({});
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [submitted, setSubmitted] = useState<SubmissionSuccess | null>(null);

  useEffect(() => {
    const user = getStoredUser();
    if (user) {
      if (user.full_name) setFullName(user.full_name);
      if (user.email && user.email.includes("@")) setEmail(user.email);
      if (user.phone) setPhone(user.phone);
    }
  }, []);

  const validate = (): FormErrors => {
    const errors: FormErrors = {};
    const cleanName = fullName.trim();
    const cleanEmail = email.trim();
    const cleanPhone = phone.trim();
    const cleanSubject = subject.trim();
    const cleanMessage = message.trim();

    if (cleanName.length < 2) {
      errors.fullName = "Please enter your full name (at least 2 characters).";
    }
    if (!cleanEmail || !EMAIL_PATTERN.test(cleanEmail)) {
      errors.email = "Please enter a valid email address.";
    }
    if (cleanPhone && cleanPhone.replace(/\D/g, "").length < 7) {
      errors.phone = "Please enter a valid phone number or leave it blank.";
    }
    if (cleanSubject.length < 2) {
      errors.subject = "Please enter a short subject (at least 2 characters).";
    } else if (cleanSubject.length > 255) {
      errors.subject = "Subject must be 255 characters or fewer.";
    }
    if (cleanMessage.length < 10) {
      errors.message =
        "Please describe your project or question (at least 10 characters).";
    }

    return errors;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitError(null);
    setSubmitted(null);

    const errors = validate();
    setFieldErrors(errors);
    if (Object.keys(errors).length > 0) {
      return;
    }

    setSubmitting(true);
    try {
      const token = getStoredToken();
      const user = getStoredUser();
      const headers: Record<string, string> = {
        "Content-Type": "application/json",
      };
      if (token) {
        headers["Authorization"] = `Bearer ${token}`;
      }

      const categoryLabel =
        SERVICE_CATEGORIES.find((c) => c.value === serviceCategory)?.label ||
        serviceCategory;

      const noteParts = ["Submitted via /contact page"];
      if (user && email.trim().toLowerCase() !== user.email.toLowerCase()) {
        noteParts.push(`Preferred reply email: ${email.trim()}`);
      }
      if (user && fullName.trim() !== user.full_name) {
        noteParts.push(`Contact name: ${fullName.trim()}`);
      }

      const res = await fetch("/api/v1/commercial/customer-request", {
        method: "POST",
        headers,
        body: JSON.stringify({
          service_type: serviceCategory,
          title: subject.trim(),
          description: message.trim(),
          quantity: 1,
          customer_name: fullName.trim(),
          customer_email: email.trim(),
          customer_phone: phone.trim() || undefined,
          notes: noteParts.join(" | "),
        }),
      });

      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        const detail =
          typeof data?.detail === "string"
            ? data.detail
            : "Could not submit your inquiry right now. Please try again or contact us directly.";
        throw new Error(detail);
      }

      setSubmitted({
        referenceNumber: data.quotation_number || data.id || "Submitted",
        serviceLabel: categoryLabel,
        email: email.trim(),
      });
      setSubject("");
      setMessage("");
      setFieldErrors({});
    } catch (err: unknown) {
      const errorMessage =
        err instanceof Error
          ? err.message
          : "An unexpected error occurred while submitting your inquiry.";
      setSubmitError(errorMessage);
    } finally {
      setSubmitting(false);
    }
  };

  const clearFieldError = (field: keyof FormErrors) => {
    if (fieldErrors[field]) {
      setFieldErrors((prev) => ({ ...prev, [field]: undefined }));
    }
  };

  return (
    <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 sm:p-8 shadow-xl">
      <div className="mb-6">
        <span className="text-xs font-bold uppercase tracking-wider text-blue-400 block mb-1">
          Project &amp; Service Inquiry
        </span>
        <h2 className="text-xl sm:text-2xl font-extrabold text-white tracking-tight">
          Send Us Your Project Details
        </h2>
        <p className="text-xs sm:text-sm text-slate-400 mt-1.5">
          Fill in the form below and our engineering team will log your request for review and follow up via email or phone.
        </p>
      </div>

      {submitted && (
        <div
          role="status"
          className="mb-6 p-4 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-200 text-xs sm:text-sm"
        >
          <div className="flex items-start space-x-3">
            <CheckCircle2
              className="w-5 h-5 text-emerald-400 shrink-0 mt-0.5"
              aria-hidden="true"
            />
            <div className="space-y-1.5">
              <p className="font-bold text-white">
                Inquiry received — Reference #{submitted.referenceNumber}
              </p>
              <p className="text-xs text-emerald-200/90 leading-relaxed">
                Your <span className="font-semibold">{submitted.serviceLabel}</span> inquiry has been recorded for engineering review. We will follow up with you at{" "}
                <span className="font-semibold text-white">{submitted.email}</span>.
              </p>
            </div>
          </div>
        </div>
      )}

      {submitError && (
        <div
          role="alert"
          className="mb-6 p-4 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-200 text-xs sm:text-sm flex items-start space-x-3"
        >
          <AlertCircle
            className="w-5 h-5 text-rose-400 shrink-0 mt-0.5"
            aria-hidden="true"
          />
          <div>
            <p className="font-semibold text-rose-100">Submission failed</p>
            <p className="text-xs text-rose-200/90 mt-0.5">{submitError}</p>
          </div>
        </div>
      )}

      <form onSubmit={handleSubmit} noValidate className="space-y-5">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label
              htmlFor="contact-full-name"
              className="block text-xs font-semibold text-slate-200 mb-1.5"
            >
              Full Name <span className="text-rose-400">*</span>
            </label>
            <input
              id="contact-full-name"
              name="fullName"
              type="text"
              required
              value={fullName}
              onChange={(e) => {
                setFullName(e.target.value);
                clearFieldError("fullName");
              }}
              aria-invalid={Boolean(fieldErrors.fullName)}
              aria-describedby={fieldErrors.fullName ? "error-full-name" : undefined}
              placeholder="e.g. Kasun Perera"
              className="w-full px-3.5 py-2.5 bg-slate-950/70 border border-slate-700 rounded-xl text-sm text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent transition"
            />
            {fieldErrors.fullName && (
              <p id="error-full-name" className="mt-1.5 text-xs text-rose-400">
                {fieldErrors.fullName}
              </p>
            )}
          </div>

          <div>
            <label
              htmlFor="contact-email"
              className="block text-xs font-semibold text-slate-200 mb-1.5"
            >
              Email Address <span className="text-rose-400">*</span>
            </label>
            <input
              id="contact-email"
              name="email"
              type="email"
              required
              value={email}
              onChange={(e) => {
                setEmail(e.target.value);
                clearFieldError("email");
              }}
              aria-invalid={Boolean(fieldErrors.email)}
              aria-describedby={fieldErrors.email ? "error-email" : undefined}
              placeholder="you@example.com"
              className="w-full px-3.5 py-2.5 bg-slate-950/70 border border-slate-700 rounded-xl text-sm text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent transition"
            />
            {fieldErrors.email && (
              <p id="error-email" className="mt-1.5 text-xs text-rose-400">
                {fieldErrors.email}
              </p>
            )}
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label
              htmlFor="contact-phone"
              className="block text-xs font-semibold text-slate-200 mb-1.5"
            >
              Phone / WhatsApp Number{" "}
              <span className="text-slate-500 font-normal">(Optional)</span>
            </label>
            <input
              id="contact-phone"
              name="phone"
              type="tel"
              value={phone}
              onChange={(e) => {
                setPhone(e.target.value);
                clearFieldError("phone");
              }}
              aria-invalid={Boolean(fieldErrors.phone)}
              aria-describedby={fieldErrors.phone ? "error-phone" : undefined}
              placeholder="+94 7X XXX XXXX"
              className="w-full px-3.5 py-2.5 bg-slate-950/70 border border-slate-700 rounded-xl text-sm text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent transition"
            />
            {fieldErrors.phone && (
              <p id="error-phone" className="mt-1.5 text-xs text-rose-400">
                {fieldErrors.phone}
              </p>
            )}
          </div>

          <div>
            <label
              htmlFor="contact-service"
              className="block text-xs font-semibold text-slate-200 mb-1.5"
            >
              Service Category <span className="text-rose-400">*</span>
            </label>
            <select
              id="contact-service"
              name="serviceCategory"
              value={serviceCategory}
              onChange={(e) =>
                setServiceCategory(e.target.value as ServiceCategoryValue)
              }
              className="w-full px-3.5 py-2.5 bg-slate-950/70 border border-slate-700 rounded-xl text-sm text-white focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent transition"
            >
              {SERVICE_CATEGORIES.map((category) => (
                <option key={category.value} value={category.value}>
                  {category.label}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div>
          <label
            htmlFor="contact-subject"
            className="block text-xs font-semibold text-slate-200 mb-1.5"
          >
            Subject <span className="text-rose-400">*</span>
          </label>
          <input
            id="contact-subject"
            name="subject"
            type="text"
            required
            maxLength={255}
            value={subject}
            onChange={(e) => {
              setSubject(e.target.value);
              clearFieldError("subject");
            }}
            aria-invalid={Boolean(fieldErrors.subject)}
            aria-describedby={fieldErrors.subject ? "error-subject" : undefined}
            placeholder="e.g. Custom PETG enclosure for ESP32 sensor board"
            className="w-full px-3.5 py-2.5 bg-slate-950/70 border border-slate-700 rounded-xl text-sm text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent transition"
          />
          {fieldErrors.subject && (
            <p id="error-subject" className="mt-1.5 text-xs text-rose-400">
              {fieldErrors.subject}
            </p>
          )}
        </div>

        <div>
          <label
            htmlFor="contact-message"
            className="block text-xs font-semibold text-slate-200 mb-1.5"
          >
            Project Description / Message <span className="text-rose-400">*</span>
          </label>
          <textarea
            id="contact-message"
            name="message"
            required
            rows={5}
            value={message}
            onChange={(e) => {
              setMessage(e.target.value);
              clearFieldError("message");
            }}
            aria-invalid={Boolean(fieldErrors.message)}
            aria-describedby={fieldErrors.message ? "error-message" : undefined}
            placeholder="Share dimensions, material preference, quantity, circuit requirements, or delivery timeline..."
            className="w-full px-3.5 py-2.5 bg-slate-950/70 border border-slate-700 rounded-xl text-sm text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent transition resize-y"
          />
          {fieldErrors.message && (
            <p id="error-message" className="mt-1.5 text-xs text-rose-400">
              {fieldErrors.message}
            </p>
          )}
        </div>

        {/* File upload guidance matching existing backend capabilities */}
        <div className="p-3.5 rounded-xl bg-slate-950/70 border border-slate-800 text-xs text-slate-400 space-y-2">
          <div className="flex items-start space-x-2">
            <Info
              className="w-4 h-4 text-blue-400 shrink-0 mt-0.5"
              aria-hidden="true"
            />
            <p className="leading-relaxed">
              Need to upload CAD or PCB files right away? Use our dedicated upload tools or share files directly with our team:
            </p>
          </div>
          <div className="flex flex-wrap gap-2 pl-6">
            <Link
              href="/3d-printing"
              className="inline-flex items-center space-x-1.5 px-2.5 py-1 rounded-lg bg-blue-500/10 border border-blue-500/30 text-blue-300 hover:bg-blue-500/20 transition text-[11px] font-semibold"
            >
              <Layers className="w-3 h-3" aria-hidden="true" />
              <span>Upload .STL in 3D Slicer</span>
            </Link>
            <Link
              href="/pcb-printing"
              className="inline-flex items-center space-x-1.5 px-2.5 py-1 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 hover:bg-emerald-500/20 transition text-[11px] font-semibold"
            >
              <Cpu className="w-3 h-3" aria-hidden="true" />
              <span>Upload Gerber ZIP / .GBR</span>
            </Link>
            <a
              href={`${WHATSAPP_URL}?text=${encodeURIComponent(
                "Hi Vision Craft! I'd like to share project files for a quote."
              )}`}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center space-x-1.5 px-2.5 py-1 rounded-lg bg-slate-800 border border-slate-700 text-slate-200 hover:bg-slate-700 transition text-[11px] font-semibold"
            >
              <MessageSquare className="w-3 h-3 text-emerald-400" aria-hidden="true" />
              <span>Send Files via WhatsApp</span>
            </a>
            <a
              href={`mailto:${CONTACT_EMAIL}`}
              className="inline-flex items-center space-x-1.5 px-2.5 py-1 rounded-lg bg-slate-800 border border-slate-700 text-slate-200 hover:bg-slate-700 transition text-[11px] font-semibold"
            >
              <Mail className="w-3 h-3 text-blue-400" aria-hidden="true" />
              <span>Email Files</span>
            </a>
          </div>
        </div>

        <button
          type="submit"
          disabled={submitting}
          className="w-full sm:w-auto px-6 py-3 bg-blue-600 hover:bg-blue-500 text-white font-semibold text-xs sm:text-sm rounded-xl shadow-lg shadow-blue-600/20 transition flex items-center justify-center space-x-2 disabled:opacity-50 cursor-pointer"
        >
          {submitting ? (
            <>
              <span className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
              <span>Submitting Inquiry...</span>
            </>
          ) : (
            <>
              <Send className="w-4 h-4" aria-hidden="true" />
              <span>Submit Inquiry</span>
            </>
          )}
        </button>
      </form>
    </div>
  );
}
