"use client";

import Link from "next/link";
import { Aperture, ArrowUpRight, Shield } from "lucide-react";
import { motion } from "motion/react";

export function Navbar() {
  return (
    <motion.header
      initial={{ opacity: 0, y: -12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.5, ease: [0.22, 1, 0.36, 1] }}
      className="fixed top-0 inset-x-0 z-50 border-b border-white/[0.06] bg-[#090a0f]/80 backdrop-blur-md"
    >
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-5 sm:px-8">
        <Link href="/" className="flex items-center gap-2.5 group cursor-pointer">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-indigo-500 to-blue-600 text-white shadow-sm shadow-indigo-500/25 transition-transform duration-300 group-hover:scale-105">
            <Aperture className="h-4 w-4" />
          </span>
          <span className="text-sm font-semibold tracking-tight text-white">
            MY <span className="text-indigo-400 font-normal">SNAP</span>
          </span>
        </Link>

        <nav className="hidden md:flex items-center gap-8 text-xs font-medium tracking-wide text-slate-400">
          <a href="#how-it-works" className="hover:text-white transition-colors">
            How It Works
          </a>
          <a href="#showcase" className="hover:text-white transition-colors">
            Showcase
          </a>
          <a href="#features" className="hover:text-white transition-colors">
            Architecture
          </a>
          <Link href="/admin" className="inline-flex items-center gap-1.5 hover:text-white transition-colors">
            <Shield className="h-3.5 w-3.5 text-indigo-400" />
            Admin Studio
          </Link>
        </nav>

        <div className="flex items-center gap-3">
          <Link
            href="/find"
            className="inline-flex items-center gap-1.5 rounded-full bg-white px-4 py-2 text-xs font-semibold text-slate-950 transition-all hover:bg-indigo-50 hover:shadow-md hover:shadow-indigo-500/15 cursor-pointer"
          >
            Find My Photos
            <ArrowUpRight className="h-3.5 w-3.5" />
          </Link>
        </div>
      </div>
    </motion.header>
  );
}
