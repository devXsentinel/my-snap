"use client";

import Link from "next/link";
import { type ReactNode, useState } from "react";
import {
  ArrowRight,
  Camera,
  Check,
  Download,
  Lock,
  Plus,
  ScanFace,
  ShieldCheck,
  Smartphone,
  Sparkles,
} from "lucide-react";
import { AnimatePresence, motion, useReducedMotion, useScroll, useTransform } from "motion/react";
import { BrandWordmark, Navbar } from "./Navbar";

function SwissReveal({
  children,
  delay = 0,
  className = "",
}: {
  children: ReactNode;
  delay?: number;
  className?: string;
}) {
  const reduced = useReducedMotion();
  return (
    <motion.div
      initial={reduced ? { opacity: 1 } : { opacity: 0, y: 16 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "-50px" }}
      transition={{ duration: 0.45, delay, ease: [0.16, 1, 0.3, 1] }}
      className={className}
    >
      {children}
    </motion.div>
  );
}

const STEPS = [
  {
    num: "01",
    title: "Select Event & Consent",
    summary:
      "Open your event portal, verify privacy notice consent, and snap a quick selfie or upload a clear portrait.",
    icon: Camera,
    detail: "EXPLICIT CONSENT • CAMERA OR FILE • AUTO QUALITY CHECK",
  },
  {
    num: "02",
    title: "AI Scans the Archive",
    summary:
      "Calibrated 512-dimensional face descriptors match your pose across tens of thousands of event photographs in milliseconds.",
    icon: ScanFace,
    detail: "5-POINT ALIGNMENT • COSINE FAISS • EVENT ISOLATED",
  },
  {
    num: "03",
    title: "Save Originals Directly",
    summary:
      "Browse your matched gallery cleanly, select frames, and save uncompressed originals straight to your folder or phone.",
    icon: Download,
    detail: "FULL-RES ORIGINALS • SIGNED R2 URLS • ZERO ZIP BLOAT",
  },
];

const FEATURES = [
  {
    code: "F-01",
    icon: Sparkles,
    title: "Precision Facial Discovery",
    desc: "5-point landmark alignment and blur filtering surface candid side angles and dramatic reception lighting accurately.",
  },
  {
    code: "F-02",
    icon: ScanFace,
    title: "Sub-Second Vector Lookup",
    desc: "Asynchronous search workers load memory-mapped FAISS indexes to serve concurrent event guests smoothly.",
  },
  {
    code: "F-03",
    icon: Download,
    title: "Direct R2 Original Saves",
    desc: "Fast WebP previews load immediately; desktop and mobile guests save originals straight from Cloudflare R2.",
  },
  {
    code: "F-04",
    icon: Lock,
    title: "Strict Biometric Isolation",
    desc: "No public photo dumps, no cross-event tracking, and automatic selfie deletion seconds after descriptor extraction.",
  },
  {
    code: "F-05",
    icon: Smartphone,
    title: "Mobile-Ready Capture",
    desc: "Front/rear camera capture, swipe lightbox, tap-to-select cards, and direct device downloads built for venues.",
  },
  {
    code: "F-06",
    icon: ShieldCheck,
    title: "Local-First GPU Indexing",
    desc: "Heavy computer-vision indexing runs once on your studio GPU workstation with resumable manifests and cloud sync.",
  },
];

