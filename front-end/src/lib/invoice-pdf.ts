import html2canvas from "html2canvas";
import { jsPDF } from "jspdf";
import { buildWhatsAppUrl } from "@/lib/whatsapp";

/**
 * Generates an A4 portrait PDF Blob directly from the rendered invoice/quote DOM element.
 * Always captures at full A4 desktop width (210mm / ~794px at 96dpi) so mobile or narrow
 * viewports never collapse the document into a narrow label strip.
 */
export async function generateInvoicePdfBlob(element: HTMLElement): Promise<Blob> {
  // Exact A4 width in CSS px at 96dpi (210mm / 25.4 * 96 ≈ 793.7px)
  const A4_WIDTH_PX = 794;
  const A4_HEIGHT_PX = 1123;

  const canvas = await html2canvas(element, {
    scale: 2,
    useCORS: true,
    backgroundColor: "#ffffff",
    logging: false,
    width: A4_WIDTH_PX,
    windowWidth: 1024,
    windowHeight: A4_HEIGHT_PX + 100,
    onclone: (_clonedDoc, clonedElement) => {
      // Ensure the cloned sheet renders at true A4 portrait dimensions
      clonedElement.style.width = `${A4_WIDTH_PX}px`;
      clonedElement.style.minWidth = `${A4_WIDTH_PX}px`;
      clonedElement.style.maxWidth = `${A4_WIDTH_PX}px`;
      clonedElement.style.minHeight = `${A4_HEIGHT_PX}px`;
      clonedElement.style.margin = "0";
      clonedElement.style.boxShadow = "none";
      clonedElement.style.boxSizing = "border-box";

      // Prevent clipped, fixed, centered, or narrow ancestors in the cloned DOM from constraining/shifting the sheet
      let parent = clonedElement.parentElement;
      while (parent && parent.tagName !== "HTML") {
        parent.style.overflow = "visible";
        parent.style.maxWidth = "none";
        parent.style.maxHeight = "none";
        parent.style.width = "auto";
        parent.style.height = "auto";
        parent.style.padding = "0";
        parent.style.margin = "0";
        parent.style.transform = "none";
        parent.style.display = "block";
        parent.style.position = "static";
        parent = parent.parentElement;
      }
    },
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
 * Shares ONLY an already-generated PDF Blob via native Web Share API synchronously
 * within the user's tap gesture. Falls back to downloading the PDF (no extra tab opened).
 */
export async function sharePdfFileOnly(options: {
  pdfBlob: Blob;
  filename: string;
  title: string;
}): Promise<"shared" | "downloaded"> {
  const { pdfBlob, filename, title } = options;
  const pdfFile = new File([pdfBlob], filename, { type: "application/pdf" });

  if (
    typeof navigator !== "undefined" &&
    typeof navigator.share === "function" &&
    typeof navigator.canShare === "function" &&
    navigator.canShare({ files: [pdfFile] })
  ) {
    try {
      await navigator.share({
        title,
        files: [pdfFile],
      });
      return "shared";
    } catch (err: any) {
      if (err && err.name === "AbortError") {
        return "shared";
      }
    }
  }

  downloadBlob(pdfBlob, filename);
  return "downloaded";
}

/**
 * Shares an ALREADY-GENERATED PDF Blob via native Web Share API synchronously
 * within the user's tap gesture (prevents NotAllowedError on iOS Safari & Android Chrome).
 */
export async function sharePdfBlobToWhatsApp(options: {
  pdfBlob: Blob;
  filename: string;
  title: string;
  message: string;
  phone?: string | null;
}): Promise<"shared" | "fallback"> {
  const { pdfBlob, filename, title, message, phone } = options;
  const pdfFile = new File([pdfBlob], filename, { type: "application/pdf" });

  if (
    typeof navigator !== "undefined" &&
    typeof navigator.share === "function" &&
    typeof navigator.canShare === "function" &&
    navigator.canShare({ files: [pdfFile] })
  ) {
    try {
      await navigator.share({
        title,
        text: message,
        files: [pdfFile],
      });
      return "shared";
    } catch (err: any) {
      if (err && err.name === "AbortError") {
        return "shared";
      }
      // Fall through to download + wa.me
    }
  }

  downloadBlob(pdfBlob, filename);
  const waUrl = buildWhatsAppUrl(message, phone);
  window.open(waUrl, "_blank", "noopener,noreferrer");
  return "fallback";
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
  return sharePdfBlobToWhatsApp({
    pdfBlob,
    filename,
    title: `Vision Craft ${documentTitle} ${invoiceNumber}`,
    message,
    phone,
  });
}
