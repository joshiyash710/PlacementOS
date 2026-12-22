import type { Metadata } from "next";
import { Red_Hat_Display, Red_Hat_Text } from "next/font/google";
import "./globals.css";

// Red Hat Display (headings) / Red Hat Text (body) — Constitution §8.
// next/font self-hosts these at build time and exposes CSS variables that
// styles/tokens.css references via --font-display / --font-text.
const display = Red_Hat_Display({
  subsets: ["latin"],
  variable: "--font-display",
  display: "swap",
});
const text = Red_Hat_Text({
  subsets: ["latin"],
  variable: "--font-text",
  display: "swap",
});

export const metadata: Metadata = {
  title: "PlacementOS",
  description: "Prove what you can really do.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className={`${display.variable} ${text.variable}`}>
      <body>{children}</body>
    </html>
  );
}
