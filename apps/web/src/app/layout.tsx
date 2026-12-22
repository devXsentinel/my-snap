import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "MY SNAP — Every Moment. Found.",
  description:
    "Discover every event photograph you appear in with a single selfie. Private, fast, local-first AI face discovery.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body className="font-sans antialiased bg-[#090a0f] text-[#fafafa] selection:bg-indigo-500/30 selection:text-white">
        {children}
      </body>
    </html>
  );
}
