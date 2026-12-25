import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: {
    default: "Decision Layer — Financial Intelligence & Decision Operations",
    template: "%s — Decision Layer",
  },
  description:
    "Enterprise financial intelligence and decision-support platform. AI investigates and recommends. Code calculates. People approve.",
  applicationName: "Decision Layer",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
