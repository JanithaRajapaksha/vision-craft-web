"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, DatabaseBackup, Download, Loader2, Trash2, X } from "lucide-react";
import { getStoredToken } from "@/lib/auth";

export interface TransactionBackupItem {
  filename: string;
  size_bytes: number;
  created_at: string;
}

interface ResetTransactionsModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess: (message: string) => Promise<void> | void;
  onError: (message: string) => void;
  onUnauthorized: () => void;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function ResetTransactionsModal({
  isOpen,
  onClose,
  onSuccess,
  onError,
  onUnauthorized,
}: ResetTransactionsModalProps) {
  const [confirmText, setConfirmText] = useState("");
  const [resetOrderPayments, setResetOrderPayments] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [modalError, setModalError] = useState<string | null>(null);
  const [backups, setBackups] = useState<TransactionBackupItem[]>([]);
  const [loadingBackups, setLoadingBackups] = useState(false);
  const [downloadingFile, setDownloadingFile] = useState<string | null>(null);

  const loadBackups = async () => {
    const token = getStoredToken();
    if (!token) {
      onUnauthorized();
      return;
    }
    setLoadingBackups(true);
    try {
      const res = await fetch("/api/v1/accounting/transactions/backups", {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.status === 401) {
        onUnauthorized();
        return;
      }
      if (res.ok) {
        const data: TransactionBackupItem[] = await res.json();
        setBackups(data);
      }
    } catch {
      // Non-blocking: backup list is informational
    } finally {
      setLoadingBackups(false);
    }
  };

  useEffect(() => {
    if (isOpen) {
      setConfirmText("");
      setResetOrderPayments(true);
      setModalError(null);
      loadBackups();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen]);

  if (!isOpen) return null;

  const isConfirmed = confirmText.trim().toUpperCase() === "RESET";

  const handleDownload = async (filename: string) => {
    const token = getStoredToken();
    if (!token) {
      onUnauthorized();
      return;
    }
    setDownloadingFile(filename);
    try {
      const res = await fetch(`/api/v1/accounting/transactions/backups/${encodeURIComponent(filename)}`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.status === 401) {
        onUnauthorized();
        return;
      }
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to download backup.");
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err: any) {
      setModalError(err?.message || "Failed to download backup.");
    } finally {
      setDownloadingFile(null);
    }
  };

  const handleReset = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!isConfirmed || submitting) return;

    const token = getStoredToken();
    if (!token) {
      onUnauthorized();
      return;
    }

    setSubmitting(true);
    setModalError(null);
    try {
      const res = await fetch("/api/v1/accounting/transactions/reset", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          confirmation: confirmText.trim().toUpperCase(),
          reset_order_payments: resetOrderPayments,
        }),
      });
      if (res.status === 401) {
        onUnauthorized();
        return;
      }
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || "Could not back up and reset transactions.");
      }
      await loadBackups();
      onClose();
      await onSuccess(
        data.message || `Backup saved (${data.backup_filename}) and all transactions reset.`
      );
    } catch (err: any) {
      const msg = err?.message || "Backup & reset failed.";
      setModalError(msg);
      onError(msg);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-sm z-50 flex items-end sm:items-center justify-center p-0 sm:p-4">
      <div className="bg-white rounded-t-2xl sm:rounded-xl max-w-lg w-full shadow-2xl border border-slate-200 overflow-hidden max-h-[92vh] flex flex-col">
        <div className="p-4 border-b border-slate-200 flex items-center justify-between bg-rose-50/70">
          <div className="flex items-center space-x-2 text-rose-800">
            <AlertTriangle className="w-5 h-5 shrink-0" />
            <h3 className="font-bold text-sm">Backup &amp; Reset All Transactions</h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={submitting}
            className="text-slate-400 hover:text-slate-700 p-1 cursor-pointer disabled:opacity-50"
            aria-label="Close"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <form onSubmit={handleReset} className="p-4 sm:p-5 space-y-4 overflow-y-auto text-xs">
          <div className="rounded-lg bg-amber-50 border border-amber-200 p-3 text-amber-900 space-y-1.5">
            <p className="font-bold flex items-center gap-1.5">
              <DatabaseBackup className="w-4 h-4 shrink-0" />
              <span>What will happen:</span>
            </p>
            <ol className="list-decimal list-inside space-y-1 text-[11px] leading-relaxed">
              <li>A compressed backup of all transaction records &amp; account balances is saved and verified first.</li>
              <li>If the backup fails, nothing is deleted.</li>
              <li>All journal entries, shared events, expenses, settlements, profit runs, and payment receipts are cleared.</li>
              <li>All account balances are reset to 0.00 LKR. Users, founders, accounts, and settings stay intact.</li>
            </ol>
          </div>

          <label className="flex items-start gap-2.5 p-3 rounded-lg border border-slate-200 bg-slate-50 cursor-pointer">
            <input
              type="checkbox"
              checked={resetOrderPayments}
              onChange={(e) => setResetOrderPayments(e.target.checked)}
              className="mt-0.5 rounded border-slate-300 text-rose-600 focus:ring-rose-500"
            />
            <div>
              <span className="font-semibold text-slate-800 block">
                Also reset order payment statuses to UNPAID
              </span>
              <span className="text-[11px] text-slate-500">
                Recommended when clearing customer payment receipts so orders match the clean ledger. Orders and invoices themselves are kept.
              </span>
            </div>
          </label>

          <div>
            <label className="block font-semibold text-slate-700 mb-1.5">
              Type <span className="font-mono font-bold text-rose-700">RESET</span> to confirm
            </label>
            <input
              type="text"
              autoComplete="off"
              placeholder="RESET"
              value={confirmText}
              onChange={(e) => setConfirmText(e.target.value)}
              disabled={submitting}
              className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm font-mono focus:outline-none focus:ring-2 focus:ring-rose-500 disabled:bg-slate-100"
            />
          </div>

          {modalError && (
            <div className="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-700 text-[11px]">
              {modalError}
            </div>
          )}

          {/* Recent backups list */}
          <div className="border-t border-slate-200 pt-3">
            <div className="flex items-center justify-between mb-2">
              <span className="font-bold text-slate-600 uppercase tracking-wider text-[10px]">
                Saved Backups
              </span>
              {loadingBackups && <Loader2 className="w-3.5 h-3.5 animate-spin text-slate-400" />}
            </div>
            {backups.length === 0 ? (
              <p className="text-[11px] text-slate-400">No transaction backups saved yet.</p>
            ) : (
              <div className="space-y-1.5 max-h-36 overflow-y-auto">
                {backups.map((b) => (
                  <div
                    key={b.filename}
                    className="flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-lg bg-slate-50 border border-slate-200"
                  >
                    <div className="min-w-0">
                      <p className="font-mono text-[10px] font-semibold text-slate-800 truncate">
                        {b.filename}
                      </p>
                      <p className="text-[10px] text-slate-500">
                        {formatBytes(b.size_bytes)} &middot;{" "}
                        {new Date(b.created_at).toLocaleString()}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleDownload(b.filename)}
                      disabled={downloadingFile === b.filename}
                      className="inline-flex items-center gap-1 px-2 py-1 rounded-md border border-slate-300 bg-white hover:bg-slate-100 text-[10px] font-semibold text-slate-700 shrink-0 cursor-pointer disabled:opacity-50"
                    >
                      {downloadingFile === b.filename ? (
                        <Loader2 className="w-3 h-3 animate-spin" />
                      ) : (
                        <Download className="w-3 h-3" />
                      )}
                      <span>Download</span>
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="pt-2 flex items-center justify-end gap-2">
            <button
              type="button"
              onClick={onClose}
              disabled={submitting}
              className="px-4 py-2 border border-slate-300 rounded-lg text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer disabled:opacity-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={!isConfirmed || submitting}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-rose-600 hover:bg-rose-500 text-white text-xs font-bold disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
            >
              {submitting ? (
                <>
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  <span>Backing up &amp; resetting...</span>
                </>
              ) : (
                <>
                  <Trash2 className="w-3.5 h-3.5" />
                  <span>Backup &amp; Reset</span>
                </>
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
