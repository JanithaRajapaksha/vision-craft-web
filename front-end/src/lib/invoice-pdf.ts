import html2canvas from "html2canvas";
import { jsPDF } from "jspdf";
import { buildWhatsAppUrl } from "@/lib/whatsapp";

/**
 * Generates an A4 portrait PDF Blob directly from the rendered invoice DOM element.
 */
export async function generateInvoicePdfBlob(element: HTMLElement): Promise<Blob> {
  const canvas = await html2canvas(element, {
    scale: 2,
    useCORS: true,
    backgroundColor: "#ffffff",
    logging: false,
  });

  const imgData = canvas.toDataURL("image/png");
  const pdf = new jsPDF({
    orientation: "portrait",
    unit: "mm",
    format: "a4",
  });

  const pageWidth = pdf.internal.pageSize.getWidth(); // 210mm
  const pageHeight = pdf.internal.pageSize.getHeight(); // 297mm
  const imgProps = pdf.getImageProperties(imgData);

  // Fit inside A4 with small outer margin (5mm) while preserving aspect ratio
  const margin = 5;
  const maxWidth = pageWidth - margin * 2;
  const maxHeight = pageHeight - margin * 2;

  let renderWidth = maxWidth;
  let renderHeight = (imgProps.height * renderWidth) / imgProps.width;

  if (renderHeight > maxHeight) {
    renderHeight = maxHeight;
    renderWidth = (imgProps.width * renderHeight) / imgProps.height;
  }

  const x = (pageWidth - renderWidth) / 2;
  const y = margin;

  pdf.addImage(imgData, "PNG", x, y, renderWidth, renderHeight, undefined, "FAST");
  return pdf.output("blob");
}

/**
 * Downloads an invoice PDF Blob with a clean filename.
 */
export function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/**
 * Shares the A4 PDF + message via native Web Share API (works with WhatsApp on mobile/supported browsers).
 * Falls back to downloading the PDF and opening WhatsApp Web/App with the pre-filled message.
 */
export async function sendInvoiceToWhatsApp(options: {
  element: HTMLElement;
  invoiceNumber: string;
  message: string;
  phone?: string | null;
  documentTitle?: string;
}): Promise<"shared" | "fallback"> {
  const { element, invoiceNumber, message, phone, documentTitle = "Invoice" } = options;
  const filename = `${invoiceNumber}.pdf`;
  const pdfBlob = await generateInvoicePdfBlob(element);
  const pdfFile = new File([pdfBlob], filename, { type: "application/pdf" });

  // Try native file sharing (attaches the actual PDF to WhatsApp on supported devices)
  if (
    typeof navigator !== "undefined" &&
    typeof navigator.share === "function" &&
    typeof navigator.canShare === "function" &&
    navigator.canShare({ files: [pdfFile] })
  ) {
    try {
      await navigator.share({
        title: `VisionCraft ${documentTitle} ${invoiceNumber}`,
        text: message,
        files: [pdfFile],
      });
      return "shared";
    } catch (err: any) {
      // User cancelled share sheet — don't trigger fallback download/popup
      if (err && err.name === "AbortError") {
        return "shared";
      }
      // Otherwise fall through to download + wa.me
    }
  }

  // Fallback: download the A4 PDF and open WhatsApp chat with the summary message
  downloadBlob(pdfBlob, filename);
  const waUrl = buildWhatsAppUrl(message, phone);
  window.open(waUrl, "_blank", "noopener,noreferrer");
  return "fallback";
}
