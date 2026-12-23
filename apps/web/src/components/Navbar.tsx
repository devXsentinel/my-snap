"use client";

import Link from "next/link";
import { ArrowUpRight, Menu, Shield, X } from "lucide-react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useState } from "react";

export function BrandWordmark({ dark = false }: { dark?: boolean }) {
  return (
    <span className="inline-flex items-center gap-1.5 font-display text-base font-bold tracking-tight uppercase">
      <span className={dark ? "text-white" : "text-[#0B0B0D]"}>MY SNAP</span>
      <motion.span
        initial={{ scale: 0.8 }}
        animate={{ scale: 1 }}
        transition={{ type: "spring", stiffness: 450, damping: 28 }}
        className="inline-block h-2 w-2 bg-[#2F5BFF]"
        aria-hidden="true"
      />
    </span>
  );
}

export function Navbar() {
  const reduced = useReducedMotion();
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <motion.header
      initial={reduced ? undefined : { opacity: 0, y: -10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.35, ease: [0.16, 1, 0.3, 1] }}
      className="fixed top-0 inset-x-0 z-50 border-b border-[#18181B] bg-white/95 backdrop-blur-md text-[#0B0B0D]"
    >
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-8">
        <Link href="/" className="flex items-center min-h-[44px] cursor-pointer">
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

        <div className="flex items-center gap-2">
          <motion.div whileHover={reduced ? undefined : { scale: 1.02 }} whileTap={reduced ? undefined : { scale: 0.97 }}>
            <Link
              href="/find"
              className="inline-flex items-center gap-1.5 rounded-full bg-[#2F5BFF] px-4 sm:px-5 py-2.5 text-[11px] font-mono font-semibold uppercase tracking-wider text-white transition-colors hover:bg-[#1D46E8] cursor-pointer min-h-[40px]"
            >
              <span>Find My Photos</span>
              <ArrowUpRight className="h-3.5 w-3.5" />
            </Link>
          </motion.div>

          <button
            type="button"
            onClick={() => setMobileOpen((v) => !v)}
            aria-label="Toggle navigation menu"
            aria-expanded={mobileOpen}
            className="md:hidden inline-flex h-10 w-10 items-center justify-center border border-[#18181B] text-[#0B0B0D] active:bg-[#F4F5F7] cursor-pointer"
          >
            {mobileOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
        </div>
      </div>

      <AnimatePresence>
        {mobileOpen && (
          <motion.div
            initial={reduced ? { opacity: 1 } : { opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: "auto" }}
            exit={reduced ? { opacity: 0 } : { opacity: 0, height: 0 }}
            transition={{ duration: 0.22, ease: [0.16, 1, 0.3, 1] }}
            className="md:hidden overflow-hidden border-t border-[#18181B] bg-white"
          >
            <div className="px-4 py-3 divide-y divide-[#E4E4E7] text-xs font-mono uppercase tracking-wider">
              <Link
                href="/events"
                onClick={() => setMobileOpen(false)}
                className="flex items-center justify-between min-h-[44px] text-[#0B0B0D] active:text-[#2F5BFF]"
              >
                <span>Events Directory</span>
                <ArrowUpRight className="h-3.5 w-3.5 text-[#52525B]" />
              </Link>
              <a
                href="/#how-it-works"
                onClick={() => setMobileOpen(false)}
                className="flex items-center justify-between min-h-[44px] text-[#52525B]"
              >
                <span>How It Works</span>
              </a>
              <a
                href="/#showcase"
                onClick={() => setMobileOpen(false)}
                className="flex items-center justify-between min-h-[44px] text-[#52525B]"
              >
                <span>Visual Showcase</span>
              </a>
              <Link
                href="/admin"
                onClick={() => setMobileOpen(false)}
                className="flex items-center gap-2 min-h-[44px] text-[#0B0B0D] active:text-[#2F5BFF]"
              >
                <Shield className="h-3.5 w-3.5 text-[#2F5BFF]" />
                <span>Admin Studio</span>
              </Link>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </motion.header>
  );
}
