"use client";

import { useEffect, useState } from "react";
import { getStoredToken } from "@/lib/auth";
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  FileText,
  Mail,
  RefreshCw,
  Send,
  X,
} from "lucide-react";

export interface EmailLogItem {
  id: string;
  email_type: string;
  quotation_id?: string | null;
  invoice_id?: string | null;
  document_number: string;
  recipient_email: string;
  subject: string;
  status: string;
  error_message?: string | null;
  sent_by_name?: string | null;
  created_at: string;
}

interface EmailStatusInfo {
  configured: boolean;
  host: string;
  port: number;
  from_name: string;
  has_username: boolean;
}

interface SendEmailModalProps {
  open: boolean;
  documentType: "quotation" | "invoice";
  documentId: string;
  documentNumber: string;
  customerName: string;
  defaultEmail?: string | null;
  pdfBlob: Blob | null;
  pdfGenerating: boolean;
  onClose: () => void;
  onSent?: (log: EmailLogItem) => void;
}

const SIMPLE_EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function SendEmailModal({
  open,
  documentType,
  documentId,
  documentNumber,
  customerName,
  defaultEmail,
  pdfBlob,
  pdfGenerating,
  onClose,
  onSent,
}: SendEmailModalProps) {
  const [recipientEmail, setRecipientEmail] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [sending, setSending] = useState(false);
  const [logs, setLogs] = useState<EmailLogItem[]>([]);
  const [loadingLogs, setLoadingLogs] = useState(false);
  const [smtpStatus, setSmtpStatus] = useState<EmailStatusInfo | null>(null);
  const [feedback, setFeedback] = useState<{
    type: "success" | "error";
    message: string;
  } | null>(null);

  const segment = documentType === "quotation" ? "quotations" : "invoices";
  const docLabel = documentType === "quotation" ? "Quotation" : "Invoice";
  const filename = `${documentNumber}.pdf`;
  const subjectPreview = `Vision Craft | ${docLabel} #${documentNumber} (Do Not Reply)`;

  const fetchLogsAndStatus = async () => {
    const token = getStoredToken();
    if (!token) return;
    setLoadingLogs(true);
    try {
      const headers = { Authorization: `Bearer ${token}` };
      const [logsRes, statusRes] = await Promise.all([
        fetch(`/api/v1/commercial/${segment}/${documentId}/email-logs`, {
          headers,
        }),
        fetch("/api/v1/commercial/email-status", { headers }),
      ]);
      if (logsRes.ok) {
        const data = await logsRes.json();
        setLogs(Array.isArray(data) ? data : []);
      }
      if (statusRes.ok) {
        const statusData = await statusRes.json();
        setSmtpStatus(statusData);
      }
    } catch {
      // Non-blocking: UI still shows send form
    } finally {
      setLoadingLogs(false);
    }
  };

  useEffect(() => {
    if (!open) return;
    setRecipientEmail((defaultEmail || "").trim());
    setConfirmed(false);
    setFeedback(null);
    fetchLogsAndStatus();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, documentId, documentType, defaultEmail]);

  if (!open) return null;

  const hasPreviousSent = logs.some((l) => l.status === "SENT");
  const lastLog = logs[0] || null;
  const trimmedEmail = recipientEmail.trim();
  const isEmailValid = SIMPLE_EMAIL_RE.test(trimmedEmail);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (sending) return;
    setFeedback(null);

    if (!isEmailValid) {
      setFeedback({
        type: "error",
        message: "Please enter a valid recipient email address.",
      });
      return;
    }

    if (!pdfBlob) {
      setFeedback({
        type: "error",
        message: "PDF attachment is still preparing. Please wait a moment and try again.",
      });
      return;
    }

    if (!confirmed) {
      setFeedback({
        type: "error",
        message: "Please confirm the recipient email address and attachment before sending.",
      });
      return;
    }

    const token = getStoredToken();
    if (!token) {
      setFeedback({
        type: "error",
        message: "Your session has expired. Please sign in again.",
      });
      return;
    }

    setSending(true);
    try {
      const formData = new FormData();
      formData.append("recipient_email", trimmedEmail);
      formData.append("force_resend", hasPreviousSent ? "true" : "false");
      formData.append("pdf_file", pdfBlob, filename);

      const res = await fetch(
        `/api/v1/commercial/${segment}/${documentId}/send-email`,
        {
          method: "POST",
          headers: { Authorization: `Bearer ${token}` },
          body: formData,
        }
      );

      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || "Failed to send email. Please try again.");
      }

      setFeedback({
        type: "success",
        message: data.message || `${docLabel} sent to ${trimmedEmail}.`,
      });
      setConfirmed(false);
      if (data.log) {
        setLogs((prev) => [data.log, ...prev]);
        onSent?.(data.log);
      } else {
        await fetchLogsAndStatus();
      }
    } catch (err: any) {
      setFeedback({
        type: "error",
        message: err?.message || "Email delivery failed. Please check SMTP settings.",
      });
      await fetchLogsAndStatus();
    } finally {
      setSending(false);
    }
  };

  const buttonLabel = sending
    ? "Sending Email..."
    : hasPreviousSent
      ? "Resend Email"
      : `Send ${docLabel}`;

  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center bg-slate-900/75 backdrop-blur-sm p-4 animate-in fade-in">
      <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 w-full max-w-lg overflow-hidden flex flex-col max-h-[90vh]">
        {/* Header */}
        <div className="bg-slate-900 px-5 py-4 text-white flex items-center justify-between shrink-0">
          <div className="flex items-center space-x-2">
            <Mail className="w-4 h-4 text-blue-400" />
            <h3 className="text-sm font-bold">
              {hasPreviousSent ? `Resend ${docLabel} Email` : `Send ${docLabel} via Email`}
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={sending}
            className="text-slate-400 hover:text-white cursor-pointer disabled:opacity-50"
            aria-label="Close send email dialog"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-5 space-y-4 overflow-y-auto text-xs">
          {/* Document Summary */}
          <div className="bg-slate-50 border border-slate-200 rounded-xl p-3 space-y-1.5">
            <div className="flex justify-between">
              <span className="text-slate-500">Document</span>
              <span className="font-mono font-bold text-slate-900">{documentNumber}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Customer</span>
              <span className="font-semibold text-slate-900">{customerName}</span>
            </div>
            <div className="flex justify-between gap-2">
              <span className="text-slate-500 shrink-0">Subject</span>
              <span className="font-medium text-slate-800 truncate">{subjectPreview}</span>
            </div>
            <div className="flex justify-between items-center pt-1 border-t border-slate-200">
              <span className="text-slate-500 flex items-center space-x-1">
                <FileText className="w-3.5 h-3.5" />
                <span>Attachment</span>
              </span>
              {pdfBlob ? (
                <span className="font-mono text-emerald-700 font-semibold">
                  {filename} ({Math.max(1, Math.round(pdfBlob.size / 1024))} KB)
                </span>
              ) : (
                <span className="text-amber-700 font-semibold">
                  {pdfGenerating ? "Preparing PDF..." : "PDF unavailable"}
                </span>
              )}
            </div>
          </div>

          {/* SMTP Not Configured Warning */}
          {smtpStatus && !smtpStatus.configured && (
            <div className="p-3 bg-amber-50 border border-amber-200 rounded-xl text-amber-900 flex items-start space-x-2">
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-amber-600" />
              <span>
                Gmail SMTP is not configured on the server yet. Set{" "}
                <code className="font-mono text-[11px]">SMTP_USERNAME</code> and{" "}
                <code className="font-mono text-[11px]">SMTP_PASSWORD</code> in the
                server environment before sending.
              </span>
            </div>
          )}

          {/* Previous Send Warning */}
          {hasPreviousSent && lastLog && (
            <div className="p-3 bg-amber-50 border border-amber-200 rounded-xl text-amber-900 flex items-start space-x-2">
              <RefreshCw className="w-4 h-4 shrink-0 mt-0.5 text-amber-600" />
              <span>
                This {docLabel.toLowerCase()} was already sent previously. Only resend if
                the customer needs another copy or you updated the recipient email.
              </span>
            </div>
          )}

          {/* Recipient Email */}
          <div>
            <label
              htmlFor="send-email-recipient"
              className="block text-[11px] font-bold text-slate-700 mb-1"
            >
              Recipient Email Address *
            </label>
            <input
              id="send-email-recipient"
              type="email"
              required
              value={recipientEmail}
              onChange={(e) => {
                setRecipientEmail(e.target.value);
                setConfirmed(false);
              }}
              placeholder="customer@example.com"
              className="w-full px-3 py-2 border border-slate-300 rounded-lg text-xs text-slate-900 focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none"
            />
            {recipientEmail.length > 0 && !isEmailValid && (
              <p className="text-[11px] text-rose-600 mt-1">
                Please enter a valid email address.
              </p>
            )}
          </div>

          {/* Explicit Confirmation Checkbox */}
          <label className="flex items-start space-x-2.5 p-3 bg-blue-50/70 border border-blue-200 rounded-xl cursor-pointer">
            <input
              type="checkbox"
              checked={confirmed}
              onChange={(e) => setConfirmed(e.target.checked)}
              className="mt-0.5 rounded border-slate-300 text-blue-600 focus:ring-blue-500"
            />
            <span className="text-[11px] text-blue-950 leading-snug">
              I confirm that the recipient email address and attached{" "}
              <strong>{docLabel.toLowerCase()} PDF</strong> are correct and approve
              sending via Gmail SMTP.
            </span>
          </label>

          {/* Feedback Banner */}
          {feedback && (
            <div
              className={`p-3 rounded-xl border flex items-start space-x-2 ${
                feedback.type === "success"
                  ? "bg-emerald-50 border-emerald-200 text-emerald-900"
                  : "bg-rose-50 border-rose-200 text-rose-900"
              }`}
            >
              {feedback.type === "success" ? (
                <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5 text-emerald-600" />
              ) : (
                <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-rose-600" />
              )}
              <span>{feedback.message}</span>
            </div>
          )}

          {/* Email History */}
          <div className="border-t border-slate-200 pt-3">
            <div className="flex items-center justify-between mb-2">
              <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500 flex items-center space-x-1">
                <Clock className="w-3.5 h-3.5" />
                <span>Email History</span>
              </span>
              {loadingLogs && (
                <span className="text-[10px] text-slate-400">Loading...</span>
              )}
            </div>

            {logs.length === 0 ? (
              <p className="text-[11px] text-slate-400 italic">
                No emails have been sent for this {docLabel.toLowerCase()} yet.
              </p>
            ) : (
              <div className="space-y-2 max-h-36 overflow-y-auto pr-1">
                {logs.map((entry) => (
                  <div
                    key={entry.id}
                    className="p-2.5 rounded-lg border border-slate-200 bg-slate-50 text-[11px]"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-slate-800 truncate">
                        {entry.recipient_email}
                      </span>
                      <span
                        className={`px-1.5 py-0.5 rounded font-bold text-[10px] shrink-0 ${
                          entry.status === "SENT"
                            ? "bg-emerald-100 text-emerald-800"
                            : "bg-rose-100 text-rose-800"
                        }`}
                      >
                        {entry.status}
                      </span>
                    </div>
                    <div className="text-[10px] text-slate-500 mt-0.5 flex justify-between gap-2">
                      <span>{new Date(entry.created_at).toLocaleString()}</span>
                      {entry.sent_by_name && <span>By {entry.sent_by_name}</span>}
                    </div>
                    {entry.error_message && (
                      <p className="text-[10px] text-rose-700 mt-1">
                        {entry.error_message}
                      </p>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Actions */}
          <div className="flex justify-end gap-2 pt-2 border-t border-slate-200">
            <button
              type="button"
              onClick={onClose}
              disabled={sending}
              className="px-4 py-2 border border-slate-300 text-slate-700 hover:bg-slate-100 rounded-lg text-xs font-bold cursor-pointer disabled:opacity-50"
            >
              Close
            </button>
            <button
              type="submit"
              disabled={sending || !confirmed || !isEmailValid || !pdfBlob}
              className="px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white rounded-lg text-xs font-bold transition flex items-center space-x-1.5 cursor-pointer disabled:opacity-50"
            >
              <Send className="w-3.5 h-3.5" />
              <span>{buttonLabel}</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
