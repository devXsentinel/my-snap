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
    <html lang="en">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link
          rel="stylesheet"
          href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600;700&family=Space+Grotesk:wght@500;600;700&display=swap"
        />
      </head>
      <body className="font-sans antialiased bg-white text-[#0B0B0D] selection:bg-[#2F5BFF] selection:text-white">
        {children}
      </body>
    </html>
  );
}
