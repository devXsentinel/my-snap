"use client";

import Link from "next/link";
import { type ReactNode, useState } from "react";
import {
  ArrowRight,
  Camera,
  Check,
  Download,
  Lock,
  ScanFace,
  ShieldCheck,
  Smartphone,
  Sparkles,
} from "lucide-react";
import { motion, useReducedMotion, useScroll, useTransform } from "motion/react";
import { Navbar } from "./Navbar";

function EditorialReveal({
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
      initial={reduced ? { opacity: 1 } : { opacity: 0, y: 18 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "-60px" }}
      transition={{ duration: 0.65, delay, ease: [0.22, 1, 0.36, 1] }}
      className={className}
    >
      {children}
    </motion.div>
  );
}

const STEPS = [
  {
    num: "01",
    title: "Upload a Selfie",
    summary:
      "Snap a quick photo from your phone camera or drop an existing portrait. Explicit privacy consent runs first, and your selfie is deleted right after matching.",
    icon: Camera,
    detail: "Camera capture • Multi-face detection • Auto quality check",
  },
  {
    num: "02",
    title: "AI Finds Your Moments",
    summary:
      "Our calibrated 512-dimensional face descriptor scans tens of thousands of event photographs in milliseconds against an isolated, event-only FAISS index.",
    icon: ScanFace,
    detail: "5-point alignment • Exact cosine FAISS • Event-isolated",
  },
  {
    num: "03",
    title: "View & Save Originals",
    summary:
      "Browse your personalized gallery instantly, preview full-screen frames, or save every full-resolution original directly to your device.",
    icon: Download,
    detail: "Full-resolution originals • Signed URLs • Direct batch save",
  },
];

const FEATURES = [
  {
    icon: Sparkles,
    title: "Precision AI Discovery",
    desc: "Calibrated 5-point landmark alignment and blur rejection surface candid side-angles and stage lighting without clutter.",
  },
  {
    icon: ScanFace,
    title: "Sub-Second Matching",
    desc: "Asynchronous search workers powered by memory-mapped FAISS indexes handle thousands of concurrent guest lookups smoothly.",
  },
  {
    icon: Download,
    title: "Full-Resolution Originals",
    desc: "Fast WebP thumbnails for instant browsing paired with time-limited signed URLs directly to uncompressed camera originals.",
  },
  {
    icon: Lock,
    title: "Private & Event-Isolated",
    desc: "Zero public photo browsing, zero cross-event identity tracking, and automatic selfie purge compliant with India DPDP norms.",
  },
  {
    icon: Smartphone,
    title: "Mobile-First Flow",
    desc: "Built for guests standing at the venue — native rear/front camera capture, swipe lightbox, and one-tap batch download.",
  },
  {
    icon: ShieldCheck,
    title: "Local-First Reliability",
    desc: "Bulk indexing runs locally on the studio's GPU workstation with resumable manifests and versioned cloud synchronization.",
  },
];

