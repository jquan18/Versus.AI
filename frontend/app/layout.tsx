import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Versus.AI | Autonomous Mystery Shopper",
  description:
    "AI-powered persona swarms that experience your product like real users — detecting UX friction, testing signup flows against competitors, and telling you exactly why users quit.",
  openGraph: {
    title: "Versus.AI | Autonomous Mystery Shopper",
    description:
      "Deploy AI persona swarms to test mobile signup flows against competitors in real-time.",
    type: "website",
  },
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className="dark">
      <body className={`${inter.variable} font-sans antialiased`}>
        {children}
      </body>
    </html>
  );
}
