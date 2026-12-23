"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertCircle,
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
  Sparkles,
  Square,
  Upload,
  X,
} from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import {
  guestApi,
  publicApi,
  resolveApiUrl,
  type PhotoMatchItem,
  type PublicEventInfo,
  type SelfieValidationResponse,
} from "@/lib/api";
import { Navbar } from "./Navbar";

type BatchDownloadState = {
  status: "idle" | "downloading" | "done" | "failed";
  done: number;
  total: number;
  mode: "folder" | "browser";
  error?: string | null;
};

type GuestStage =
  | "welcome"
  | "consent"
  | "upload"
  | "searching"
  | "results";

export function GuestPortal({ initialSlug }: { initialSlug?: string }) {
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

  // Search & results
  const [jobId, setJobId] = useState<string>("");
  const [jobStatus, setJobStatus] = useState<string>("queued");
  const [matches, setMatches] = useState<PhotoMatchItem[]>([]);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [lightboxIdx, setLightboxIdx] = useState<number | null>(null);
  const [batchDownload, setBatchDownload] = useState<BatchDownloadState | null>(null);

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const cameraInputRef = useRef<HTMLInputElement | null>(null);

  // Load public events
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

  // Load selected event details + privacy notice
  useEffect(() => {
    if (!selectedSlug) return;
    publicApi
      .getEvent(selectedSlug)
      .then(setEventInfo)
      .catch((err) => setErrorMsg(err instanceof Error ? err.message : "Event not found"));
  }, [selectedSlug]);

  // Keyboard navigation in lightbox
  useEffect(() => {
    if (lightboxIdx === null) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setLightboxIdx(null);
      if (e.key === "ArrowRight") {
        setLightboxIdx((i) => (i !== null ? (i + 1) % matches.length : null));
      }
      if (e.key === "ArrowLeft") {
        setLightboxIdx((i) => (i !== null ? (i - 1 + matches.length) % matches.length : null));
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [lightboxIdx, matches.length]);

  const handleConsentSubmit = async () => {
    if (!eventInfo || !consentChecked) return;
    setLoading(true);
    setErrorMsg(null);
    try {
      const ses = await guestApi.createSession(eventInfo.slug, true);
      setSessionToken(ses.token);
      setStage("upload");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not start guest session");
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
      const url = URL.createObjectURL(file);
      setSelfiePreview(url);

      if (!sessionToken) return;
      setLoading(true);
      try {
        const res = await guestApi.validateSelfie(sessionToken, file);
        setValidation(res);
        if (res.status === "ready" && res.usable_faces.length === 1) {
          setSelectedFaceIdx(0);
        }
      } catch (err) {
        setErrorMsg(err instanceof Error ? err.message : "Selfie validation failed");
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
    try {
      const submitted = await guestApi.submitSearch(sessionToken, selfieFile, selectedFaceIdx);
      setJobId(submitted.job_id);
      setJobStatus(submitted.status);
      setStage("searching");

      // Poll until completed or failed
      let attempts = 0;
      while (attempts < 120) {
        attempts += 1;
        const st = await guestApi.getSearchStatus(sessionToken, submitted.job_id);
        setJobStatus(st.status);
        if (st.status === "completed") {
          const res = await guestApi.getResults(sessionToken, submitted.job_id, 200, 0);
          setMatches(res.items);
          setSelectedIds(new Set());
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
    try {
      const payload = downloadAll
        ? { search_job_id: jobId, download_all: true }
        : { photo_ids: Array.from(selectedIds) };
      const batch = await guestApi.getBatchDownloadUrls(sessionToken, payload);
      if (batch.items.length === 0) return;

      // Desktop Chrome/Edge: stream directly from R2 into a chosen local folder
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
      }

      // Mobile / Safari / Firefox: direct R2 original downloads cleanly one by one (no ZIP needed)
      setBatchDownload({
        status: "downloading",
        done: 0,
        total: batch.items.length,
        mode: "browser",
      });
      for (let i = 0; i < batch.items.length; i++) {
        const item = batch.items[i];
        const resp = await fetch(resolveApiUrl(item.download_url));
        if (!resp.ok) throw new Error(`Failed downloading ${item.filename}`);
        const blob = await resp.blob();
        const objUrl = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = objUrl;
        a.download = item.filename;
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(objUrl), 1500);
        setBatchDownload({
          status: "downloading",
          done: i + 1,
          total: batch.items.length,
          mode: "browser",
        });
        if (i + 1 < batch.items.length) {
          await new Promise((r) => setTimeout(r, 150));
        }
      }
      setBatchDownload({
        status: "done",
        done: batch.items.length,
        total: batch.items.length,
        mode: "browser",
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Batch download failed";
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
    <div className="min-h-screen bg-[#090a0f] text-white editorial-aura">
      <Navbar />

      <main className="mx-auto max-w-6xl px-5 sm:px-8 pt-28 pb-24">
        {errorMsg && (
          <motion.div
            initial={{ opacity: 0, y: -8 }}
            animate={{ opacity: 1, y: 0 }}
            className="mb-6 flex items-start gap-3 rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-200"
          >
            <AlertCircle className="h-5 w-5 text-rose-400 shrink-0 mt-0.5" />
            <div className="flex-1">{errorMsg}</div>
            <button
              type="button"
              onClick={() => setErrorMsg(null)}
              className="text-rose-300 hover:text-white cursor-pointer"
            >
              <X className="h-4 w-4" />
            </button>
          </motion.div>
        )}

        <AnimatePresence mode="wait">
          {/* STAGE 1: WELCOME / EVENT PICKER */}
          {stage === "welcome" && (
            <motion.section
              key="welcome"
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -12 }}
              className="mx-auto max-w-2xl"
            >
              <div className="hairline-card rounded-3xl p-8 sm:p-10">
                <p className="text-xs font-mono uppercase tracking-[0.2em] text-indigo-400 mb-3">
                  Guest Photo Portal
                </p>
                <h1 className="text-3xl sm:text-4xl font-semibold tracking-tight mb-3">
                  Select Your Event
                </h1>
                <p className="text-sm text-slate-400 mb-8">
                  Choose an indexed event below to verify consent and discover your photographs.
                </p>

                {events.length === 0 ? (
                  <div className="rounded-2xl border border-white/10 bg-black/30 p-8 text-center text-sm text-slate-400">
                    No events are currently published. Check back once the event administrator syncs the gallery.
                  </div>
                ) : (
                  <div className="space-y-3 mb-8">
                    {events.map((ev) => {
                      const active = selectedSlug === ev.slug;
                      return (
                        <button
                          key={ev.id}
                          type="button"
                          onClick={() => setSelectedSlug(ev.slug)}
                          className={`w-full text-left rounded-2xl p-4 border transition-all cursor-pointer flex items-center justify-between ${
                            active
                              ? "border-indigo-400/50 bg-indigo-500/10"
                              : "border-white/[0.08] bg-white/[0.02] hover:border-white/20"
                          }`}
                        >
                          <div>
                            <div className="font-semibold text-white">{ev.name}</div>
                            <div className="text-xs text-slate-400 mt-1">
                              {ev.event_date} • {ev.photo_count.toLocaleString()} photos
                            </div>
                          </div>
                          <span
                            className={`rounded-full px-3 py-1 text-[11px] font-mono ${
                              ev.index_ready
                                ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/20"
                                : "bg-amber-500/15 text-amber-300 border border-amber-500/20"
                            }`}
                          >
                            {ev.index_ready ? "Ready" : ev.status}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                )}

                <button
                  type="button"
                  disabled={!eventInfo || !eventInfo.index_ready}
                  onClick={() => setStage("consent")}
                  className="w-full rounded-full bg-indigo-500 py-3.5 text-sm font-semibold text-white transition hover:bg-indigo-400 disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer"
                >
                  Continue to Privacy Notice
                </button>
              </div>
            </motion.section>
          )}

          {/* STAGE 2: PRIVACY & CONSENT */}
          {stage === "consent" && (
            <motion.section
              key="consent"
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -12 }}
              className="mx-auto max-w-2xl"
            >
              <div className="hairline-card rounded-3xl p-8 sm:p-10">
                <div className="flex items-center gap-3 mb-6">
                  <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-indigo-500/15 border border-indigo-400/25 text-indigo-300">
                    <ShieldCheck className="h-5 w-5" />
                  </span>
                  <div>
                    <p className="text-xs font-mono text-indigo-400 uppercase tracking-wider">
                      Privacy &amp; Consent Notice
                    </p>
                    <h1 className="text-2xl font-semibold text-white">
                      {eventInfo?.name || "Event Gallery"}
                    </h1>
                  </div>
                </div>

                <div className="rounded-2xl border border-white/[0.08] bg-black/40 p-5 text-sm leading-relaxed text-slate-300 mb-6 space-y-3">
                  <p>
                    {eventInfo?.privacy_notice ||
                      "Your selfie is used strictly to match your photographs in this single event and deleted immediately after matching."}
                  </p>
                  <ul className="space-y-1.5 text-xs text-slate-400 pt-2 border-t border-white/[0.06]">
                    <li>• Temporary selfie deleted automatically within seconds of embedding.</li>
                    <li>• Strictly isolated to this event; no cross-event identity tracking.</li>
                    <li>• Guest access token expires automatically after 24 hours.</li>
                  </ul>
                </div>

                <label className="flex items-start gap-3 rounded-xl border border-white/10 bg-white/[0.02] p-4 mb-6 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={consentChecked}
                    onChange={(e) => setConsentChecked(e.target.checked)}
                    className="mt-1 h-4 w-4 rounded border-white/20 bg-black accent-indigo-500"
                  />
                  <span className="text-sm text-slate-200">
                    I understand and explicitly consent to temporary facial matching for{" "}
                    <strong>{eventInfo?.name || "this event"}</strong>.
                  </span>
                </label>

                <div className="flex items-center gap-3">
                  <button
                    type="button"
                    onClick={() => setStage("welcome")}
                    className="rounded-full border border-white/15 px-5 py-3 text-sm text-slate-300 hover:bg-white/5 cursor-pointer"
                  >
                    Back
                  </button>
                  <button
                    type="button"
                    disabled={!consentChecked || loading || !eventInfo?.index_ready}
                    onClick={handleConsentSubmit}
                    className="flex-1 inline-flex items-center justify-center gap-2 rounded-full bg-indigo-500 py-3.5 text-sm font-semibold text-white transition hover:bg-indigo-400 disabled:opacity-40 cursor-pointer"
                  >
                    {loading && <Loader2 className="h-4 w-4 animate-spin" />}
                    Accept &amp; Upload Selfie
                  </button>
                </div>
              </div>
            </motion.section>
          )}

          {/* STAGE 3 & 4: SELFIE UPLOAD + FACE VALIDATION */}
          {stage === "upload" && (
            <motion.section
              key="upload"
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -12 }}
              className="mx-auto max-w-3xl"
            >
              <div className="hairline-card rounded-3xl p-7 sm:p-10">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-7">
                  <div>
                    <p className="text-xs font-mono uppercase tracking-wider text-indigo-400 mb-1">
                      {eventInfo?.name}
                    </p>
                    <h1 className="text-2xl sm:text-3xl font-semibold">Upload Your Selfie</h1>
                  </div>
                  {selfiePreview && (
                    <button
                      type="button"
                      onClick={() => {
                        setSelfieFile(null);
                        setSelfiePreview(null);
                        setValidation(null);
                        setSelectedFaceIdx(undefined);
                      }}
                      className="inline-flex items-center gap-1.5 rounded-full border border-white/15 px-4 py-2 text-xs text-slate-300 hover:bg-white/5 self-start cursor-pointer"
                    >
                      <RefreshCw className="h-3.5 w-3.5" />
                      Retake / Change
                    </button>
                  )}
                </div>

                {!selfiePreview ? (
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
                    className={`rounded-2xl border-2 border-dashed p-10 sm:p-14 text-center transition-colors ${
                      dragActive
                        ? "border-indigo-400 bg-indigo-500/10"
                        : "border-white/15 bg-black/30 hover:border-white/25"
                    }`}
                  >
                    <div className="mx-auto mb-5 flex h-14 w-14 items-center justify-center rounded-2xl bg-indigo-500/15 border border-indigo-400/25 text-indigo-300">
                      <ScanFace className="h-7 w-7" />
                    </div>
                    <h2 className="text-lg font-semibold text-white mb-2">
                      Drop a clear front-facing selfie here
                    </h2>
                    <p className="text-xs sm:text-sm text-slate-400 max-w-md mx-auto mb-7">
                      Good lighting without sunglasses gives the highest recall. JPEG, PNG, or WebP up to 10 MB.
                    </p>

                    <div className="flex flex-wrap items-center justify-center gap-3">
                      <button
                        type="button"
                        onClick={() => cameraInputRef.current?.click()}
                        className="inline-flex items-center gap-2 rounded-full bg-indigo-500 px-6 py-3 text-sm font-semibold text-white hover:bg-indigo-400 cursor-pointer"
                      >
                        <Camera className="h-4 w-4" />
                        Take Selfie
                      </button>
                      <button
                        type="button"
                        onClick={() => fileInputRef.current?.click()}
                        className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/[0.04] px-6 py-3 text-sm font-medium text-white hover:bg-white/[0.08] cursor-pointer"
                      >
                        <Upload className="h-4 w-4" />
                        Choose Photo
                      </button>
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
                ) : (
                  <div className="grid grid-cols-1 md:grid-cols-12 gap-6 items-center">
                    {/* Interactive Preview with Selectable Face Boxes */}
                    <div className="md:col-span-6 relative overflow-hidden rounded-2xl border border-white/10 bg-black">
                      <img
                        src={selfiePreview}
                        alt="Selfie preview"
                        className="w-full h-auto max-h-[380px] object-contain mx-auto"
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
                              className={`absolute rounded-lg border-2 transition-all cursor-pointer ${
                                active
                                  ? "border-emerald-400 bg-emerald-400/10 shadow-[0_0_20px_rgba(52,211,153,0.45)]"
                                  : "border-indigo-400/80 hover:border-white"
                              }`}
                            >
                              <span className="absolute -top-6 left-0 rounded bg-black/80 px-1.5 py-0.5 text-[10px] font-mono text-white">
                                Face #{face.index + 1}
                              </span>
                            </button>
                          );
                        })}
                    </div>

                    {/* Validation Panel */}
                    <div className="md:col-span-6 space-y-5">
                      {loading && !validation ? (
                        <div className="flex items-center gap-3 text-sm text-slate-300">
                          <Loader2 className="h-5 w-5 animate-spin text-indigo-400" />
                          Checking face clarity and alignment...
                        </div>
                      ) : validation ? (
                        <div
                          className={`rounded-2xl border p-4 text-sm ${
                            validation.status === "ready"
                              ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-200"
                              : validation.status === "select_face"
                              ? "border-amber-500/30 bg-amber-500/10 text-amber-200"
                              : "border-rose-500/30 bg-rose-500/10 text-rose-200"
                          }`}
                        >
                          <p className="font-semibold mb-1">
                            {validation.status === "ready"
                              ? "Face Verified"
                              : validation.status === "select_face"
                              ? "Select Your Face"
                              : "Selfie Needs Attention"}
                          </p>
                          <p className="text-xs opacity-90">{validation.message}</p>
                        </div>
                      ) : null}

                      {validation?.status === "select_face" && (
                        <div className="flex flex-wrap gap-2">
                          {validation.usable_faces.map((f) => (
                            <button
                              key={f.index}
                              type="button"
                              onClick={() => setSelectedFaceIdx(f.index)}
                              className={`rounded-full px-3.5 py-1.5 text-xs font-mono border cursor-pointer ${
                                selectedFaceIdx === f.index
                                  ? "border-emerald-400 bg-emerald-500/20 text-emerald-200"
                                  : "border-white/15 text-slate-300"
                              }`}
                            >
                              Select Face #{f.index + 1}
                            </button>
                          ))}
                        </div>
                      )}

                      <button
                        type="button"
                        disabled={!canSearch}
                        onClick={handleStartSearch}
                        className="w-full inline-flex items-center justify-center gap-2 rounded-full bg-indigo-500 py-3.5 text-sm font-semibold text-white transition hover:bg-indigo-400 disabled:opacity-40 cursor-pointer"
                      >
                        <Sparkles className="h-4 w-4" />
                        Find My Photos
                      </button>
                    </div>
                  </div>
                )}
              </div>
            </motion.section>
          )}

          {/* STAGE 5: SEARCHING ANIMATION */}
          {stage === "searching" && (
            <motion.section
              key="searching"
              initial={{ opacity: 0, scale: 0.98 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0 }}
              className="mx-auto max-w-lg text-center py-16"
            >
              <div className="hairline-card rounded-3xl p-10">
                <div className="relative mx-auto mb-8 h-28 w-28 flex items-center justify-center">
                  <motion.div
                    animate={{ rotate: 360 }}
                    transition={{ duration: 4, repeat: Infinity, ease: "linear" }}
                    className="absolute inset-0 rounded-full border-2 border-dashed border-indigo-400/40"
                  />
                  <motion.div
                    animate={{ scale: [1, 1.15, 1], opacity: [0.4, 0.8, 0.4] }}
                    transition={{ duration: 2, repeat: Infinity }}
                    className="absolute inset-3 rounded-full bg-indigo-500/15"
                  />
                  <ScanFace className="h-10 w-10 text-indigo-300" />
                </div>
                <h2 className="text-2xl font-semibold mb-2">Matching Your Photographs</h2>
                <p className="text-sm text-slate-400 mb-5">
                  Comparing your aligned facial descriptor against{" "}
                  <span className="text-white font-medium">{eventInfo?.name}</span>...
                </p>
                <span className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.04] px-3.5 py-1.5 text-xs font-mono text-indigo-300">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  Status: {jobStatus}
                </span>
              </div>
            </motion.section>
          )}

          {/* STAGE 6 & 7: RESULTS GALLERY & DOWNLOADS */}
          {stage === "results" && (
            <motion.section
              key="results"
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              className="space-y-6"
            >
              {/* Sticky Action Bar */}
              <div className="hairline-card rounded-2xl p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
                <div>
                  <p className="text-xs font-mono uppercase tracking-wider text-indigo-400">
                    {eventInfo?.name}
                  </p>
                  <h1 className="text-2xl font-semibold text-white">
                    {matches.length === 0
                      ? "No matching photos found"
                      : `Found ${matches.length} photograph${matches.length === 1 ? "" : "s"}`}
                  </h1>
                </div>

                <div className="flex flex-wrap items-center gap-2.5">
                  <button
                    type="button"
                    onClick={() => setStage("upload")}
                    className="inline-flex items-center gap-1.5 rounded-full border border-white/15 px-4 py-2 text-xs text-slate-300 hover:bg-white/5 cursor-pointer"
                  >
                    <RefreshCw className="h-3.5 w-3.5" />
                    New Selfie
                  </button>

                  {matches.length > 0 && (
                    <>
                      <button
                        type="button"
                        onClick={() => {
                          if (selectedIds.size === matches.length) {
                            setSelectedIds(new Set());
                          } else {
                            setSelectedIds(new Set(matches.map((m) => m.photo_id)));
                          }
                        }}
                        className="inline-flex items-center gap-1.5 rounded-full border border-white/15 px-4 py-2 text-xs text-slate-200 hover:bg-white/5 cursor-pointer"
                      >
                        {selectedIds.size === matches.length ? (
                          <CheckSquare className="h-3.5 w-3.5 text-indigo-400" />
                        ) : (
                          <Square className="h-3.5 w-3.5" />
                        )}
                        {selectedIds.size === matches.length ? "Clear Selection" : "Select All"}
                      </button>

                      {selectedIds.size > 0 && (
                        <button
                          type="button"
                          disabled={batchDownload?.status === "downloading"}
                          onClick={() => handleBatchDownload(false)}
                          className="inline-flex items-center gap-1.5 rounded-full bg-white/10 border border-white/20 px-4 py-2 text-xs font-semibold text-white hover:bg-white/15 disabled:opacity-50 cursor-pointer"
                        >
                          <FolderDown className="h-3.5 w-3.5" />
                          Save Selected ({selectedIds.size})
                        </button>
                      )}

                      <button
                        type="button"
                        disabled={batchDownload?.status === "downloading"}
                        onClick={() => handleBatchDownload(true)}
                        className="inline-flex items-center gap-1.5 rounded-full bg-indigo-500 px-5 py-2 text-xs font-semibold text-white hover:bg-indigo-400 disabled:opacity-50 cursor-pointer"
                      >
                        <Download className="h-3.5 w-3.5" />
                        Save All Originals
                      </button>
                    </>
                  )}
                </div>
              </div>

              {/* Direct Download Progress Banner */}
              {batchDownload && batchDownload.status !== "idle" && (
                <div className="rounded-2xl border border-indigo-400/30 bg-indigo-500/10 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div className="text-sm flex items-center gap-2.5">
                    {batchDownload.status === "downloading" && (
                      <Loader2 className="h-4 w-4 animate-spin text-indigo-300 shrink-0" />
                    )}
                    {batchDownload.status === "done" && (
                      <Check className="h-4 w-4 text-emerald-400 shrink-0" />
                    )}
                    <div>
                      <span className="font-semibold text-white">Direct Original Save: </span>
                      <span className="text-slate-300">
                        {batchDownload.status === "done"
                          ? `Saved ${batchDownload.done} full-resolution original${batchDownload.done === 1 ? "" : "s"}${
                              batchDownload.mode === "folder" ? " directly to your selected folder." : "."
                            }`
                          : batchDownload.status === "failed"
                          ? batchDownload.error || "Download interrupted."
                          : `Saving ${batchDownload.done} / ${batchDownload.total} originals straight to your device...`}
                      </span>
                    </div>
                  </div>
                  {batchDownload.total > 0 && (
                    <span className="text-xs font-mono text-indigo-200 shrink-0">
                      {Math.round((batchDownload.done / batchDownload.total) * 100)}%
                    </span>
                  )}
                </div>
              )}

              {/* Empty state */}
              {matches.length === 0 ? (
                <div className="hairline-card rounded-3xl p-12 text-center">
                  <p className="text-base font-medium text-white mb-2">
                    We couldn&apos;t find a match for this selfie
                  </p>
                  <p className="text-sm text-slate-400 max-w-md mx-auto mb-6">
                    Try another well-lit photo facing the camera without glasses or heavy shadows.
                  </p>
                  <button
                    type="button"
                    onClick={() => setStage("upload")}
                    className="rounded-full bg-indigo-500 px-6 py-2.5 text-sm font-semibold text-white hover:bg-indigo-400 cursor-pointer"
                  >
                    Try Another Selfie
                  </button>
                </div>
              ) : (
                /* Responsive Masonry-Style Gallery */
                <div className="columns-1 sm:columns-2 lg:columns-3 gap-4 space-y-4">
                  {matches.map((item, idx) => {
                    const checked = selectedIds.has(item.photo_id);
                    const thumbSrc = item.thumbnail_url ? resolveApiUrl(item.thumbnail_url) : "";
                    return (
                      <motion.div
                        key={item.photo_id}
                        initial={{ opacity: 0, y: 12 }}
                        animate={{ opacity: 1, y: 0 }}
                        transition={{ delay: Math.min(idx * 0.03, 0.35) }}
                        className={`break-inside-avoid relative overflow-hidden rounded-2xl border bg-[#11131a] group transition-all ${
                          checked ? "border-indigo-400 ring-2 ring-indigo-500/40" : "border-white/[0.08]"
                        }`}
                      >
                        {thumbSrc ? (
                          <img
                            src={thumbSrc}
                            alt={item.filename}
                            loading="lazy"
                            onClick={() => setLightboxIdx(idx)}
                            className="w-full h-auto object-cover cursor-pointer transition-transform duration-500 group-hover:scale-[1.03]"
                          />
                        ) : (
                          <div className="aspect-[4/3] flex items-center justify-center text-xs text-slate-500">
                            {item.filename}
                          </div>
                        )}

                        {/* Selection Checkbox */}
                        <button
                          type="button"
                          onClick={() => toggleSelection(item.photo_id)}
                          aria-label={`Select ${item.filename}`}
                          className={`absolute top-3 left-3 h-7 w-7 rounded-full flex items-center justify-center border transition-all cursor-pointer ${
                            checked
                              ? "bg-indigo-500 border-indigo-400 text-white"
                              : "bg-black/60 border-white/25 text-transparent hover:border-white"
                          }`}
                        >
                          <Check className="h-3.5 w-3.5" />
                        </button>

                        {/* Confidence Pill */}
                        <span className="absolute top-3 right-3 rounded-full bg-black/65 backdrop-blur px-2.5 py-0.5 text-[10px] font-mono text-indigo-200 border border-white/10">
                          {item.confidence_band}
                        </span>

                        {/* Bottom Action Overlay */}
                        <div className="absolute inset-x-0 bottom-0 p-3 bg-gradient-to-t from-black/85 via-black/40 to-transparent flex items-center justify-between opacity-100 sm:opacity-0 sm:group-hover:opacity-100 transition-opacity">
                          <span className="text-xs text-slate-200 truncate max-w-[60%]">
                            {item.filename}
                          </span>
                          <div className="flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => setLightboxIdx(idx)}
                              aria-label="Full screen"
                              className="h-8 w-8 rounded-full bg-white/10 hover:bg-white/20 flex items-center justify-center text-white cursor-pointer"
                            >
                              <Maximize2 className="h-3.5 w-3.5" />
                            </button>
                            <button
                              type="button"
                              onClick={() => handleDownloadSingle(item.photo_id)}
                              aria-label="Download original"
                              className="h-8 w-8 rounded-full bg-indigo-500 hover:bg-indigo-400 flex items-center justify-center text-white cursor-pointer"
                            >
                              <Download className="h-3.5 w-3.5" />
                            </button>
                          </div>
                        </div>
                      </motion.div>
                    );
                  })}
                </div>
              )}
            </motion.section>
          )}
        </AnimatePresence>
      </main>

      {/* FULLSCREEN LIGHTBOX */}
      <AnimatePresence>
        {lightboxIdx !== null && matches[lightboxIdx] && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 bg-black/95 backdrop-blur-md flex flex-col justify-between p-4 sm:p-8"
          >
            <div className="flex items-center justify-between">
              <div className="text-sm text-slate-300 font-mono">
                {lightboxIdx + 1} / {matches.length} — {matches[lightboxIdx].filename}
              </div>
              <div className="flex items-center gap-3">
                <button
                  type="button"
                  onClick={() => handleDownloadSingle(matches[lightboxIdx].photo_id)}
                  className="inline-flex items-center gap-2 rounded-full bg-indigo-500 px-5 py-2 text-xs font-semibold text-white hover:bg-indigo-400 cursor-pointer"
                >
                  <Download className="h-3.5 w-3.5" />
                  Download Original
                </button>
                <button
                  type="button"
                  onClick={() => setLightboxIdx(null)}
                  className="h-9 w-9 rounded-full border border-white/15 flex items-center justify-center text-slate-300 hover:text-white cursor-pointer"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>

            <div className="relative flex-1 flex items-center justify-center my-4">
              <button
                type="button"
                onClick={() => setLightboxIdx((lightboxIdx - 1 + matches.length) % matches.length)}
                className="absolute left-2 h-11 w-11 rounded-full bg-white/10 hover:bg-white/20 flex items-center justify-center text-white cursor-pointer"
              >
                <ChevronLeft className="h-5 w-5" />
              </button>

              {matches[lightboxIdx].thumbnail_url && (
                <img
                  src={resolveApiUrl(matches[lightboxIdx].thumbnail_url!)}
                  alt={matches[lightboxIdx].filename}
                  className="max-h-[78vh] max-w-[86vw] object-contain rounded-xl shadow-2xl"
                />
              )}

              <button
                type="button"
                onClick={() => setLightboxIdx((lightboxIdx + 1) % matches.length)}
                className="absolute right-2 h-11 w-11 rounded-full bg-white/10 hover:bg-white/20 flex items-center justify-center text-white cursor-pointer"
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
