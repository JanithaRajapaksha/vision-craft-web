import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "VisionCraft – 3D Printing & CNC PCB Fabrication",
  description: "VisionCraft Centralized Operating System for FDM 3D Printing, CNC PCB Fabrication, and Engineering Services",
  icons: {
    icon: "/logo.jpg",
    shortcut: "/logo.jpg",
    apple: "/logo.jpg",
  },
};

export default function RootLayout({
  children,
}: ReadurlencodedProps<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-slate-50 antialiased font-sans text-slate-900">
        {children}
      </body>
    </html>
  );
}

type ReadurlencodedProps<T> = T;