export function LandingPage() {
  const reduced = useReducedMotion();
  const { scrollY } = useScroll();
  const subtleParallaxY = useTransform(scrollY, [0, 500], reduced ? [0, 0] : [0, -16]);
  const [activeStep, setActiveStep] = useState(0);
  const [afterMode, setAfterMode] = useState(true);

  return (
    <div className="min-h-screen bg-white text-[#0B0B0D]">
      <Navbar />

      {/* HERO — MOBILE-FIRST ORDERING + NEO-SWISS ASYMMETRIC GRID */}
      <section className="pt-16 border-b border-[#18181B] swiss-grid-bg">
        <div className="mx-auto max-w-7xl sm:border-x border-[#18181B] bg-white">
          <div className="grid grid-cols-1 lg:grid-cols-12">
            {/* CENTER DISPLAY TYPOGRAPHY — FIRST ABOVE THE FOLD ON MOBILE, CENTER ON DESKTOP */}
            <div className="order-1 lg:order-2 lg:col-span-5 border-b lg:border-b-0 lg:border-r border-[#18181B] px-5 py-8 sm:p-10 flex flex-col justify-between bg-white">
              <div className="space-y-5 sm:space-y-6">
                <motion.div
                  initial={reduced ? undefined : { opacity: 0, x: -10 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ duration: 0.35, ease: [0.16, 1, 0.3, 1] }}
                  className="inline-flex items-center gap-2 border border-[#18181B] bg-[#F4F5F7] px-3 py-1 text-[10px] font-mono font-semibold uppercase tracking-[0.16em] text-[#0B0B0D]"
                >
                  <span className="h-2 w-2 bg-[#2F5BFF] animate-pulse" />
                  Event Photo Discovery Platform
                </motion.div>

                <h1 className="font-display text-[2.85rem] sm:text-6xl xl:text-[4.25rem] font-bold uppercase tracking-tight leading-[0.94] text-[#0B0B0D]">
                  {["Every", "Moment.", "Found."].map((line, i) => (
                    <span key={line} className="block overflow-hidden">
                      <motion.span
                        initial={reduced ? undefined : { y: "105%", opacity: 0 }}
                        animate={{ y: 0, opacity: 1 }}
                        transition={{
                          duration: 0.5,
                          delay: i * 0.08,
                          ease: [0.16, 1, 0.3, 1],
                        }}
                        className={`block ${i === 2 ? "text-[#2F5BFF]" : ""}`}
                      >
                        {line}
                      </motion.span>
                    </span>
                  ))}
                </h1>

                <motion.p
                  initial={reduced ? undefined : { opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.45, delay: 0.2 }}
                  className="text-sm sm:text-base leading-relaxed text-[#52525B] max-w-md"
                >
                  Your event memories shouldn&apos;t stay buried in folders. Snap one selfie
                  and retrieve every full-resolution photograph you&apos;re in.
                </motion.p>

                <motion.div
                  initial={reduced ? undefined : { opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.45, delay: 0.26 }}
                  className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3 pt-1"
                >
                  <motion.div
                    whileHover={reduced ? undefined : { scale: 1.02 }}
                    whileTap={reduced ? undefined : { scale: 0.97 }}
                  >
                    <Link
                      href="/find"
                      className="w-full sm:w-auto inline-flex items-center justify-center gap-2 rounded-full bg-[#2F5BFF] px-6 py-3.5 text-xs font-mono font-semibold uppercase tracking-wider text-white transition-colors hover:bg-[#1D46E8] cursor-pointer min-h-[46px]"
                    >
                      Find My Photos
                      <ArrowRight className="h-4 w-4" />
                    </Link>
                  </motion.div>
                  <a
                    href="#how-it-works"
                    className="w-full sm:w-auto inline-flex items-center justify-center gap-2 rounded-full border border-[#18181B] bg-white px-5 py-3.5 text-xs font-mono font-semibold uppercase tracking-wider text-[#0B0B0D] transition-colors hover:bg-[#F4F5F7] cursor-pointer min-h-[46px]"
                  >
                    How It Works
                  </a>
                </motion.div>
              </div>

              {/* ARCHITECTURAL TRUST SPEC BAR */}
              <div className="mt-8 pt-5 border-t border-[#E4E4E7] grid grid-cols-1 sm:grid-cols-3 gap-2.5 text-[11px] font-mono">
                <div className="flex items-center gap-2 text-[#0B0B0D]">
                  <span className="h-5 w-5 shrink-0 flex items-center justify-center bg-[#22C55E]/15 text-[#16A34A] border border-[#22C55E]/40">
                    <Check className="h-3 w-3" />
                  </span>
                  Selfie auto-purged
                </div>
                <div className="flex items-center gap-2 text-[#0B0B0D]">
                  <span className="h-5 w-5 shrink-0 flex items-center justify-center bg-[#2F5BFF]/10 text-[#2F5BFF] border border-[#2F5BFF]/30">
                    <Lock className="h-3 w-3" />
                  </span>
                  Event-isolated
                </div>
                <div className="flex items-center gap-2 text-[#0B0B0D]">
                  <span className="h-5 w-5 shrink-0 flex items-center justify-center bg-[#0B0B0D] text-white">
                    <Download className="h-3 w-3" />
                  </span>
                  Original R2 files
                </div>
              </div>
            </div>

            {/* LEFT DESKTOP RAIL (01 / 02) — SIDE-BY-SIDE PAIR ON MOBILE BELOW HERO COPY */}
            <div className="order-3 lg:order-1 lg:col-span-3 border-t lg:border-t-0 lg:border-r border-[#18181B] p-4 sm:p-5 flex flex-col justify-between gap-4 bg-[#FAFAFA]">
              <motion.div style={{ y: subtleParallaxY }} className="grid grid-cols-2 lg:grid-cols-1 gap-3 sm:gap-4">
                <motion.div
                  whileHover={reduced ? undefined : { y: -3 }}
                  transition={{ type: "spring", stiffness: 360, damping: 28 }}
                  className="overflow-hidden border border-[#18181B] bg-white"
                >
                  <div className="aspect-[4/3] overflow-hidden border-b border-[#18181B]">
                    <img
                      src="/images/showcase-couple.jpg"
                      alt="Event photography match"
                      className="h-full w-full object-cover transition-transform duration-500 hover:scale-105"
                    />
                  </div>
                  <div className="p-2.5 sm:p-3">
                    <div className="text-[10px] sm:text-[11px] font-mono font-bold tracking-wider text-[#0B0B0D]">
                      01 / AI MATCH
                    </div>
                    <p className="text-[11px] sm:text-xs text-[#52525B] mt-1 leading-snug">
                      Isolates your frames across 50,000+ RAW captures.
                    </p>
                  </div>
                </motion.div>

                <motion.div
                  whileHover={reduced ? undefined : { y: -3 }}
                  transition={{ type: "spring", stiffness: 360, damping: 28 }}
                  className="overflow-hidden border border-[#18181B] bg-white"
                >
                  <div className="aspect-[4/3] overflow-hidden border-b border-[#18181B]">
                    <img
                      src="/images/showcase-keynote.jpg"
                      alt="Stage photography search"
                      className="h-full w-full object-cover transition-transform duration-500 hover:scale-105"
                    />
                  </div>
                  <div className="p-2.5 sm:p-3">
                    <div className="text-[10px] sm:text-[11px] font-mono font-bold tracking-wider text-[#0B0B0D]">
                      02 / INSTANT SEARCH
                    </div>
                    <p className="text-[11px] sm:text-xs text-[#52525B] mt-1 leading-snug">
                      Zero scrolling through dumps. Direct R2 delivery.
                    </p>
                  </div>
                </motion.div>
              </motion.div>

              <div className="border-t border-[#E4E4E7] pt-3 flex items-center justify-between text-[10px] font-mono uppercase tracking-widest text-[#52525B]">
                <span>SYS // V2.4</span>
                <span className="inline-flex items-center gap-1 text-[#16A34A] font-semibold">
                  <span className="h-1.5 w-1.5 rounded-full bg-[#22C55E]" />
                  PRIVATE
                </span>
              </div>
            </div>

            {/* RIGHT COLUMN: JET-BLACK BIOMETRIC PREVIEW BLOCK */}
            <div className="order-2 lg:order-3 lg:col-span-4 swiss-dark-grid-bg text-white p-5 sm:p-6 flex flex-col justify-between relative">
              <div className="flex items-center justify-between text-[10px] font-mono uppercase tracking-[0.16em] text-zinc-400">
                <span>LIVE MATCH PREVIEW</span>
                <span className="inline-flex items-center gap-1.5 rounded-full bg-[#22C55E]/15 border border-[#22C55E]/40 px-2.5 py-0.5 text-[#4ADE80]">
                  ID VERIFIED
                </span>
              </div>

              <div className="my-5 space-y-4">
                <div className="relative border border-white/25 bg-black overflow-hidden aspect-square">
                  <img
                    src="/images/showcase-selfie.jpg"
                    alt="Biometric selfie scan preview"
                    className="h-full w-full object-cover object-[50%_30%]"
                  />
                  {/* Electric Cobalt Face Bounding Box calibrated to YuNet detection */}
                  <motion.div
                    initial={reduced ? undefined : { opacity: 0, scale: 0.92 }}
                    animate={
                      reduced
                        ? undefined
                        : { opacity: 1, scale: [1, 1.02, 1] }
                    }
                    transition={{
                      opacity: { duration: 0.4, delay: 0.3 },
                      scale: { duration: 2.8, repeat: Infinity, ease: "easeInOut" },
                    }}
                    className="absolute top-[15%] left-[28%] h-[56%] w-[44%] border-2 border-[#2F5BFF] pointer-events-none"
                  >
                    <span className="absolute -top-5 left-0 bg-[#2F5BFF] px-1.5 py-0.5 text-[9px] font-mono font-bold uppercase text-white whitespace-nowrap">
                      512-D FACE LOCK
                    </span>
                  </motion.div>
                  {!reduced && (
                    <motion.div
                      animate={{ y: ["-5%", "105%"] }}
                      transition={{ duration: 2.6, repeat: Infinity, ease: "easeInOut" }}
                      className="absolute inset-x-0 h-0.5 bg-[#2F5BFF]/90 shadow-[0_0_12px_#2F5BFF]"
                    />
                  )}
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div className="border border-white/20 bg-black/60 p-3">
                    <div className="text-[10px] font-mono text-zinc-400 uppercase">PRIVACY</div>
                    <div className="text-xs font-mono font-semibold text-[#4ADE80] mt-1">
                      ZERO STORAGE
                    </div>
                  </div>
                  <div className="border border-white/20 bg-black/60 p-3">
                    <div className="text-[10px] font-mono text-zinc-400 uppercase">DELIVERY</div>
                    <div className="text-xs font-mono font-semibold text-white mt-1">
                      DIRECT R2 SAVE
                    </div>
                  </div>
                </div>
              </div>

              <div className="flex items-center justify-between pt-4 border-t border-white/15">
                <Plus className="h-4 w-4 text-zinc-500" />
                <Link
                  href="/events"
                  className="inline-flex items-center gap-2 border border-white/25 bg-white/5 px-4 py-2.5 text-[11px] font-mono font-semibold uppercase tracking-wider text-white hover:bg-[#2F5BFF] hover:border-[#2F5BFF] transition-colors cursor-pointer min-h-[40px]"
                >
                  Open Event Index
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* SECTION: THREE STEPS */}
      <section id="how-it-works" className="border-b border-[#18181B] bg-white">
        <div className="mx-auto max-w-7xl sm:border-x border-[#18181B]">
          <div className="px-5 py-7 sm:p-10 border-b border-[#18181B] flex flex-col md:flex-row md:items-end justify-between gap-4 bg-[#FAFAFA]">
            <SwissReveal>
              <p className="text-[11px] font-mono uppercase tracking-[0.2em] text-[#2F5BFF] font-semibold mb-2">
                01 // WORKFLOW ARCHITECTURE
              </p>
              <h2 className="font-display text-2xl sm:text-5xl font-bold uppercase tracking-tight text-[#0B0B0D]">
                50,000 Frames to Your Device.
              </h2>
            </SwissReveal>
            <p className="text-[11px] font-mono uppercase tracking-wider text-[#52525B]">
              TAP A STEP TO INSPECT
            </p>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 divide-y lg:divide-y-0 lg:divide-x divide-[#18181B]">
            {STEPS.map((step, idx) => {
              const Icon = step.icon;
              const isSelected = activeStep === idx;
              return (
                <motion.button
                  key={step.num}
                  type="button"
                  whileTap={reduced ? undefined : { scale: 0.99 }}
                  onClick={() => setActiveStep(idx)}
                  className={`relative text-left p-6 sm:p-9 transition-colors cursor-pointer flex flex-col justify-between ${
                    isSelected ? "bg-[#0B0B0D] text-white" : "bg-white text-[#0B0B0D] hover:bg-[#F4F5F7]"
                  }`}
                >
                  {isSelected && (
                    <motion.span
                      layoutId="active-step-bar"
                      transition={{ type: "spring", stiffness: 380, damping: 32 }}
                      className="absolute top-0 inset-x-0 h-1 bg-[#2F5BFF]"
                    />
                  )}
                  <div>
                    <div className="flex items-center justify-between mb-6 sm:mb-8">
                      <span
                        className={`flex h-10 w-10 items-center justify-center border transition-colors ${
                          isSelected
                            ? "border-[#2F5BFF] bg-[#2F5BFF] text-white"
                            : "border-[#18181B] bg-[#F4F5F7] text-[#0B0B0D]"
                        }`}
                      >
                        <Icon className="h-5 w-5" />
                      </span>
                      <span
                        className={`font-display text-3xl sm:text-4xl font-bold ${
                          isSelected ? "text-[#2F5BFF]" : "text-zinc-300"
                        }`}
                      >
                        {step.num}
                      </span>
                    </div>
                    <h3 className="font-display text-lg sm:text-xl font-bold uppercase tracking-tight mb-2.5">
                      {step.title}
                    </h3>
                    <p
                      className={`text-sm leading-relaxed mb-5 ${
                        isSelected ? "text-zinc-300" : "text-[#52525B]"
                      }`}
                    >
                      {step.summary}
                    </p>
                  </div>

                  <div
                    className={`pt-4 border-t text-[10px] font-mono tracking-wider ${
                      isSelected ? "border-white/15 text-[#4ADE80]" : "border-[#E4E4E7] text-[#52525B]"
                    }`}
                  >
                    {step.detail}
                  </div>
                </motion.button>
              );
            })}
          </div>
        </div>
      </section>

      {/* SECTION: BEFORE / AFTER VISUAL SHOWCASE */}
      <section id="showcase" className="border-b border-[#18181B] bg-[#F4F5F7]">
        <div className="mx-auto max-w-7xl sm:border-x border-[#18181B] bg-white px-5 py-8 sm:p-10">
          <div className="flex flex-col md:flex-row md:items-end justify-between gap-5 pb-6 sm:pb-8 mb-6 sm:mb-8 border-b border-[#E4E4E7]">
            <SwissReveal>
              <p className="text-[11px] font-mono uppercase tracking-[0.2em] text-[#2F5BFF] font-semibold mb-2">
                02 // PRECISION DEMONSTRATION
              </p>
              <h2 className="font-display text-2xl sm:text-4xl font-bold uppercase tracking-tight text-[#0B0B0D]">
                Signal Extracted From Crowds
              </h2>
            </SwissReveal>

            <div className="inline-flex border border-[#18181B] bg-[#F4F5F7] p-1 self-stretch sm:self-start">
              <button
                type="button"
                onClick={() => setAfterMode(false)}
                className={`relative flex-1 sm:flex-initial px-4 py-2.5 text-[11px] font-mono font-semibold uppercase tracking-wider transition-colors cursor-pointer min-h-[40px] ${
                  !afterMode ? "text-white" : "text-[#52525B] hover:text-[#0B0B0D]"
                }`}
              >
                {!afterMode && (
                  <motion.span
                    layoutId="showcase-tab-pill"
                    transition={{ type: "spring", stiffness: 420, damping: 32 }}
                    className="absolute inset-0 bg-[#0B0B0D]"
                  />
                )}
                <span className="relative z-10">Unindexed Dump</span>
              </button>
              <button
                type="button"
                onClick={() => setAfterMode(true)}
                className={`relative flex-1 sm:flex-initial px-4 py-2.5 text-[11px] font-mono font-semibold uppercase tracking-wider transition-colors cursor-pointer min-h-[40px] ${
                  afterMode ? "text-white" : "text-[#52525B] hover:text-[#0B0B0D]"
                }`}
              >
                {afterMode && (
                  <motion.span
                    layoutId="showcase-tab-pill"
                    transition={{ type: "spring", stiffness: 420, damping: 32 }}
                    className="absolute inset-0 bg-[#2F5BFF]"
                  />
                )}
                <span className="relative z-10">MY SNAP Match</span>
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-12 gap-5 sm:gap-6">
            <div className="md:col-span-7 relative border border-[#18181B] bg-[#0B0B0D] aspect-video overflow-hidden">
              <img
                src="/images/hero-gala.jpg"
                alt="Grand reception match showcase"
                className={`h-full w-full object-cover transition-all duration-500 ${
                  afterMode ? "brightness-100 saturate-100" : "brightness-75 grayscale"
                }`}
              />
              <AnimatePresence>
                {afterMode && (
                  <motion.div
                    initial={reduced ? { opacity: 1 } : { opacity: 0, scale: 1.25 }}
                    animate={{ opacity: 1, scale: 1 }}
                    exit={{ opacity: 0, scale: 0.9 }}
                    transition={{ type: "spring", stiffness: 380, damping: 26 }}
                    className="absolute top-[55.5%] left-[57.8%] h-[10%] w-[5.4%] border-2 border-[#2F5BFF] shadow-[0_0_0_1px_rgba(255,255,255,0.45)] pointer-events-none"
                  >
                    <span className="absolute -top-6 left-0 bg-[#2F5BFF] px-2 py-0.5 text-[9px] sm:text-[10px] font-mono font-bold text-white whitespace-nowrap">
                      MATCH 01 • VERIFIED
                    </span>
                  </motion.div>
                )}
              </AnimatePresence>
              <div className="sm:absolute sm:inset-x-0 sm:bottom-0 bg-[#0B0B0D] sm:bg-[#0B0B0D]/90 border-t border-white/15 p-3.5 sm:p-4 flex items-center justify-between text-white">
                <div>
                  <div className="text-[10px] font-mono uppercase text-[#2F5BFF]">
                    {afterMode ? "ISOLATED GALLERY VIEW" : "UNINDEXED RAW FOLDER (50,000+)"}
                  </div>
                  <div className="text-xs sm:text-sm font-medium mt-0.5">
                    {afterMode
                      ? "Ballroom Reception — Only photographs containing you"
                      : "Manual scrolling through thousands of event captures"}
                  </div>
                </div>
              </div>
            </div>

            <div className="md:col-span-5 grid grid-cols-1 sm:grid-cols-2 md:grid-cols-1 md:grid-rows-2 gap-5 sm:gap-6">
              <div className="relative border border-[#18181B] bg-black overflow-hidden group aspect-[16/10] md:aspect-auto">
                <img
                  src="/images/showcase-couple.jpg"
                  alt="Candid evening frame"
                  className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-[1.03]"
                />
                <div className="absolute bottom-3 left-3 right-3 bg-[#0B0B0D]/90 border border-white/15 px-3 py-2 flex items-center justify-between text-[11px] font-mono text-white">
                  <span>CANDID CAPTURE</span>
                  <span className="text-[#4ADE80]">98% CONFIDENCE</span>
                </div>
              </div>

              <div className="relative border border-[#18181B] bg-black overflow-hidden group aspect-[16/10] md:aspect-auto">
                <img
                  src="/images/showcase-keynote.jpg"
                  alt="Stage keynote frame"
                  className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-[1.03]"
                />
                <div className="absolute bottom-3 left-3 right-3 bg-[#0B0B0D]/90 border border-white/15 px-3 py-2 flex items-center justify-between text-[11px] font-mono text-white">
                  <span>STAGE &amp; LIGHTING</span>
                  <span className="text-[#2F5BFF]">ORIGINAL READY</span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* SECTION: SYSTEM ARCHITECTURE MATRIX */}
      <section id="features" className="border-b border-[#18181B] bg-white">
        <div className="mx-auto max-w-7xl sm:border-x border-[#18181B]">
          <div className="px-5 py-7 sm:p-10 border-b border-[#18181B]">
            <p className="text-[11px] font-mono uppercase tracking-[0.2em] text-[#2F5BFF] font-semibold mb-2">
              03 // PLATFORM GUARANTEES
            </p>
            <h2 className="font-display text-2xl sm:text-4xl font-bold uppercase tracking-tight text-[#0B0B0D]">
              Engineered for Peak Event Traffic &amp; Privacy
            </h2>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 bg-[#E4E4E7] gap-px">
            {FEATURES.map((feat, idx) => {
              const Icon = feat.icon;
              return (
                <SwissReveal key={feat.code} delay={idx * 0.04} className="bg-white p-6 sm:p-7 flex flex-col justify-between">
                  <div>
                    <div className="flex items-center justify-between mb-5 sm:mb-6">
                      <span className="inline-flex h-9 w-9 items-center justify-center border border-[#18181B] text-[#0B0B0D]">
                        <Icon className="h-4 w-4" />
                      </span>
                      <span className="text-[11px] font-mono font-semibold text-[#52525B]">
                        {feat.code}
                      </span>
                    </div>
                    <h3 className="font-display text-base sm:text-lg font-bold uppercase tracking-tight text-[#0B0B0D] mb-2">
                      {feat.title}
                    </h3>
                    <p className="text-sm leading-relaxed text-[#52525B]">{feat.desc}</p>
                  </div>
                </SwissReveal>
              );
            })}
          </div>

          {/* BOTTOM ACTION BAND */}
          <div className="border-t border-[#18181B] bg-[#0B0B0D] text-white px-5 py-8 sm:p-12 flex flex-col md:flex-row items-start md:items-center justify-between gap-6">
            <div>
              <div className="text-[11px] font-mono uppercase tracking-[0.18em] text-[#2F5BFF] mb-2">
                GUEST PORTAL READY
              </div>
              <h3 className="font-display text-2xl sm:text-3xl font-bold uppercase tracking-tight">
                Ready to retrieve your event photographs?
              </h3>
            </div>
            <motion.div
              whileHover={reduced ? undefined : { scale: 1.02 }}
              whileTap={reduced ? undefined : { scale: 0.97 }}
              className="w-full md:w-auto"
            >
              <Link
                href="/find"
                className="w-full md:w-auto inline-flex items-center justify-center gap-2 rounded-full bg-[#2F5BFF] px-7 py-3.5 text-xs font-mono font-semibold uppercase tracking-wider text-white hover:bg-[#1D46E8] shrink-0 cursor-pointer min-h-[46px]"
              >
                Launch Guest Portal
                <ArrowRight className="h-4 w-4" />
              </Link>
            </motion.div>
          </div>
        </div>
      </section>

      {/* FOOTER */}
      <footer className="bg-[#0B0B0D] text-zinc-400 py-10 text-xs font-mono">
        <div className="mx-auto max-w-7xl px-5 sm:px-8 flex flex-col sm:flex-row items-center justify-between gap-6 text-center sm:text-left">
          <div className="flex flex-wrap items-center justify-center sm:justify-start gap-3">
            <BrandWordmark dark />
            <span className="text-zinc-600">//</span>
            <span>LOCAL-FIRST EVENT PHOTO DISCOVERY</span>
          </div>
          <div className="flex flex-wrap items-center justify-center gap-5 uppercase tracking-wider text-[11px]">
            <Link href="/events" className="hover:text-white transition-colors py-1">
              Events
            </Link>
            <Link href="/find" className="hover:text-white transition-colors py-1">
              Privacy &amp; Consent
            </Link>
            <Link href="/admin" className="hover:text-white transition-colors py-1">
              Admin Console
            </Link>
            <span className="text-zinc-500">© {new Date().getFullYear()} MY SNAP</span>
          </div>
        </div>
      </footer>
    </div>
  );
}
