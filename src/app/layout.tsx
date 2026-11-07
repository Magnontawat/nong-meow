import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Next CRUD Template",
  description: "Next.js + TypeScript + Tailwind CRUD starter",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-gray-50 text-gray-900 antialiased">
        <main className="mx-auto max-w-3xl px-4 py-10">{children}</main>
      </body>
    </html>
  );
}