export function LandingPage() {
  const reduced = useReducedMotion();
  const { scrollY } = useScroll();
  const heroImageY = useTransform(scrollY, [0, 700], reduced ? [0, 0] : [0, 90]);
  const heroOverlayOpacity = useTransform(scrollY, [0, 600], [0.58, 0.86]);

  const [activeStep, setActiveStep] = useState(0);
  const [afterMode, setAfterMode] = useState(true);

  return (
    <div className="min-h-screen bg-[#090a0f] text-white editorial-aura">
      <Navbar />

      {/* HERO SECTION */}
      <section className="relative min-h-screen flex items-center pt-20 pb-20 overflow-hidden">
        {/* Parallax Background Composition */}
        <motion.div
          style={{ y: heroImageY }}
          className="absolute inset-0 -z-10 overflow-hidden"
        >
          <img
            src="/images/hero-gala.jpg"
            alt="Evening gala reception photography"
            className="h-[112%] w-full object-cover object-center scale-[1.03] opacity-65"
          />
          <motion.div
            style={{ opacity: heroOverlayOpacity }}
            className="absolute inset-0 bg-gradient-to-b from-[#090a0f]/80 via-[#090a0f]/65 to-[#090a0f]"
          />
          <div className="absolute inset-0 bg-gradient-to-r from-[#090a0f] via-[#090a0f]/70 to-transparent" />
        </motion.div>

        <div className="mx-auto max-w-7xl w-full px-5 sm:px-8">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-12 items-center">
            {/* Hero Copy */}
            <div className="lg:col-span-7 space-y-8">
              <motion.div
                initial={reduced ? undefined : { opacity: 0, y: 14 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.55 }}
                className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.04] px-3.5 py-1.5 text-xs text-slate-300 backdrop-blur-sm"
              >
                <span className="h-1.5 w-1.5 rounded-full bg-indigo-400 animate-pulse" />
                Private AI Event Photography Discovery
              </motion.div>

              <motion.h1
                initial={reduced ? undefined : { opacity: 0, y: 24 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.7, delay: 0.08, ease: [0.22, 1, 0.36, 1] }}
                className="text-5xl sm:text-6xl lg:text-[4.5rem] font-semibold tracking-tight leading-[1.04] text-white"
              >
                Every Moment.{" "}
                <span className="font-[family-name:var(--font-editorial)] italic font-normal text-indigo-300">
                  Found.
                </span>
              </motion.h1>

              <motion.p
                initial={reduced ? undefined : { opacity: 0, y: 18 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.65, delay: 0.16, ease: [0.22, 1, 0.36, 1] }}
                className="max-w-xl text-base sm:text-lg leading-relaxed text-slate-300"
              >
                Your event memories are closer than you think. Find every photograph
                you&apos;re part of with just one selfie.
              </motion.p>

              <motion.div
                initial={reduced ? undefined : { opacity: 0, y: 14 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.6, delay: 0.24 }}
                className="flex flex-wrap items-center gap-4 pt-1"
              >
                <Link
                  href="/find"
                  className="inline-flex items-center gap-2.5 rounded-full bg-indigo-500 px-7 py-3.5 text-sm font-semibold text-white shadow-lg shadow-indigo-500/25 transition-all hover:bg-indigo-400 hover:-translate-y-0.5 cursor-pointer"
                >
                  Find My Photos
                  <ArrowRight className="h-4 w-4" />
                </Link>
                <a
                  href="#how-it-works"
                  className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/[0.04] px-6 py-3.5 text-sm font-medium text-slate-200 backdrop-blur-sm transition-colors hover:bg-white/[0.09] cursor-pointer"
                >
                  How It Works
                </a>
              </motion.div>

              <motion.div
                initial={reduced ? undefined : { opacity: 0 }}
                animate={{ opacity: 1 }}
                transition={{ duration: 0.7, delay: 0.35 }}
                className="flex flex-wrap items-center gap-x-8 gap-y-2 pt-4 text-xs text-slate-400"
              >
                <span className="inline-flex items-center gap-1.5">
                  <ShieldCheck className="h-3.5 w-3.5 text-indigo-400" />
                  Selfie deleted after match
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <Lock className="h-3.5 w-3.5 text-indigo-400" />
                  No public gallery browsing
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <Download className="h-3.5 w-3.5 text-indigo-400" />
                  Full-resolution originals
                </span>
              </motion.div>
            </div>

            {/* Live-style Selfie-to-Gallery Visual Demonstration */}
            <motion.div
              initial={reduced ? undefined : { opacity: 0, scale: 0.96, y: 20 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              transition={{ duration: 0.75, delay: 0.2, ease: [0.22, 1, 0.36, 1] }}
              className="lg:col-span-5"
            >
              <div className="hairline-card rounded-2xl p-4 sm:p-5 shadow-2xl shadow-black/70">
                <div className="flex items-center justify-between pb-3 mb-4 border-b border-white/[0.07]">
                  <div className="flex items-center gap-2 text-xs font-medium text-slate-300">
                    <ScanFace className="h-4 w-4 text-indigo-400" />
                    Selfie-to-Gallery Match Preview
                  </div>
                  <span className="rounded-full bg-emerald-500/10 border border-emerald-500/20 px-2.5 py-0.5 text-[11px] font-mono text-emerald-300">
                    Example Flow
                  </span>
                </div>

                <div className="grid grid-cols-5 gap-3 items-center">
                  {/* Selfie Tile */}
                  <div className="col-span-2 relative overflow-hidden rounded-xl border border-indigo-400/30 bg-black/40 aspect-[3/4]">
                    <img
                      src="/images/showcase-selfie.jpg"
                      alt="Sample guest selfie"
                      className="h-full w-full object-cover"
                    />
                    <div className="absolute inset-x-2 bottom-2 rounded-lg bg-black/70 backdrop-blur-md px-2 py-1 text-[10px] text-slate-200 flex items-center justify-between">
                      <span>Guest Selfie</span>
                      <Check className="h-3 w-3 text-emerald-400" />
                    </div>
                    {/* Subtle scan line */}
                    {!reduced && (
                      <motion.div
                        animate={{ y: ["-10%", "110%"] }}
                        transition={{ duration: 2.8, repeat: Infinity, ease: "easeInOut" }}
                        className="absolute inset-x-0 h-0.5 bg-gradient-to-r from-transparent via-indigo-400 to-transparent opacity-80"
                      />
                    )}
                  </div>

                  {/* Matched Event Shots */}
                  <div className="col-span-3 space-y-3">
                    <div className="relative overflow-hidden rounded-xl border border-white/10 aspect-[16/10] group">
                      <img
                        src="/images/showcase-couple.jpg"
                        alt="Matched evening reception photograph"
                        className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-105"
                      />
                      <div className="absolute top-2 right-2 rounded-full bg-black/70 px-2 py-0.5 text-[10px] font-mono text-indigo-300 border border-indigo-400/30">
                        Matched frame
                      </div>
                    </div>
                    <div className="relative overflow-hidden rounded-xl border border-white/10 aspect-[16/10] group">
                      <img
                        src="/images/showcase-keynote.jpg"
                        alt="Matched keynote stage photograph"
                        className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-105"
                      />
                      <div className="absolute bottom-2 left-2 rounded-md bg-black/70 px-2 py-0.5 text-[10px] text-slate-200">
                        Original RAW / JPEG ready
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </motion.div>
          </div>
        </div>
      </section>

      {/* HOW IT WORKS */}
      <section id="how-it-works" className="py-24 sm:py-32 border-t border-white/[0.06]">
        <div className="mx-auto max-w-7xl px-5 sm:px-8">
          <EditorialReveal className="max-w-2xl mb-16">
            <p className="text-xs font-mono uppercase tracking-[0.2em] text-indigo-400 mb-3">
              Three Effortless Steps
            </p>
            <h2 className="text-3xl sm:text-5xl font-semibold tracking-tight text-white">
              From 50,000 frames to{" "}
              <span className="font-[family-name:var(--font-editorial)] italic font-normal text-slate-300">
                your personal collection
              </span>
            </h2>
          </EditorialReveal>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {STEPS.map((step, idx) => {
              const Icon = step.icon;
              const isSelected = activeStep === idx;
              return (
                <EditorialReveal key={step.num} delay={idx * 0.08}>
                  <button
                    type="button"
                    onClick={() => setActiveStep(idx)}
                    className={`w-full text-left rounded-2xl p-7 transition-all duration-300 cursor-pointer border ${
                      isSelected
                        ? "bg-[#151823] border-indigo-400/40 shadow-xl shadow-indigo-500/5"
                        : "bg-[#0e1017] border-white/[0.07] hover:border-white/15"
                    }`}
                  >
                    <div className="flex items-center justify-between mb-6">
                      <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-indigo-500/10 border border-indigo-400/20 text-indigo-300">
                        <Icon className="h-5 w-5" />
                      </span>
                      <span className="font-mono text-xs text-slate-500">{step.num}</span>
                    </div>
                    <h3 className="text-xl font-semibold text-white mb-2.5">{step.title}</h3>
                    <p className="text-sm leading-relaxed text-slate-400 mb-5">{step.summary}</p>
                    <p className="text-[11px] font-mono text-indigo-300/80 border-t border-white/[0.06] pt-4">
                      {step.detail}
                    </p>
                  </button>
                </EditorialReveal>
              );
            })}
          </div>
        </div>
      </section>

      {/* VISUAL SHOWCASE: BEFORE / AFTER DISCOVERY */}
      <section id="showcase" className="py-24 sm:py-32 border-t border-white/[0.06] bg-[#0c0d13]">
        <div className="mx-auto max-w-7xl px-5 sm:px-8">
          <div className="flex flex-col md:flex-row md:items-end justify-between gap-6 mb-14">
            <EditorialReveal className="max-w-2xl">
              <p className="text-xs font-mono uppercase tracking-[0.2em] text-indigo-400 mb-3">
                Visual Showcase
              </p>
              <h2 className="text-3xl sm:text-5xl font-semibold tracking-tight text-white">
                Built for candid crowds &amp;{" "}
                <span className="font-[family-name:var(--font-editorial)] italic font-normal text-indigo-300">
                  dramatic lighting
                </span>
              </h2>
            </EditorialReveal>

            <div className="inline-flex rounded-full border border-white/10 bg-[#11131a] p-1 self-start">
              <button
                type="button"
                onClick={() => setAfterMode(false)}
                className={`rounded-full px-4 py-2 text-xs font-medium transition-colors cursor-pointer ${
                  !afterMode ? "bg-white text-slate-950" : "text-slate-400 hover:text-white"
                }`}
              >
                Unfiltered Event Dump
              </button>
              <button
                type="button"
                onClick={() => setAfterMode(true)}
                className={`rounded-full px-4 py-2 text-xs font-medium transition-colors cursor-pointer ${
                  afterMode ? "bg-indigo-500 text-white" : "text-slate-400 hover:text-white"
                }`}
              >
                MY SNAP Match
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-12 gap-6">
            <motion.div
              layout
              className="md:col-span-7 relative overflow-hidden rounded-2xl border border-white/10 bg-[#11131a] aspect-[16/10] group"
            >
              <img
                src="/images/hero-gala.jpg"
                alt="Grand gala showcase"
                className={`h-full w-full object-cover transition-all duration-700 ${
                  afterMode ? "scale-100 brightness-100" : "scale-105 brightness-75 saturate-50"
                }`}
              />
              <div className="absolute inset-0 bg-gradient-to-t from-black/80 via-transparent to-transparent" />
              {afterMode && (
                <div className="absolute top-[28%] left-[44%] h-20 w-20 rounded-xl border-2 border-indigo-400/90 shadow-[0_0_24px_rgba(99,102,241,0.45)] pointer-events-none">
                  <span className="absolute -top-6 left-0 rounded bg-indigo-500 px-2 py-0.5 text-[10px] font-mono text-white whitespace-nowrap">
                    Face Match
                  </span>
                </div>
              )}
              <div className="absolute bottom-5 left-5 right-5 flex items-end justify-between">
                <div>
                  <p className="text-xs font-mono text-indigo-300 mb-1">
                    {afterMode ? "Matched in Personal Gallery" : "Unindexed Folder (50,000+ RAWs)"}
                  </p>
                  <p className="text-lg font-semibold text-white">
                    {afterMode
                      ? "Ballroom Reception — Multi-face scene isolated"
                      : "Manual scrolling through thousands of folders"}
                  </p>
                </div>
              </div>
            </motion.div>

            <div className="md:col-span-5 grid grid-rows-2 gap-6">
              <div className="relative overflow-hidden rounded-2xl border border-white/10 bg-[#11131a] group">
                <img
                  src="/images/showcase-couple.jpg"
                  alt="Candid evening portrait"
                  className="h-full w-full object-cover transition-transform duration-700 group-hover:scale-105"
                />
                <div className="absolute inset-0 bg-gradient-to-t from-black/75 via-transparent to-transparent" />
                <div className="absolute bottom-4 left-4 right-4 flex items-center justify-between">
                  <span className="text-sm font-medium text-white">Candid Reception Moments</span>
                  <span className="rounded-full bg-white/10 backdrop-blur px-2.5 py-0.5 text-[11px] font-mono text-slate-200">
                    WebP + Original
                  </span>
                </div>
              </div>

              <div className="relative overflow-hidden rounded-2xl border border-white/10 bg-[#11131a] group">
                <img
                  src="/images/showcase-keynote.jpg"
                  alt="Stage keynote lighting"
                  className="h-full w-full object-cover transition-transform duration-700 group-hover:scale-105"
                />
                <div className="absolute inset-0 bg-gradient-to-t from-black/75 via-transparent to-transparent" />
                <div className="absolute bottom-4 left-4 right-4 flex items-center justify-between">
                  <span className="text-sm font-medium text-white">Stage &amp; Low-Light Recognition</span>
                  <span className="rounded-full bg-white/10 backdrop-blur px-2.5 py-0.5 text-[11px] font-mono text-slate-200">
                    512-d ArcFace
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* FEATURES */}
      <section id="features" className="py-24 sm:py-32 border-t border-white/[0.06]">
        <div className="mx-auto max-w-7xl px-5 sm:px-8">
          <EditorialReveal className="max-w-2xl mb-14">
            <p className="text-xs font-mono uppercase tracking-[0.2em] text-indigo-400 mb-3">
              Engineered for Scale &amp; Privacy
            </p>
            <h2 className="text-3xl sm:text-5xl font-semibold tracking-tight text-white">
              Luxury guest experience.{" "}
              <span className="font-[family-name:var(--font-editorial)] italic font-normal text-slate-300">
                Production backbone.
              </span>
            </h2>
          </EditorialReveal>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5">
            {FEATURES.map((feat, idx) => {
              const Icon = feat.icon;
              return (
                <EditorialReveal key={feat.title} delay={idx * 0.05}>
                  <div className="hairline-card rounded-2xl p-6 h-full transition-colors">
                    <Icon className="h-5 w-5 text-indigo-400 mb-4" />
                    <h3 className="text-base font-semibold text-white mb-2">{feat.title}</h3>
                    <p className="text-sm leading-relaxed text-slate-400">{feat.desc}</p>
                  </div>
                </EditorialReveal>
              );
            })}
          </div>

          {/* Bottom CTA */}
          <EditorialReveal className="mt-20">
            <div className="relative overflow-hidden rounded-3xl border border-indigo-500/20 bg-gradient-to-br from-[#141726] via-[#0e1018] to-[#0a0b10] p-10 sm:p-14 flex flex-col md:flex-row items-start md:items-center justify-between gap-8">
              <div>
                <h3 className="text-2xl sm:text-3xl font-semibold text-white mb-2">
                  Ready to discover your photographs?
                </h3>
                <p className="text-sm sm:text-base text-slate-300 max-w-xl">
                  Select your event, review the privacy guarantee, and find every candid frame
                  in seconds.
                </p>
              </div>
              <Link
                href="/find"
                className="inline-flex items-center gap-2.5 rounded-full bg-white px-7 py-3.5 text-sm font-semibold text-slate-950 transition-all hover:bg-indigo-50 shrink-0 cursor-pointer"
              >
                Open Guest Portal
                <ArrowRight className="h-4 w-4" />
              </Link>
            </div>
          </EditorialReveal>
        </div>
      </section>

      {/* FOOTER */}
      <footer className="border-t border-white/[0.06] py-12 text-xs text-slate-500">
        <div className="mx-auto max-w-7xl px-5 sm:px-8 flex flex-col sm:flex-row items-center justify-between gap-6">
          <div className="flex items-center gap-2 text-slate-300 font-medium">
            <span>MY SNAP</span>
            <span className="text-slate-600">•</span>
            <span className="text-slate-500 font-normal">Local-first Event Photo Discovery</span>
          </div>
          <div className="flex flex-wrap items-center gap-6">
            <Link href="/find" className="hover:text-slate-300 transition-colors">
              Privacy &amp; Consent
            </Link>
            <Link href="/find" className="hover:text-slate-300 transition-colors">
              Terms of Use
            </Link>
            <Link href="/admin" className="hover:text-slate-300 transition-colors">
              Admin Console
            </Link>
            <span>© {new Date().getFullYear()} MY SNAP</span>
          </div>
        </div>
      </footer>
    </div>
  );
}
