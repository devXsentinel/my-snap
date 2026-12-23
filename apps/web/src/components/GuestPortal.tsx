"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertCircle,
  ArrowRight,
  Camera,
  Check,
  CheckSquare,
  ChevronLeft,
  ChevronRight,
  Download,
  FolderDown,
  Loader2,
  Maximize2,
  RefreshCw,
  ScanFace,
  ShieldCheck,
  Square,
  Upload,
  X,
} from "lucide-react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import {
  guestApi,
  publicApi,
  resolveApiUrl,
  type PhotoMatchItem,
  type PublicEventInfo,
  type SelfieValidationResponse,
} from "@/lib/api";
import { BrandWordmark, Navbar } from "./Navbar";

type GuestStage = "welcome" | "consent" | "upload" | "searching" | "results";
type GalleryFilter = "all" | "very_high" | "selected";

type BatchDownloadState = {
  status: "idle" | "downloading" | "done" | "failed";
  done: number;
  total: number;
  mode: "folder" | "browser";
  error?: string | null;
};

export function GuestPortal({ initialSlug }: { initialSlug?: string }) {
  const reduced = useReducedMotion();
  const [events, setEvents] = useState<PublicEventInfo[]>([]);
  const [selectedSlug, setSelectedSlug] = useState<string>(initialSlug || "");
  const [eventInfo, setEventInfo] = useState<PublicEventInfo | null>(null);
  const [stage, setStage] = useState<GuestStage>(initialSlug ? "consent" : "welcome");
  const [consentChecked, setConsentChecked] = useState(false);

  const [sessionToken, setSessionToken] = useState<string>("");
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Selfie state
  const [selfieFile, setSelfieFile] = useState<File | null>(null);
  const [selfiePreview, setSelfiePreview] = useState<string | null>(null);
  const [validation, setValidation] = useState<SelfieValidationResponse | null>(null);
  const [selectedFaceIdx, setSelectedFaceIdx] = useState<number | undefined>(undefined);
  const [dragActive, setDragActive] = useState(false);
  const [cameraOpen, setCameraOpen] = useState(false);

  // Search & results
  const [jobId, setJobId] = useState<string>("");
  const [jobStatus, setJobStatus] = useState<string>("queued");
  const [matches, setMatches] = useState<PhotoMatchItem[]>([]);
  const [galleryFilter, setGalleryFilter] = useState<GalleryFilter>("all");
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [lightboxIdx, setLightboxIdx] = useState<number | null>(null);
  const [batchDownload, setBatchDownload] = useState<BatchDownloadState | null>(null);

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const cameraInputRef = useRef<HTMLInputElement | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const cameraStreamRef = useRef<MediaStream | null>(null);
  const touchStartXRef = useRef<number | null>(null);

  const stopCamera = useCallback(() => {
    if (cameraStreamRef.current) {
      cameraStreamRef.current.getTracks().forEach((track) => track.stop());
      cameraStreamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    setCameraOpen(false);
  }, []);

  useEffect(() => {
    return () => stopCamera();
  }, [stopCamera]);

  useEffect(() => {
    if (stage !== "upload") {
      stopCamera();
    }
  }, [stage, stopCamera]);

  useEffect(() => {
    if (cameraOpen && videoRef.current && cameraStreamRef.current) {
      videoRef.current.srcObject = cameraStreamRef.current;
      videoRef.current.play().catch(() => {});
    }
  }, [cameraOpen]);

  const handleOpenCamera = async () => {
    setErrorMsg(null);
    if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia) {
      setErrorMsg(
        "In-browser live camera requires HTTPS or localhost. Opening device camera picker instead."
      );
      cameraInputRef.current?.click();
      return;
    }
    try {
      stopCamera();
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "user", width: { ideal: 1280 }, height: { ideal: 960 } },
        audio: false,
      });
      setSelfieFile(null);
      setSelfiePreview(null);
      setValidation(null);
      setSelectedFaceIdx(undefined);
      cameraStreamRef.current = stream;
      setCameraOpen(true);
    } catch (err) {
      if (
        err instanceof DOMException &&
        (err.name === "NotAllowedError" || err.name === "PermissionDeniedError")
      ) {
        setErrorMsg(
          "Camera access was blocked. Allow camera permission in your browser bar or choose a photo."
        );
        return;
      }
      cameraInputRef.current?.click();
    }
  };

  const handleCaptureFrame = () => {
    const video = videoRef.current;
    if (!video || !video.videoWidth || !video.videoHeight) return;
    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    canvas.toBlob(
      (blob) => {
        if (!blob) return;
        const captured = new File([blob], "selfie-camera.jpg", { type: "image/jpeg" });
        stopCamera();
        void handleFileChosen(captured);
      },
      "image/jpeg",
      0.92
    );
  };

  useEffect(() => {
    publicApi
      .listEvents()
      .then((list) => {
        setEvents(list);
        if (!selectedSlug && list.length > 0) {
          const ready = list.find((e) => e.index_ready) || list[0];
          setSelectedSlug(ready.slug);
        }
      })
      .catch((err) => setErrorMsg(err instanceof Error ? err.message : "Failed to load events"));
  }, [selectedSlug]);

  useEffect(() => {
    if (!selectedSlug) return;
    publicApi
      .getEvent(selectedSlug)
      .then(setEventInfo)
      .catch((err) => setErrorMsg(err instanceof Error ? err.message : "Event not found"));
  }, [selectedSlug]);

  const filteredMatches = useMemo(() => {
    if (galleryFilter === "selected") {
      return matches.filter((m) => selectedIds.has(m.photo_id));
    }
    if (galleryFilter === "very_high") {
      return matches.filter((m) => m.confidence_band === "Very High");
    }
    return matches;
  }, [matches, galleryFilter, selectedIds]);

  const veryHighCount = useMemo(
    () => matches.filter((m) => m.confidence_band === "Very High").length,
    [matches]
  );

  // Keyboard navigation in lightbox
  useEffect(() => {
    if (lightboxIdx === null || filteredMatches.length === 0) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setLightboxIdx(null);
      if (e.key === "ArrowRight") {
        setLightboxIdx((i) => (i !== null ? (i + 1) % filteredMatches.length : null));
      }
      if (e.key === "ArrowLeft") {
        setLightboxIdx((i) =>
          i !== null ? (i - 1 + filteredMatches.length) % filteredMatches.length : null
        );
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [lightboxIdx, filteredMatches.length]);

  const handleConsentSubmit = async () => {
    if (!eventInfo || !consentChecked) return;
    setLoading(true);
    setErrorMsg(null);
    try {
      const ses = await guestApi.createSession(eventInfo.slug, true);
      setSessionToken(ses.token);
      setStage("upload");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Unable to start guest session");
    } finally {
      setLoading(false);
    }
  };

  const handleFileChosen = useCallback(
    async (file: File) => {
      setErrorMsg(null);
      setValidation(null);
      setSelectedFaceIdx(undefined);
      setSelfieFile(file);
      setSelfiePreview(URL.createObjectURL(file));

      if (!sessionToken) return;
      setLoading(true);
      try {
        const res = await guestApi.validateSelfie(sessionToken, file);
        setValidation(res);
        if (res.usable_faces.length === 1) {
          setSelectedFaceIdx(0);
        }
      } catch (err) {
        setErrorMsg(err instanceof Error ? err.message : "Could not validate selfie");
      } finally {
        setLoading(false);
      }
    },
    [sessionToken]
  );

  const handleStartSearch = async () => {
    if (!selfieFile || !sessionToken) return;
    setErrorMsg(null);
    setLoading(true);
    setStage("searching");
    setJobStatus("queued");

    try {
      const idem = `${selfieFile.name}-${selfieFile.size}-${selectedFaceIdx ?? 0}-${Date.now()}`;
      const submitted = await guestApi.submitSearch(sessionToken, selfieFile, selectedFaceIdx, idem);
      setJobId(submitted.job_id);
      setJobStatus(submitted.status);

      let attempts = 0;
      while (attempts < 120) {
        attempts += 1;
        const st = await guestApi.getSearchStatus(sessionToken, submitted.job_id);
        setJobStatus(st.status);
        if (st.status === "completed") {
          const res = await guestApi.getResults(sessionToken, submitted.job_id, 200, 0);
          setMatches(res.items);
          setSelectedIds(new Set());
          setGalleryFilter("all");
          setStage("results");
          return;
        }
        if (st.status === "failed") {
          setErrorMsg(st.error_message || "Face matching could not be completed.");
          setStage("upload");
          return;
        }
        await new Promise((r) => setTimeout(r, 300));
      }
      setErrorMsg("Search timed out. Please try again.");
      setStage("upload");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Search request failed");
      setStage("upload");
    } finally {
      setLoading(false);
    }
  };

  const handleDownloadSingle = async (photoId: string) => {
    try {
      const res = await guestApi.getSingleDownloadUrl(sessionToken, photoId);
      const url = resolveApiUrl(res.download_url);
      const a = document.createElement("a");
      a.href = url;
      a.download = res.filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Download failed");
    }
  };

  const handleBatchDownload = async (downloadAll: boolean) => {
    setErrorMsg(null);

    const triggerDirectLinks = async (
      items: Array<{ filename: string; download_url: string }>,
      corsNote?: string
    ) => {
      setBatchDownload({
        status: "downloading",
        done: 0,
        total: items.length,
        mode: "browser",
        error: corsNote ?? null,
      });
      for (let i = 0; i < items.length; i++) {
        const url = resolveApiUrl(items[i].download_url);
        // Use an independent hidden iframe per R2 attachment URL so consecutive downloads
        // do not cancel earlier top-level navigations before headers arrive.
        const iframe = document.createElement("iframe");
        iframe.style.display = "none";
        iframe.src = url;
        document.body.appendChild(iframe);
        setTimeout(() => iframe.remove(), 60_000);

        setBatchDownload({
          status: "downloading",
          done: i + 1,
          total: items.length,
          mode: "browser",
          error: corsNote ?? null,
        });
        if (i + 1 < items.length) {
          await new Promise((r) => setTimeout(r, 400));
        }
      }
      setBatchDownload({
        status: "done",
        done: items.length,
        total: items.length,
        mode: "browser",
        error: corsNote ?? null,
      });
    };

    try {
      const payload = downloadAll
        ? { search_job_id: jobId, download_all: true }
        : { photo_ids: Array.from(selectedIds) };
      const batch = await guestApi.getBatchDownloadUrls(sessionToken, payload);
      if (batch.items.length === 0) return;

      const win = window as Window & {
        showDirectoryPicker?: (opts?: { mode?: "readwrite" | "read" }) => Promise<FileSystemDirectoryHandle>;
      };
      if (typeof win.showDirectoryPicker === "function") {
        let dirHandle: FileSystemDirectoryHandle;
        try {
          dirHandle = await win.showDirectoryPicker({ mode: "readwrite" });
        } catch (pickErr) {
          if (pickErr instanceof DOMException && pickErr.name === "AbortError") {
            return;
          }
          throw pickErr;
        }

        setBatchDownload({
          status: "downloading",
          done: 0,
          total: batch.items.length,
          mode: "folder",
        });

        try {
          let doneCount = 0;
          let cursor = 0;
          const workerCount = Math.min(3, batch.items.length);
          await Promise.all(
            Array.from({ length: workerCount }, async () => {
              while (cursor < batch.items.length) {
                const item = batch.items[cursor++];
                const resp = await fetch(resolveApiUrl(item.download_url));
                if (!resp.ok) throw new Error(`Failed downloading ${item.filename}`);
                const fh = await dirHandle.getFileHandle(item.filename, { create: true });
                const writable = await fh.createWritable();
                if (resp.body) {
                  await resp.body.pipeTo(writable);
                } else {
                  await writable.write(await resp.blob());
                  await writable.close();
                }
                doneCount += 1;
                setBatchDownload({
                  status: "downloading",
                  done: doneCount,
                  total: batch.items.length,
                  mode: "folder",
                });
              }
            })
          );
          setBatchDownload({
            status: "done",
            done: doneCount,
            total: batch.items.length,
            mode: "folder",
          });
          return;
        } catch {
          // If R2 CORS is not enabled for this origin yet, fall back to direct signed attachment frames
          await triggerDirectLinks(
            batch.items,
            "R2 CORS not set on bucket — sent files to your default Downloads folder."
          );
          return;
        }
      }

      await triggerDirectLinks(batch.items);
    } catch (err) {
      const rawMsg = err instanceof Error ? err.message : "Batch download failed";
      const msg =
        rawMsg === "Not Found"
          ? "Download endpoint returned 404 — restart the FastAPI backend so the new /downloads/batch-urls route is active."
          : rawMsg;
      setBatchDownload((prev) => ({
        status: "failed",
        done: prev?.done ?? 0,
        total: prev?.total ?? 0,
        mode: prev?.mode ?? "browser",
        error: msg,
      }));
      setErrorMsg(msg);
    }
  };

  const toggleSelection = (photoId: string) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(photoId)) next.delete(photoId);
      else next.add(photoId);
      return next;
    });
  };

  const canSearch = useMemo(() => {
    if (!selfieFile || !validation || loading) return false;
    if (validation.status === "ready") return true;
    if (validation.status === "select_face" && selectedFaceIdx !== undefined) return true;
    return false;
  }, [selfieFile, validation, loading, selectedFaceIdx]);

  return (
    <div className="min-h-screen bg-[#F4F5F7] text-[#0B0B0D]">
      {stage !== "results" && <Navbar />}

      <main
        className={
          stage === "results"
            ? "min-h-screen"
            : "mx-auto max-w-6xl px-4 sm:px-8 pt-24 pb-20"
        }
      >
        {errorMsg && (
          <div
            className={`${
              stage === "results" ? "mx-6 mt-6" : "mb-6"
            } flex items-start gap-3 border border-[#E11D48] bg-rose-50 p-4 text-xs font-mono text-rose-900`}
          >
            <AlertCircle className="h-4 w-4 text-[#E11D48] shrink-0 mt-0.5" />
            <div className="flex-1">{errorMsg}</div>
            <button
              type="button"
              onClick={() => setErrorMsg(null)}
              className="text-rose-700 hover:text-rose-950 cursor-pointer"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        )}

        {stage !== "results" && (
          <div className="mb-6 border border-[#18181B] bg-white px-4 py-3">
            <div className="grid grid-cols-4 gap-2 text-[10px] font-mono uppercase tracking-wider">
              {[
                { key: "welcome", label: "01 Event" },
                { key: "consent", label: "02 Consent" },
                { key: "upload", label: "03 Selfie" },
                { key: "searching", label: "04 Scan" },
              ].map((s, idx) => {
                const order = ["welcome", "consent", "upload", "searching", "results"];
                const currentIdx = order.indexOf(stage);
                const active = currentIdx === idx;
                const done = currentIdx > idx;
                return (
                  <div key={s.key} className="space-y-1.5">
                    <div
                      className={`truncate ${
                        active
                          ? "text-[#2F5BFF] font-bold"
                          : done
                          ? "text-[#0B0B0D] font-semibold"
                          : "text-[#52525B]"
                      }`}
                    >
                      {s.label}
                    </div>
                    <div className="h-1 w-full bg-[#E4E4E7] overflow-hidden">
                      <motion.div
                        initial={false}
                        animate={{ width: done || active ? "100%" : "0%" }}
                        transition={{ duration: 0.3, ease: [0.16, 1, 0.3, 1] }}
                        className={`h-full ${done ? "bg-[#0B0B0D]" : "bg-[#2F5BFF]"}`}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        <AnimatePresence mode="wait">
          {/* STAGE 1: SCREEN 02 — ARCHITECTURAL EVENTS DIRECTORY */}
          {stage === "welcome" && (
            <motion.section
              key="welcome"
              initial={reduced ? undefined : { opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              className="border border-[#18181B] bg-white"
            >
              <div className="border-b border-[#18181B] px-6 py-4 flex items-center justify-between bg-[#FAFAFA]">
                <span className="text-[11px] font-mono font-semibold uppercase tracking-[0.16em] text-[#52525B]">
                  02 // EVENTS INDEX
                </span>
                <span className="text-[11px] font-mono text-[#0B0B0D]">
                  {events.length} PUBLISHED
                </span>
              </div>

              <div className="p-6 sm:p-10">
                <h1 className="font-display text-3xl sm:text-5xl font-bold uppercase tracking-tight text-[#0B0B0D] mb-2">
                  Verify Access &amp; Select Event
                </h1>
                <p className="text-sm text-[#52525B] mb-8 max-w-xl">
                  Select an indexed event gallery below to review the privacy terms and scan your selfie.
                </p>

                {events.length === 0 ? (
                  <div className="border border-dashed border-[#D4D4D8] bg-[#FAFAFA] p-10 text-center text-xs font-mono text-[#52525B]">
                    NO EVENTS PUBLISHED YET. INDEX AN EVENT &amp; SYNC CLOUD TO ENABLE GUEST SEARCH.
                  </div>
                ) : (
                  <div className="border border-[#18181B] divide-y divide-[#E4E4E7] mb-8">
                    <div className="hidden sm:grid grid-cols-12 px-4 py-2.5 bg-[#F4F5F7] text-[10px] font-mono font-semibold uppercase tracking-wider text-[#52525B]">
                      <div className="col-span-1">NO.</div>
                      <div className="col-span-6">EVENT &amp; GALLERY SLUG</div>
                      <div className="col-span-3">PHOTOS</div>
                      <div className="col-span-2 text-right">STATUS</div>
                    </div>

                    {events.map((ev, idx) => {
                      const active = selectedSlug === ev.slug;
                      return (
                        <button
                          key={ev.id}
                          type="button"
                          onClick={() => setSelectedSlug(ev.slug)}
                          className={`w-full text-left grid grid-cols-1 sm:grid-cols-12 items-center gap-2 px-4 py-4 transition-colors cursor-pointer ${
                            active ? "bg-[#0B0B0D] text-white" : "bg-white hover:bg-[#F4F5F7]"
                          }`}
                        >
                          <div className="sm:col-span-1 text-xs font-mono opacity-60">
                            {String(idx + 1).padStart(2, "0")}
                          </div>
                          <div className="sm:col-span-6">
                            <div className="font-display font-bold uppercase tracking-tight text-base">
                              {ev.name}
                            </div>
                            <div
                              className={`text-xs font-mono mt-0.5 ${
                                active ? "text-zinc-400" : "text-[#52525B]"
                              }`}
                            >
                              /{ev.slug} • {ev.event_date}
                            </div>
                          </div>
                          <div className="sm:col-span-3 text-xs font-mono">
                            {ev.photo_count.toLocaleString()} PHOTOS
                          </div>
                          <div className="sm:col-span-2 sm:text-right">
                            <span
                              className={`inline-block rounded-full px-3 py-1 text-[10px] font-mono font-bold uppercase ${
                                ev.index_ready
                                  ? "bg-[#22C55E] text-[#0B0B0D]"
                                  : "bg-amber-200 text-amber-950"
                              }`}
                            >
                              {ev.index_ready ? "READY" : ev.status}
                            </span>
                          </div>
                        </button>
                      );
                    })}
                  </div>
                )}

                <div className="flex justify-end">
                  <button
                    type="button"
                    disabled={!eventInfo || !eventInfo.index_ready}
                    onClick={() => setStage("consent")}
                    className="inline-flex items-center gap-2 rounded-full bg-[#2F5BFF] px-7 py-3.5 text-xs font-mono font-semibold uppercase tracking-wider text-white transition-colors hover:bg-[#1D46E8] disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer"
                  >
                    Continue to Consent
                    <ArrowRight className="h-4 w-4" />
                  </button>
                </div>
              </div>
            </motion.section>
          )}

          {/* STAGE 2: SCREEN 02 — BIOMETRIC CONSENT */}
          {stage === "consent" && (
            <motion.section
              key="consent"
              initial={reduced ? undefined : { opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              className="border border-[#18181B] bg-white grid grid-cols-1 lg:grid-cols-12"
            >
              <div className="lg:col-span-5 bg-[#0B0B0D] text-white p-8 sm:p-10 flex flex-col justify-between">
                <div>
                  <div className="inline-flex items-center gap-2 rounded-full bg-[#22C55E] px-3 py-1 text-[10px] font-mono font-bold uppercase text-[#0B0B0D] mb-6">
                    <ShieldCheck className="h-3.5 w-3.5" />
                    ZERO-STORAGE PRIVACY
                  </div>
                  <p className="text-[11px] font-mono uppercase tracking-[0.16em] text-zinc-400 mb-2">
                    EVENT SELECTED
                  </p>
                  <h1 className="font-display text-3xl font-bold uppercase tracking-tight mb-4">
                    {eventInfo?.name || "Event Gallery"}
                  </h1>
                  <p className="text-sm leading-relaxed text-zinc-300">
                    {eventInfo?.privacy_notice ||
                      "Your selfie is used strictly for one-time facial vector matching in this isolated event archive and purged immediately."}
                  </p>
                </div>

                <ul className="mt-8 pt-6 border-t border-white/15 space-y-2.5 text-xs font-mono text-zinc-300">
                  <li>01 // One-time descriptor extraction</li>
                  <li>02 // Zero retention of guest selfie image</li>
                  <li>03 // Event-isolated 24h access session</li>
                </ul>
              </div>

              <div className="lg:col-span-7 p-8 sm:p-10 flex flex-col justify-between">
                <div>
                  <div className="text-[11px] font-mono uppercase tracking-[0.16em] text-[#2F5BFF] font-semibold mb-2">
                    CONSENT VERIFICATION
                  </div>
                  <h2 className="font-display text-2xl font-bold uppercase tracking-tight text-[#0B0B0D] mb-6">
                    Confirm Biometric Scan Authorization
                  </h2>

                  <label className="flex items-start gap-3.5 border border-[#18181B] bg-[#FAFAFA] p-5 mb-6 cursor-pointer hover:bg-[#F4F5F7]">
                    <input
                      type="checkbox"
                      checked={consentChecked}
                      onChange={(e) => setConsentChecked(e.target.checked)}
                      className="mt-1 h-4 w-4 accent-[#2F5BFF]"
                    />
                    <span className="text-sm text-[#0B0B0D] leading-relaxed">
                      I understand and explicitly consent to temporary facial matching for{" "}
                      <strong>{eventInfo?.name || "this event"}</strong> to locate my photographs.
                    </span>
                  </label>
                </div>

                <div className="flex flex-wrap items-center gap-3">
                  {!initialSlug && (
                    <button
                      type="button"
                      onClick={() => setStage("welcome")}
                      className="rounded-full border border-[#18181B] px-5 py-3 text-xs font-mono font-semibold uppercase tracking-wider text-[#0B0B0D] hover:bg-[#F4F5F7] cursor-pointer"
                    >
                      Back
                    </button>
                  )}
                  <button
                    type="button"
                    disabled={!consentChecked || loading || !eventInfo}
                    onClick={handleConsentSubmit}
                    className="flex-1 inline-flex items-center justify-center gap-2 rounded-full bg-[#2F5BFF] px-7 py-3.5 text-xs font-mono font-semibold uppercase tracking-wider text-white hover:bg-[#1D46E8] disabled:opacity-40 cursor-pointer"
                  >
                    {loading && <Loader2 className="h-4 w-4 animate-spin" />}
                    Continue to Scan
                    <ArrowRight className="h-4 w-4" />
                  </button>
                </div>
              </div>
            </motion.section>
          )}

          {/* STAGE 3: SCREEN 03 — BLACK/WHITE SPLIT SELFIE SCAN UI */}
          {stage === "upload" && (
            <motion.section
              key="upload"
              initial={reduced ? undefined : { opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              className="border border-[#18181B] bg-white grid grid-cols-1 lg:grid-cols-12"
            >
              {/* LEFT BLACK ARCHITECTURAL RAIL (BELOW SCANNER ON MOBILE, LEFT ON DESKTOP) */}
              <div className="order-2 lg:order-1 lg:col-span-5 bg-[#0B0B0D] text-white p-5 sm:p-10 flex flex-col justify-between gap-5 sm:gap-6">
                <div>
                  <div className="text-[11px] font-mono uppercase tracking-[0.16em] text-zinc-400 mb-2 sm:mb-3">
                    STEP 03 // BIOMETRIC SCAN
                  </div>
                  <h1 className="font-display text-2xl sm:text-4xl font-bold uppercase tracking-tight leading-[1.02] mb-4 sm:mb-5">
                    Align Your Face Within the Bounds
                  </h1>
                  <span className="inline-flex items-center gap-2 rounded-full bg-[#22C55E] px-3 py-1 text-[10px] font-mono font-bold uppercase text-[#0B0B0D]">
                    <span className="h-1.5 w-1.5 rounded-full bg-[#0B0B0D]" />
                    ZERO-STORAGE PRIVACY
                  </span>

                  <p className="text-xs leading-relaxed text-zinc-400 mt-4 sm:mt-5">
                    Use good front lighting without heavy sunglasses or masks. Multi-face selfies let you tap your exact face before scanning.
                  </p>
                </div>

                <div className="grid grid-cols-2 lg:grid-cols-1 gap-2.5 sm:gap-3">
                  <button
                    type="button"
                    onClick={handleOpenCamera}
                    className="w-full inline-flex items-center justify-center gap-2 rounded-full bg-[#2F5BFF] px-4 py-3 text-xs font-mono font-semibold uppercase tracking-wider text-white hover:bg-[#1D46E8] active:scale-[0.98] transition cursor-pointer min-h-[46px]"
                  >
                    <Camera className="h-4 w-4 shrink-0" />
                    <span className="truncate">{cameraOpen ? "Restart" : "Take Selfie"}</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      stopCamera();
                      fileInputRef.current?.click();
                    }}
                    className="w-full inline-flex items-center justify-center gap-2 rounded-full border border-white/25 bg-white/5 px-4 py-3 text-xs font-mono font-semibold uppercase tracking-wider text-white hover:bg-white/10 active:scale-[0.98] transition cursor-pointer min-h-[46px]"
                  >
                    <Upload className="h-4 w-4 shrink-0" />
                    <span className="truncate">Choose Photo</span>
                  </button>
                  {(selfiePreview || cameraOpen) && (
                    <button
                      type="button"
                      onClick={() => {
                        stopCamera();
                        setSelfieFile(null);
                        setSelfiePreview(null);
                        setValidation(null);
                        setSelectedFaceIdx(undefined);
                      }}
                      className="col-span-2 lg:col-span-1 w-full inline-flex items-center justify-center gap-1.5 pt-2 text-[11px] font-mono uppercase tracking-wider text-zinc-400 hover:text-white cursor-pointer min-h-[40px]"
                    >
                      <RefreshCw className="h-3 w-3" />
                      Clear &amp; Retake
                    </button>
                  )}
                </div>

                <input
                  ref={cameraInputRef}
                  type="file"
                  accept="image/*"
                  capture="user"
                  className="hidden"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) handleFileChosen(f);
                  }}
                />
                <input
                  ref={fileInputRef}
                  type="file"
                  accept="image/*"
                  className="hidden"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) handleFileChosen(f);
                  }}
                />
              </div>

              {/* RIGHT WHITE SCANNER WORKSPACE (FIRST ON MOBILE SO CAMERA/DROPZONE IS IMMEDIATELY VISIBLE) */}
              <div className="order-1 lg:order-2 lg:col-span-7 p-5 sm:p-10 flex flex-col justify-between bg-white">
                {cameraOpen ? (
                  <div className="space-y-5">
                    <div className="relative border border-[#18181B] bg-[#0B0B0D] aspect-[4/3] overflow-hidden">
                      <video
                        ref={videoRef}
                        autoPlay
                        playsInline
                        muted
                        className="h-full w-full object-cover -scale-x-100"
                      />
                      {/* Framing reticle */}
                      <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
                        <div className="h-56 w-44 sm:h-64 sm:w-52 border-2 border-[#2F5BFF] relative">
                          <span className="absolute -top-6 left-0 bg-[#2F5BFF] px-2 py-0.5 text-[10px] font-mono font-bold uppercase text-white">
                            LIVE CAMERA // CENTER FACE
                          </span>
                        </div>
                      </div>
                    </div>

                    <div className="flex items-center gap-3">
                      <button
                        type="button"
                        onClick={handleCaptureFrame}
                        className="flex-1 inline-flex items-center justify-center gap-2 rounded-full bg-[#2F5BFF] py-3.5 text-xs font-mono font-semibold uppercase tracking-wider text-white hover:bg-[#1D46E8] cursor-pointer"
                      >
                        <Camera className="h-4 w-4" />
                        Capture Selfie
                      </button>
                      <button
                        type="button"
                        onClick={stopCamera}
                        className="rounded-full border border-[#18181B] px-5 py-3.5 text-xs font-mono font-semibold uppercase tracking-wider text-[#0B0B0D] hover:bg-[#F4F5F7] cursor-pointer"
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                ) : !selfiePreview ? (
                  <div
                    onDragOver={(e) => {
                      e.preventDefault();
                      setDragActive(true);
                    }}
                    onDragLeave={() => setDragActive(false)}
                    onDrop={(e) => {
                      e.preventDefault();
                      setDragActive(false);
                      const f = e.dataTransfer.files?.[0];
                      if (f) handleFileChosen(f);
                    }}
                    onClick={() => fileInputRef.current?.click()}
                    className={`flex-1 min-h-[340px] border-2 border-dashed flex flex-col items-center justify-center p-8 text-center transition-colors cursor-pointer ${
                      dragActive
                        ? "border-[#2F5BFF] bg-blue-50/60"
                        : "border-[#D4D4D8] bg-[#FAFAFA] hover:border-[#18181B]"
                    }`}
                  >
                    <div className="h-14 w-14 border border-[#18181B] bg-white flex items-center justify-center mb-4">
                      <ScanFace className="h-6 w-6 text-[#2F5BFF]" />
                    </div>
                    <p className="font-display text-lg font-bold uppercase tracking-tight mb-1">
                      Drop Selfie or Click to Upload
                    </p>
                    <p className="text-xs font-mono text-[#52525B]">
                      JPEG / PNG / WEBP • MAX 10 MB
                    </p>
                  </div>
                ) : (
                  <div className="space-y-5">
                    <div className="relative border border-[#18181B] bg-[#0B0B0D] overflow-hidden">
                      <img
                        src={selfiePreview}
                        alt="Selfie preview"
                        className="w-full h-auto max-h-[360px] object-contain mx-auto"
                      />
                      {validation &&
                        validation.image_width > 0 &&
                        validation.usable_faces.map((face) => {
                          const leftPct = (face.bbox.x / validation.image_width) * 100;
                          const topPct = (face.bbox.y / validation.image_height) * 100;
                          const widthPct = (face.bbox.width / validation.image_width) * 100;
                          const heightPct = (face.bbox.height / validation.image_height) * 100;
                          const active = selectedFaceIdx === face.index;
                          return (
                            <button
                              key={face.index}
                              type="button"
                              onClick={() => setSelectedFaceIdx(face.index)}
                              style={{
                                left: `${leftPct}%`,
                                top: `${topPct}%`,
                                width: `${widthPct}%`,
                                height: `${heightPct}%`,
                              }}
                              className={`absolute border-2 transition-all cursor-pointer ${
                                active
                                  ? "border-[#2F5BFF] bg-[#2F5BFF]/10"
                                  : "border-white/75 hover:border-[#2F5BFF]"
                              }`}
                            >
                              <span className="absolute -top-6 left-0 bg-[#2F5BFF] px-1.5 py-0.5 text-[10px] font-mono font-bold text-white">
                                FACE #{face.index + 1}
                              </span>
                            </button>
                          );
                        })}
                    </div>

                    {loading && !validation ? (
                      <div className="flex items-center gap-2.5 border border-[#E4E4E7] bg-[#FAFAFA] p-4 text-xs font-mono">
                        <Loader2 className="h-4 w-4 animate-spin text-[#2F5BFF]" />
                        CHECKING FACE CLARITY &amp; ALIGNMENT...
                      </div>
                    ) : validation ? (
                      <div
                        className={`border p-4 text-xs font-mono flex items-start justify-between gap-4 ${
                          validation.status === "ready"
                            ? "border-[#16A34A] bg-emerald-50 text-emerald-950"
                            : validation.status === "select_face"
                            ? "border-amber-500 bg-amber-50 text-amber-950"
                            : "border-rose-500 bg-rose-50 text-rose-950"
                        }`}
                      >
                        <div>
                          <div className="font-bold uppercase mb-1">
                            {validation.status === "ready"
                              ? "FACIAL MAP // READY"
                              : validation.status === "select_face"
                              ? "MULTIPLE FACES DETECTED — SELECT YOURS"
                              : "SELFIE NEEDS ATTENTION"}
                          </div>
                          <div>{validation.message}</div>
                        </div>
                        {validation.status === "ready" && (
                          <span className="shrink-0 rounded-full bg-[#22C55E] px-3 py-1 text-[10px] font-bold uppercase text-[#0B0B0D]">
                            ID VERIFIED
                          </span>
                        )}
                      </div>
                    ) : null}

                    {validation?.status === "select_face" && (
                      <div className="flex flex-wrap gap-2">
                        {validation.usable_faces.map((f) => (
                          <button
                            key={f.index}
                            type="button"
                            onClick={() => setSelectedFaceIdx(f.index)}
                            className={`px-3.5 py-1.5 text-xs font-mono font-semibold border cursor-pointer ${
                              selectedFaceIdx === f.index
                                ? "border-[#2F5BFF] bg-[#2F5BFF] text-white"
                                : "border-[#18181B] bg-white text-[#0B0B0D]"
                            }`}
                          >
                            SELECT FACE #{f.index + 1}
                          </button>
                        ))}
                      </div>
                    )}

                    <button
                      type="button"
                      disabled={!canSearch}
                      onClick={handleStartSearch}
                      className="w-full inline-flex items-center justify-center gap-2 rounded-full bg-[#2F5BFF] py-3.5 text-xs font-mono font-semibold uppercase tracking-wider text-white transition hover:bg-[#1D46E8] disabled:opacity-40 cursor-pointer"
                    >
                      Find My Photos
                      <ArrowRight className="h-4 w-4" />
                    </button>
                  </div>
                )}
              </div>
            </motion.section>
          )}

          {/* STAGE 4: SEARCHING */}
          {stage === "searching" && (
            <motion.section
              key="searching"
              initial={reduced ? undefined : { opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="mx-auto max-w-lg border border-[#18181B] bg-white p-10 text-center"
            >
              <div className="relative mx-auto mb-7 h-24 w-24 border-2 border-[#18181B] flex items-center justify-center bg-[#FAFAFA]">
                <ScanFace className="h-10 w-10 text-[#2F5BFF]" />
                {!reduced && (
                  <motion.div
                    animate={{ y: ["-40%", "40%", "-40%"] }}
                    transition={{ duration: 1.8, repeat: Infinity, ease: "easeInOut" }}
                    className="absolute inset-x-1 h-0.5 bg-[#2F5BFF]"
                  />
                )}
              </div>
              <h2 className="font-display text-2xl font-bold uppercase tracking-tight mb-2">
                Scanning Event Index
              </h2>
              <p className="text-sm text-[#52525B] mb-6">
                Matching your facial descriptor across <strong>{eventInfo?.name}</strong>...
              </p>
              <span className="inline-flex items-center gap-2 border border-[#18181B] bg-[#0B0B0D] text-white px-4 py-1.5 text-xs font-mono uppercase">
                <Loader2 className="h-3.5 w-3.5 animate-spin text-[#2F5BFF]" />
                STATUS: {jobStatus}
              </span>
            </motion.section>
          )}

          {/* STAGE 5: SCREEN 04 — NEO-SWISS SPLIT GALLERY (BLACK LEFT RAIL + WHITE GRID) */}
          {stage === "results" && (
            <motion.section
              key="results"
              initial={reduced ? undefined : { opacity: 0 }}
              animate={{ opacity: 1 }}
              className="min-h-screen flex flex-col lg:flex-row bg-white"
            >
              {/* LEFT STICKY JET-BLACK ACTION RAIL (COMPACT HEADER ON MOBILE, FULL RAIL ON DESKTOP) */}
              <aside className="lg:w-72 xl:w-80 shrink-0 bg-[#0B0B0D] text-white border-b lg:border-b-0 lg:border-r border-[#18181B] p-4 sm:p-6 flex flex-col justify-between gap-4 lg:gap-6 lg:sticky lg:top-0 lg:h-screen">
                <div className="space-y-4 lg:space-y-6">
                  <div className="flex items-center justify-between">
                    <a href="/" className="cursor-pointer">
                      <BrandWordmark dark />
                    </a>
                    <span className="text-[10px] font-mono uppercase text-zinc-400">
                      {matches.length} MATCHES
                    </span>
                  </div>

                  <div className="border-t border-white/15 pt-3 lg:pt-5 flex lg:block items-center justify-between gap-3">
                    <div>
                      <div className="text-[10px] font-mono uppercase tracking-[0.16em] text-zinc-400 mb-0.5">
                        EVENT ARCHIVE
                      </div>
                      <h1 className="font-display text-lg lg:text-xl font-bold uppercase tracking-tight">
                        {eventInfo?.name}
                      </h1>
                    </div>
                    <button
                      type="button"
                      onClick={() => setStage("upload")}
                      className="lg:hidden inline-flex items-center gap-1.5 border border-white/25 px-3 py-2 text-[10px] font-mono uppercase text-white cursor-pointer"
                    >
                      <RefreshCw className="h-3 w-3" />
                      New Selfie
                    </button>
                  </div>

                  {selfiePreview && (
                    <div className="hidden lg:flex items-center gap-3 border border-white/20 bg-white/[0.03] p-2.5">
                      <img
                        src={selfiePreview}
                        alt="Guest reference"
                        className="h-12 w-12 object-cover border border-[#2F5BFF]"
                      />
                      <div>
                        <span className="inline-block rounded-full bg-[#22C55E] px-2 py-0.5 text-[9px] font-mono font-bold uppercase text-[#0B0B0D]">
                          ID VERIFIED
                        </span>
                        <div className="text-[11px] font-mono text-zinc-400 mt-1">
                          Selfie auto-purged
                        </div>
                      </div>
                    </div>
                  )}

                  {matches.length > 0 && (
                    <div className="hidden lg:block space-y-2.5">
                      <button
                        type="button"
                        disabled={batchDownload?.status === "downloading"}
                        onClick={() => handleBatchDownload(true)}
                        className="w-full inline-flex items-center justify-center gap-2 rounded-full bg-[#2F5BFF] px-4 py-3 text-xs font-mono font-semibold uppercase tracking-wider text-white hover:bg-[#1D46E8] disabled:opacity-50 cursor-pointer"
                      >
                        <Download className="h-3.5 w-3.5" />
                        Save All {matches.length} Originals
                      </button>

                      {selectedIds.size > 0 && (
                        <button
                          type="button"
                          disabled={batchDownload?.status === "downloading"}
                          onClick={() => handleBatchDownload(false)}
                          className="w-full inline-flex items-center justify-center gap-2 rounded-full border border-white/30 bg-white/10 px-4 py-2.5 text-xs font-mono font-semibold uppercase tracking-wider text-white hover:bg-white/20 disabled:opacity-50 cursor-pointer"
                        >
                          <FolderDown className="h-3.5 w-3.5" />
                          Save Selected ({selectedIds.size})
                        </button>
                      )}

                      <div className="grid grid-cols-2 gap-2 pt-1">
                        <button
                          type="button"
                          onClick={() => {
                            if (selectedIds.size === matches.length) {
                              setSelectedIds(new Set());
                            } else {
                              setSelectedIds(new Set(matches.map((m) => m.photo_id)));
                            }
                          }}
                          className="inline-flex items-center justify-center gap-1.5 border border-white/20 px-3 py-2 text-[11px] font-mono uppercase text-zinc-300 hover:bg-white/10 cursor-pointer"
                        >
                          {selectedIds.size === matches.length ? (
                            <CheckSquare className="h-3.5 w-3.5 text-[#2F5BFF]" />
                          ) : (
                            <Square className="h-3.5 w-3.5" />
                          )}
                          {selectedIds.size === matches.length ? "Clear" : "Select All"}
                        </button>
                        <button
                          type="button"
                          onClick={() => setStage("upload")}
                          className="inline-flex items-center justify-center gap-1.5 border border-white/20 px-3 py-2 text-[11px] font-mono uppercase text-zinc-300 hover:bg-white/10 cursor-pointer"
                        >
                          <RefreshCw className="h-3.5 w-3.5" />
                          New Selfie
                        </button>
                      </div>
                    </div>
                  )}
                </div>

                {/* Live Direct R2 Save Telemetry in Sidebar */}
                {batchDownload && batchDownload.status !== "idle" ? (
                  <div className="border border-white/20 bg-white/[0.04] p-3.5 text-xs font-mono space-y-2">
                    <div className="flex items-center justify-between">
                      <span
                        className={`uppercase ${
                          batchDownload.status === "failed" ? "text-rose-400" : "text-[#4ADE80]"
                        }`}
                      >
                        {batchDownload.status === "done"
                          ? "SAVED DIRECTLY"
                          : batchDownload.status === "failed"
                          ? "SAVE FAILED"
                          : "SAVING ORIGINALS"}
                      </span>
                      {batchDownload.total > 0 && (
                        <span>
                          {batchDownload.done}/{batchDownload.total}
                        </span>
                      )}
                    </div>
                    {batchDownload.total > 0 && (
                      <div className="h-1.5 w-full bg-white/10 overflow-hidden">
                        <div
                          className={`h-full transition-all ${
                            batchDownload.status === "failed" ? "bg-rose-500" : "bg-[#2F5BFF]"
                          }`}
                          style={{
                            width: `${Math.round((batchDownload.done / batchDownload.total) * 100)}%`,
                          }}
                        />
                      </div>
                    )}
                    {batchDownload.error && (
                      <div
                        className={`text-[11px] leading-snug ${
                          batchDownload.status === "failed" ? "text-rose-300" : "text-amber-300"
                        }`}
                      >
                        {batchDownload.error}
                      </div>
                    )}
                  </div>
                ) : (
                  <div className="border-t border-white/15 pt-4 text-[10px] font-mono uppercase tracking-wider text-zinc-500">
                    DIRECT R2 DELIVERY • ZERO ZIP DELAY
                  </div>
                )}
              </aside>

              {/* RIGHT WHITE ARCHITECTURAL GALLERY WORKSPACE */}
              <div className="flex-1 min-w-0 bg-white pb-24 lg:pb-0">
                {/* Filter Tabs Header */}
                <div className="sticky top-0 z-20 bg-white/95 backdrop-blur-sm border-b border-[#18181B] px-4 sm:px-8 h-14 sm:h-16 flex items-center justify-between gap-3">
                  <div className="flex items-center gap-1.5 sm:gap-2 overflow-x-auto">
                    {(
                      [
                        { id: "all", label: `ALL (${matches.length})` },
                        { id: "very_high", label: `VERY HIGH (${veryHighCount})` },
                        { id: "selected", label: `SELECTED (${selectedIds.size})` },
                      ] as const
                    ).map((tab) => {
                      const active = galleryFilter === tab.id;
                      return (
                        <button
                          key={tab.id}
                          type="button"
                          onClick={() => setGalleryFilter(tab.id)}
                          className={`relative px-3.5 py-2 text-[11px] font-mono font-semibold uppercase tracking-wider transition-colors whitespace-nowrap cursor-pointer min-h-[36px] ${
                            active
                              ? "text-white"
                              : "text-[#52525B] hover:text-[#0B0B0D]"
                          }`}
                        >
                          {active && (
                            <motion.span
                              layoutId="gallery-filter-pill"
                              transition={{ type: "spring", stiffness: 420, damping: 32 }}
                              className="absolute inset-0 bg-[#2F5BFF]"
                            />
                          )}
                          <span className="relative z-10">{tab.label}</span>
                        </button>
                      );
                    })}
                  </div>

                  {matches.length > 0 && (
                    <button
                      type="button"
                      onClick={() => {
                        if (selectedIds.size === matches.length) {
                          setSelectedIds(new Set());
                        } else {
                          setSelectedIds(new Set(matches.map((m) => m.photo_id)));
                        }
                      }}
                      className="lg:hidden shrink-0 inline-flex items-center gap-1 border border-[#18181B] px-2.5 py-1.5 text-[10px] font-mono font-semibold uppercase cursor-pointer"
                    >
                      {selectedIds.size === matches.length ? "Clear" : "Select All"}
                    </button>
                  )}

                  {matches.length === 0 && (
                    <button
                      type="button"
                      onClick={() => setStage("upload")}
                      className="rounded-full bg-[#2F5BFF] px-4 py-1.5 text-[11px] font-mono uppercase text-white cursor-pointer"
                    >
                      Try Another Selfie
                    </button>
                  )}
                </div>

                <div className="p-4 sm:p-8">
                  {filteredMatches.length === 0 ? (
                    <div className="border border-dashed border-[#D4D4D8] bg-[#FAFAFA] p-12 text-center">
                      <p className="font-display text-xl font-bold uppercase text-[#0B0B0D] mb-2">
                        {matches.length === 0
                          ? "No Matching Photographs Found"
                          : "No Photographs in This Filter"}
                      </p>
                      <p className="text-sm text-[#52525B] max-w-md mx-auto mb-6">
                        {matches.length === 0
                          ? "Try another well-lit selfie facing the camera cleanly."
                          : "Switch back to ALL to inspect your matched photographs."}
                      </p>
                      {matches.length === 0 ? (
                        <button
                          type="button"
                          onClick={() => setStage("upload")}
                          className="rounded-full bg-[#2F5BFF] px-6 py-2.5 text-xs font-mono font-semibold uppercase text-white cursor-pointer"
                        >
                          Upload New Selfie
                        </button>
                      ) : (
                        <button
                          type="button"
                          onClick={() => setGalleryFilter("all")}
                          className="rounded-full border border-[#18181B] px-5 py-2 text-xs font-mono font-semibold uppercase cursor-pointer"
                        >
                          Show All Matches
                        </button>
                      )}
                    </div>
                  ) : (
                    <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-4 sm:gap-5">
                      {filteredMatches.map((item, idx) => {
                        const checked = selectedIds.has(item.photo_id);
                        const thumbSrc = item.thumbnail_url ? resolveApiUrl(item.thumbnail_url) : "";
                        return (
                          <motion.div
                            key={item.photo_id}
                            initial={reduced ? undefined : { opacity: 0, y: 12 }}
                            animate={{ opacity: 1, y: 0 }}
                            transition={{
                              duration: 0.35,
                              delay: Math.min(idx * 0.035, 0.28),
                              ease: [0.16, 1, 0.3, 1],
                            }}
                            className={`border bg-white group transition-all ${
                              checked
                                ? "border-[#2F5BFF] ring-2 ring-[#2F5BFF]"
                                : "border-[#18181B]/20 hover:border-[#18181B]"
                            }`}
                          >
                            <div className="relative aspect-[4/3] bg-[#F4F5F7] overflow-hidden border-b border-[#E4E4E7]">
                              {thumbSrc ? (
                                <img
                                  src={thumbSrc}
                                  alt={item.filename}
                                  loading="lazy"
                                  onClick={() => setLightboxIdx(idx)}
                                  className="h-full w-full object-cover cursor-pointer transition-transform duration-300 group-hover:scale-[1.02]"
                                />
                              ) : (
                                <div className="h-full flex items-center justify-center text-xs font-mono text-[#52525B]">
                                  {item.filename}
                                </div>
                              )}

                              {/* Neo-Swiss Top-Left Match Stamp */}
                              <span className="absolute top-2.5 left-2.5 bg-[#0B0B0D] px-2 py-0.5 text-[10px] font-mono font-bold uppercase text-white">
                                MATCH {String(idx + 1).padStart(2, "0")}
                              </span>

                              {/* Top-Right Selection Checkbox (40px touch target) */}
                              <button
                                type="button"
                                onClick={() => toggleSelection(item.photo_id)}
                                aria-label={`Select ${item.filename}`}
                                className={`absolute top-2 right-2 h-8 w-8 flex items-center justify-center border transition-colors cursor-pointer ${
                                  checked
                                    ? "bg-[#2F5BFF] border-[#2F5BFF] text-white"
                                    : "bg-white/95 border-[#18181B] text-transparent hover:bg-white"
                                }`}
                              >
                                <Check className="h-4 w-4" />
                              </button>
                            </div>

                            {/* Crisp Structural Card Footer */}
                            <div className="p-3 flex items-center justify-between gap-2">
                              <div className="min-w-0">
                                <div className="text-[11px] font-mono font-semibold text-[#0B0B0D] truncate">
                                  {item.filename}
                                </div>
                                <div className="text-[10px] font-mono uppercase text-[#52525B] mt-0.5">
                                  {item.confidence_band} Confidence
                                </div>
                              </div>

                              <div className="flex items-center gap-1.5 shrink-0">
                                <button
                                  type="button"
                                  onClick={() => setLightboxIdx(idx)}
                                  aria-label="Full screen"
                                  className="h-9 w-9 border border-[#D4D4D8] hover:border-[#18181B] flex items-center justify-center text-[#0B0B0D] active:scale-95 transition cursor-pointer"
                                >
                                  <Maximize2 className="h-4 w-4" />
                                </button>
                                <button
                                  type="button"
                                  onClick={() => handleDownloadSingle(item.photo_id)}
                                  aria-label="Download original"
                                  className="h-9 w-9 bg-[#2F5BFF] hover:bg-[#1D46E8] flex items-center justify-center text-white active:scale-95 transition cursor-pointer"
                                >
                                  <Download className="h-4 w-4" />
                                </button>
                              </div>
                            </div>
                          </motion.div>
                        );
                      })}
                    </div>
                  )}
                </div>
              </div>

              {/* STICKY MOBILE BOTTOM ACTION DOCK */}
              {matches.length > 0 && (
                <div className="lg:hidden fixed bottom-0 inset-x-0 z-30 bg-[#0B0B0D]/95 backdrop-blur-md border-t border-white/15 px-4 py-3 flex items-center gap-2.5">
                  <button
                    type="button"
                    disabled={batchDownload?.status === "downloading"}
                    onClick={() => handleBatchDownload(true)}
                    className="flex-1 inline-flex items-center justify-center gap-2 rounded-full bg-[#2F5BFF] py-3 px-4 text-[11px] font-mono font-semibold uppercase tracking-wider text-white active:scale-[0.98] disabled:opacity-50 cursor-pointer"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Save All ({matches.length})
                  </button>
                  {selectedIds.size > 0 && (
                    <button
                      type="button"
                      disabled={batchDownload?.status === "downloading"}
                      onClick={() => handleBatchDownload(false)}
                      className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-full border border-white/30 bg-white/10 py-3 px-4 text-[11px] font-mono font-semibold uppercase tracking-wider text-white active:scale-[0.98] disabled:opacity-50 cursor-pointer"
                    >
                      <FolderDown className="h-3.5 w-3.5" />
                      Selected ({selectedIds.size})
                    </button>
                  )}
                </div>
              )}
            </motion.section>
          )}
        </AnimatePresence>
      </main>

      {/* FULLSCREEN SWIPE-ENABLED LIGHTBOX */}
      <AnimatePresence>
        {lightboxIdx !== null && filteredMatches[lightboxIdx] && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onTouchStart={(e) => {
              touchStartXRef.current = e.touches[0]?.clientX ?? null;
            }}
            onTouchEnd={(e) => {
              const startX = touchStartXRef.current;
              const endX = e.changedTouches[0]?.clientX ?? null;
              touchStartXRef.current = null;
              if (startX === null || endX === null) return;
              const delta = endX - startX;
              if (Math.abs(delta) < 50) return;
              if (delta < 0) {
                setLightboxIdx((lightboxIdx + 1) % filteredMatches.length);
              } else {
                setLightboxIdx((lightboxIdx - 1 + filteredMatches.length) % filteredMatches.length);
              }
            }}
            className="fixed inset-0 z-50 bg-[#0B0B0D]/95 flex flex-col justify-between p-4 sm:p-8 text-white"
          >
            <div className="flex items-center justify-between border-b border-white/15 pb-3 sm:pb-4 gap-3">
              <div className="text-xs sm:text-sm font-mono truncate">
                {String(lightboxIdx + 1).padStart(2, "0")} /{" "}
                {String(filteredMatches.length).padStart(2, "0")} —{" "}
                {filteredMatches[lightboxIdx].filename}
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <button
                  type="button"
                  onClick={() => handleDownloadSingle(filteredMatches[lightboxIdx].photo_id)}
                  className="inline-flex items-center gap-1.5 rounded-full bg-[#2F5BFF] px-4 sm:px-5 py-2 text-[11px] sm:text-xs font-mono font-semibold uppercase text-white hover:bg-[#1D46E8] cursor-pointer min-h-[40px]"
                >
                  <Download className="h-3.5 w-3.5" />
                  <span className="hidden sm:inline">Save Original</span>
                  <span className="sm:hidden">Save</span>
                </button>
                <button
                  type="button"
                  onClick={() => setLightboxIdx(null)}
                  className="h-10 w-10 border border-white/25 flex items-center justify-center text-white hover:bg-white/10 cursor-pointer"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>

            <div className="relative flex-1 flex items-center justify-center my-4">
              <button
                type="button"
                onClick={() =>
                  setLightboxIdx((lightboxIdx - 1 + filteredMatches.length) % filteredMatches.length)
                }
                aria-label="Previous photo"
                className="absolute left-1 sm:left-2 z-10 h-11 w-11 border border-white/25 bg-[#0B0B0D]/80 hover:bg-[#2F5BFF] flex items-center justify-center text-white cursor-pointer"
              >
                <ChevronLeft className="h-5 w-5" />
              </button>

              {filteredMatches[lightboxIdx].thumbnail_url && (
                <motion.img
                  key={filteredMatches[lightboxIdx].photo_id}
                  initial={reduced ? undefined : { opacity: 0.4, scale: 0.97 }}
                  animate={{ opacity: 1, scale: 1 }}
                  transition={{ duration: 0.2 }}
                  src={resolveApiUrl(filteredMatches[lightboxIdx].thumbnail_url!)}
                  alt={filteredMatches[lightboxIdx].filename}
                  className="max-h-[75vh] max-w-[92vw] sm:max-w-[84vw] object-contain border border-white/20"
                />
              )}

              <button
                type="button"
                onClick={() => setLightboxIdx((lightboxIdx + 1) % filteredMatches.length)}
                aria-label="Next photo"
                className="absolute right-1 sm:right-2 z-10 h-11 w-11 border border-white/25 bg-[#0B0B0D]/80 hover:bg-[#2F5BFF] flex items-center justify-center text-white cursor-pointer"
              >
                <ChevronRight className="h-5 w-5" />
              </button>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
