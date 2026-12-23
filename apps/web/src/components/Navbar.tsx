"use client";

import Link from "next/link";
import { ArrowUpRight, Menu, Shield, X } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { useState } from "react";

export function BrandWordmark({ dark = false }: { dark?: boolean }) {
  return (
    <span className="inline-flex items-center gap-1.5 font-display text-base font-bold tracking-tight uppercase">
      <span className={dark ? "text-white" : "text-[#0B0B0D]"}>MY SNAP</span>
      <span className="inline-block h-2 w-2 bg-[#2F5BFF]" aria-hidden="true" />
    </span>
  );
}

export function Navbar() {
  const reduced = useReducedMotion();
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <motion.header
      initial={reduced ? undefined : { opacity: 0, y: -8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.35, ease: [0.16, 1, 0.3, 1] }}
      className="fixed top-0 inset-x-0 z-50 border-b border-[#18181B] bg-white/95 backdrop-blur-sm text-[#0B0B0D]"
    >
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-8">
        <Link href="/" className="flex items-center cursor-pointer">
          <BrandWordmark />
        </Link>

        <nav className="hidden md:flex items-center gap-8 text-[11px] font-mono font-semibold uppercase tracking-[0.14em] text-[#52525B]">
          <Link href="/events" className="hover:text-[#0B0B0D] transition-colors">
            Events
          </Link>
          <a href="/#how-it-works" className="hover:text-[#0B0B0D] transition-colors">
            How It Works
          </a>
          <a href="/#showcase" className="hover:text-[#0B0B0D] transition-colors">
            Showcase
          </a>
          <Link
            href="/admin"
            className="inline-flex items-center gap-1.5 hover:text-[#2F5BFF] transition-colors"
          >
            <Shield className="h-3.5 w-3.5 text-[#2F5BFF]" />
            Admin
          </Link>
        </nav>

        <div className="flex items-center gap-2.5">
          <Link
            href="/find"
            className="inline-flex items-center gap-1.5 rounded-full bg-[#2F5BFF] px-5 py-2 text-[11px] font-mono font-semibold uppercase tracking-wider text-white transition-colors hover:bg-[#1D46E8] cursor-pointer"
          >
            Find My Photos
            <ArrowUpRight className="h-3.5 w-3.5" />
          </Link>

          <button
            type="button"
            onClick={() => setMobileOpen((v) => !v)}
            aria-label="Toggle navigation menu"
            className="md:hidden inline-flex h-9 w-9 items-center justify-center border border-[#18181B] text-[#0B0B0D] cursor-pointer"
          >
            {mobileOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
        </div>
      </div>

      {mobileOpen && (
        <div className="md:hidden border-t border-[#18181B] bg-white px-4 py-4 space-y-3 text-xs font-mono uppercase tracking-wider">
          <Link
            href="/events"
            onClick={() => setMobileOpen(false)}
            className="block py-1.5 text-[#0B0B0D] hover:text-[#2F5BFF]"
          >
            Events Directory
          </Link>
          <a
            href="/#how-it-works"
            onClick={() => setMobileOpen(false)}
            className="block py-1.5 text-[#52525B]"
          >
            How It Works
          </a>
          <Link
            href="/admin"
            onClick={() => setMobileOpen(false)}
            className="flex items-center gap-1.5 py-1.5 text-[#0B0B0D] hover:text-[#2F5BFF]"
          >
            <Shield className="h-3.5 w-3.5 text-[#2F5BFF]" />
            Admin Studio
          </Link>
        </div>
      )}
    </motion.header>
  );
}
