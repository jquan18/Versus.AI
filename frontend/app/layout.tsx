import type { Metadata } from "next";
import { Space_Grotesk, JetBrains_Mono } from "next/font/google";
import "./globals.css";

const spaceGrotesk = Space_Grotesk({
  subsets: ["latin"],
  display: "swap",
  variable: "--font-space-grotesk",
  weight: ["300", "400", "500", "600", "700"],
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  display: "swap",
  variable: "--font-jetbrains-mono",
  weight: ["400", "700"],
});

export const metadata: Metadata = {
  title: "Versus.AI | Autonomous Mission Control",
  description:
    "Deploy AI persona swarms that experience your product like real users — detecting UX friction, testing signup flows against competitors, and telling you exactly why users quit.",
  openGraph: {
    title: "Versus.AI | Autonomous Mission Control",
    description:
      "Deploy AI persona swarms to stress-test mobile signup flows against competitors in real-time.",
    type: "website",
  },
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html
      lang="en"
      className={`${spaceGrotesk.variable} ${jetbrainsMono.variable} dark antialiased`}
    >
      <head>
        <link
          href="https://fonts.googleapis.com/icon?family=Material+Icons"
          rel="stylesheet"
        />
        <link
          href="https://fonts.googleapis.com/css2?family=Material+Symbols+Outlined:wght,FILL@100..700,0..1&display=swap"
          rel="stylesheet"
        />
      </head>
      <body className="font-display bg-background text-text-primary">
        {children}
        {/* Global scanline overlay (MASTER_DESIGN.md §8.2) */}
        <div className="fixed inset-0 pointer-events-none scanlines z-50 opacity-[0.07]" />
      </body>
    </html>
  );
}
