"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  BarChart3,
  Calendar,
  CloudUpload,
  Cpu,
  Database,
  ExternalLink,
  FolderSync,
  Image as ImageIcon,
  Layers,
  LayoutDashboard,
  Lock,
  LogOut,
  Pause,
  Play,
  RefreshCw,
  RotateCcw,
  Search,
  Settings,
  Square,
  Trash2,
} from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import {
  adminApi,
  resolveApiUrl,
  type AdminEvent,
  type AdminOverviewResponse,
} from "@/lib/api";
import { BrandWordmark } from "./Navbar";

type NavSection =
  | "overview"
  | "events"
  | "library"
  | "index"
  | "jobs"
  | "health"
  | "settings";

const NAV_ITEMS: Array<{ id: NavSection; label: string; icon: typeof LayoutDashboard }> = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "events", label: "Events", icon: Calendar },
  { id: "library", label: "Photo Library", icon: ImageIcon },
  { id: "index", label: "Face Index", icon: Layers },
  { id: "jobs", label: "Indexing Jobs", icon: Cpu },
  { id: "health", label: "System Health", icon: Activity },
  { id: "settings", label: "Settings", icon: Settings },
];

export function AdminDashboard() {
  const reduced = useReducedMotion();
  const [token, setToken] = useState<string>("");
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");
  const [authError, setAuthError] = useState<string | null>(null);

  const [section, setSection] = useState<NavSection>("overview");
  const [events, setEvents] = useState<AdminEvent[]>([]);
  const [selectedEventId, setSelectedEventId] = useState<string>("");
  const [overview, setOverview] = useState<AdminOverviewResponse | null>(null);
  const [banner, setBanner] = useState<string | null>(null);

  // Create event form
  const [newEvtName, setNewEvtName] = useState("");
  const [newEvtSlug, setNewEvtSlug] = useState("");
  const [newEvtDate, setNewEvtDate] = useState("2026-12-23");
  const [newEvtFolder, setNewEvtFolder] = useState("");

  // Library state
  const [photos, setPhotos] = useState<
    Array<{
      id: string;
      original_filename: string;
      width: number;
      height: number;
      file_size: number;
      indexing_status: string;
      face_count: number;
      error_message?: string;
      thumbnail_url?: string | null;
    }>
  >([]);
  const [photoCounts, setPhotoCounts] = useState<Record<string, number>>({});
  const [photoFilter, setPhotoFilter] = useState("all");
  const [photoSearch, setPhotoSearch] = useState("");

  // Indexer state
  const [indexFolder, setIndexFolder] = useState("");
  const [indexProgress, setIndexProgress] = useState<Record<string, any> | null>(null);
  const [indexVersions, setIndexVersions] = useState<
    Array<{
      id: string;
      version: string;
      checksum: string;
      model_version: string;
      face_count: number;
      created_at: string;
      status: string;
    }>
  >([]);
  const [systemHealth, setSystemHealth] = useState<Record<string, any> | null>(null);

  // Settings form
  const [thresholdInput, setThresholdInput] = useState(0.42);
  const [retentionInput, setRetentionInput] = useState(720);

  useEffect(() => {
    const saved = window.sessionStorage.getItem("mysnap_admin_token");
    if (saved) setToken(saved);
  }, []);

  const activeEvent = events.find((e) => e.id === selectedEventId) || overview?.active_event || null;

  const refreshAll = useCallback(async () => {
    if (!token) return;
    try {
      const [evts, ov, hlth] = await Promise.all([
        adminApi.listEvents(token),
        adminApi.overview(token, selectedEventId || undefined),
        adminApi.health(token),
      ]);
      setEvents(evts);
      setOverview(ov);
      setSystemHealth(hlth);

      const eid = selectedEventId || ov.active_event?.id || evts[0]?.id || "";
      if (eid && !selectedEventId) setSelectedEventId(eid);
      if (eid) {
        const currentEvt = evts.find((e) => e.id === eid);
        if (currentEvt) {
          setThresholdInput(currentEvt.similarity_threshold);
          setRetentionInput(currentEvt.retention_hours);
          if (!indexFolder && currentEvt.source_ref) setIndexFolder(currentEvt.source_ref);
        }
        const [lib, vers, prog] = await Promise.all([
          adminApi.listPhotos(token, eid, photoFilter, photoSearch),
          adminApi.listIndexVersions(token, eid),
          adminApi.indexProgress(token, eid),
        ]);
        setPhotos(lib.items);
        setPhotoCounts(lib.counts);
        setIndexVersions(vers);
        setIndexProgress(prog);
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to load admin telemetry";
      if (msg.toLowerCase().includes("401") || msg.toLowerCase().includes("expired")) {
        window.sessionStorage.removeItem("mysnap_admin_token");
        setToken("");
      }
      setBanner(msg);
    }
  }, [token, selectedEventId, photoFilter, photoSearch, indexFolder]);

  useEffect(() => {
    refreshAll();
  }, [refreshAll]);

  useEffect(() => {
    if (!token || !selectedEventId) return;
    if (indexProgress?.status !== "running" && indexProgress?.status !== "paused") return;
    const timer = setInterval(() => {
      adminApi.indexProgress(token, selectedEventId).then(setIndexProgress).catch(() => {});
    }, 1000);
    return () => clearInterval(timer);
  }, [token, selectedEventId, indexProgress?.status]);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthError(null);
    try {
      const res = await adminApi.login(username, password);
      window.sessionStorage.setItem("mysnap_admin_token", res.token);
      setToken(res.token);
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : "Login failed");
    }
  };

  if (!token) {
    return (
      <div className="min-h-screen swiss-grid-bg text-[#0B0B0D] flex items-center justify-center p-5">
        <motion.div
          initial={reduced ? undefined : { opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          className="w-full max-w-md border border-[#18181B] bg-white"
        >
          <div className="bg-[#0B0B0D] text-white px-7 py-5 border-b border-[#18181B] flex items-center justify-between">
            <div>
              <BrandWordmark dark />
              <div className="text-[10px] font-mono uppercase tracking-[0.16em] text-zinc-400 mt-1">
                ADMIN COCKPIT // AUTHENTICATION
              </div>
            </div>
            <Lock className="h-4 w-4 text-[#2F5BFF]" />
          </div>

          <div className="p-7">
            {authError && (
              <div className="mb-4 border border-rose-500 bg-rose-50 p-3 text-xs font-mono text-rose-900">
                {authError}
              </div>
            )}

            <form onSubmit={handleLogin} className="space-y-4">
              <div>
                <label className="block text-[11px] font-mono font-semibold uppercase tracking-wider text-[#52525B] mb-1.5">
                  Username
                </label>
                <input
                  type="text"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="w-full border border-[#18181B] bg-[#FAFAFA] px-3.5 py-2.5 text-sm text-[#0B0B0D] focus:bg-white focus:border-[#2F5BFF] focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-[11px] font-mono font-semibold uppercase tracking-wider text-[#52525B] mb-1.5">
                  Password
                </label>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter MYSNAP_ADMIN_PASSWORD"
                  className="w-full border border-[#18181B] bg-[#FAFAFA] px-3.5 py-2.5 text-sm text-[#0B0B0D] focus:bg-white focus:border-[#2F5BFF] focus:outline-none"
                />
              </div>
              <button
                type="submit"
                className="w-full rounded-full bg-[#2F5BFF] py-3 text-xs font-mono font-semibold uppercase tracking-wider text-white hover:bg-[#1D46E8] transition cursor-pointer"
              >
                Sign In to Studio
              </button>
            </form>

            <div className="mt-6 pt-4 border-t border-[#E4E4E7] flex justify-between text-[11px] font-mono text-[#52525B]">
              <Link href="/" className="hover:text-[#0B0B0D]">
                ← BACK TO MY SNAP
              </Link>
              <span>RBAC JWT</span>
            </div>
          </div>
        </motion.div>
      </div>
    );
  }

  const m = overview?.metrics;
  const maxTimeline = Math.max(1, ...(m?.search_timeline.map((t) => t.searches) || [1]));

  return (
    <div className="min-h-screen bg-[#F4F5F7] text-[#0B0B0D] flex">
      {/* LEFT JET-BLACK SIDEBAR */}
      <aside className="w-64 shrink-0 border-r border-[#18181B] bg-[#0B0B0D] text-white flex-col justify-between p-5 hidden md:flex sticky top-0 h-screen">
        <div>
          <Link href="/" className="block pb-5 mb-5 border-b border-white/15">
            <BrandWordmark dark />
            <div className="text-[10px] font-mono uppercase tracking-[0.16em] text-zinc-400 mt-1.5">
              PLATFORM CONSOLE
            </div>
          </Link>

          <nav className="space-y-1">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const active = section === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setSection(item.id)}
                  className={`relative w-full flex items-center gap-3 px-3.5 py-2.5 text-xs font-mono uppercase tracking-wider transition-colors cursor-pointer ${
                    active ? "text-white font-semibold" : "text-zinc-400 hover:text-white"
                  }`}
                >
                  {active && (
                    <motion.span
                      layoutId="admin-nav-pill"
                      transition={{ type: "spring", stiffness: 420, damping: 34 }}
                      className="absolute inset-0 bg-[#2F5BFF]"
                    />
                  )}
                  <Icon className="relative z-10 h-4 w-4 shrink-0" />
                  <span className="relative z-10">{item.label}</span>
                </button>
              );
            })}
          </nav>
        </div>

        <div className="border-t border-white/15 pt-4">
          <button
            type="button"
            onClick={() => {
              window.sessionStorage.removeItem("mysnap_admin_token");
              setToken("");
            }}
            className="w-full flex items-center gap-2.5 px-3 py-2 text-xs font-mono uppercase tracking-wider text-zinc-400 hover:text-rose-400 hover:bg-white/5 cursor-pointer"
          >
            <LogOut className="h-4 w-4" />
            Sign Out
          </button>
        </div>
      </aside>

      {/* MAIN COCKPIT WORKSPACE */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="h-16 border-b border-[#18181B] bg-white px-5 sm:px-8 flex items-center justify-between gap-4 sticky top-0 z-20">
          <div className="flex items-center gap-3 min-w-0">
            <span className="hidden lg:inline-block text-[11px] font-mono font-semibold uppercase tracking-[0.14em] text-[#52525B]">
              ADMIN OVERVIEW //
            </span>
            <select
              value={selectedEventId}
              onChange={(e) => setSelectedEventId(e.target.value)}
              className="border border-[#18181B] bg-[#FAFAFA] px-3 py-1.5 text-xs font-mono text-[#0B0B0D] focus:outline-none"
            >
              {events.length === 0 && <option value="">No events yet</option>}
              {events.map((ev) => (
                <option key={ev.id} value={ev.id}>
                  {ev.name} ({ev.status})
                </option>
              ))}
            </select>
            {activeEvent && (
              <Link
                href={`/events/${activeEvent.slug}`}
                target="_blank"
                className="hidden sm:inline-flex items-center gap-1 text-[11px] font-mono font-semibold uppercase text-[#2F5BFF] hover:underline"
              >
                Guest URL <ExternalLink className="h-3 w-3" />
              </Link>
            )}
          </div>

          <button
            type="button"
            onClick={refreshAll}
            className="inline-flex items-center gap-1.5 border border-[#18181B] bg-white px-3.5 py-1.5 text-[11px] font-mono font-semibold uppercase text-[#0B0B0D] hover:bg-[#0B0B0D] hover:text-white transition-colors cursor-pointer"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        </header>

        {/* MOBILE NAV TABS */}
        <div className="flex md:hidden overflow-x-auto gap-1.5 px-4 py-2.5 border-b border-[#18181B] bg-white">
          {NAV_ITEMS.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => setSection(item.id)}
              className={`shrink-0 px-3.5 py-2 text-[11px] font-mono uppercase border min-h-[40px] ${
                section === item.id
                  ? "bg-[#2F5BFF] border-[#2F5BFF] text-white"
                  : "border-[#D4D4D8] bg-[#FAFAFA] text-[#52525B]"
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>

        <main className="flex-1 p-5 sm:p-8 space-y-6">
          {banner && (
            <div className="border border-[#2F5BFF] bg-blue-50 px-4 py-3 text-xs font-mono text-[#0B0B0D] flex justify-between items-center">
              <span>{banner}</span>
              <button type="button" onClick={() => setBanner(null)} className="font-bold cursor-pointer">
                DISMISS
              </button>
            </div>
          )}

          {/* OVERVIEW */}
          {section === "overview" && (
            <div className="space-y-6">
              <div>
                <h1 className="font-display text-2xl sm:text-3xl font-bold uppercase tracking-tight">
                  Operational Telemetry
                </h1>
                <p className="text-xs font-mono text-[#52525B] mt-1">
                  Live metrics from SQLite metadata, local GPU indexer, and search workers.
                </p>
              </div>

              <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                {[
                  {
                    label: "PHOTOS INDEXED",
                    val: (m?.total_photos ?? 0).toLocaleString(),
                    sub: `${m?.indexed_photos ?? 0} indexed`,
                  },
                  {
                    label: "DETECTED FACES",
                    val: (m?.indexed_faces ?? 0).toLocaleString(),
                    sub: `${m?.failed_photos ?? 0} failed`,
                  },
                  {
                    label: "GUEST SEARCHES",
                    val: (m?.total_searches ?? 0).toLocaleString(),
                    sub: `${m?.successful_matches ?? 0} matched`,
                  },
                  {
                    label: "DIRECT SAVES",
                    val: (m?.total_downloads ?? 0).toLocaleString(),
                    sub: `${((m?.storage_bytes ?? 0) / (1024 * 1024)).toFixed(1)} MB R2`,
                  },
                ].map((kpi) => (
                  <div key={kpi.label} className="border border-[#18181B] bg-white p-5">
                    <div className="text-[10px] font-mono font-semibold uppercase tracking-wider text-[#52525B]">
                      {kpi.label}
                    </div>
                    <div className="font-display text-3xl font-bold text-[#0B0B0D] mt-2">
                      {kpi.val}
                    </div>
                    <div className="text-[11px] font-mono text-[#2F5BFF] mt-1">{kpi.sub}</div>
                  </div>
                ))}
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
                {/* Real-Time Search Traffic */}
                <div className="lg:col-span-8 border border-[#18181B] bg-white p-6">
                  <div className="flex items-center justify-between mb-6 pb-3 border-b border-[#E4E4E7]">
                    <div>
                      <h2 className="font-display text-sm font-bold uppercase tracking-wider">
                        Real-Time Guest Traffic
                      </h2>
                      <p className="text-[11px] font-mono text-[#52525B]">
                        Hourly search lookups vs. positive matches
                      </p>
                    </div>
                    <BarChart3 className="h-4 w-4 text-[#2F5BFF]" />
                  </div>
                  {!m || m.search_timeline.length === 0 ? (
                    <div className="h-44 flex items-center justify-center text-xs font-mono text-[#52525B] border border-dashed border-[#D4D4D8] bg-[#FAFAFA]">
                      NO GUEST SEARCH JOBS RECORDED FOR THIS EVENT YET.
                    </div>
                  ) : (
                    <div className="h-44 flex items-end gap-2 pt-4">
                      {m.search_timeline.map((pt) => (
                        <div key={pt.bucket} className="flex-1 flex flex-col items-center gap-1.5">
                          <div className="w-full flex items-end justify-center gap-1 h-32">
                            <motion.div
                              initial={reduced ? undefined : { scaleY: 0 }}
                              animate={{ scaleY: 1 }}
                              transition={{ duration: 0.45, ease: [0.16, 1, 0.3, 1] }}
                              style={{
                                height: `${Math.max(8, (pt.searches / maxTimeline) * 100)}%`,
                                transformOrigin: "bottom",
                              }}
                              className="w-3 bg-[#2F5BFF]"
                              title={`Searches: ${pt.searches}`}
                            />
                            <motion.div
                              initial={reduced ? undefined : { scaleY: 0 }}
                              animate={{ scaleY: 1 }}
                              transition={{ duration: 0.45, delay: 0.06, ease: [0.16, 1, 0.3, 1] }}
                              style={{
                                height: `${Math.max(4, (pt.matches / maxTimeline) * 100)}%`,
                                transformOrigin: "bottom",
                              }}
                              className="w-3 bg-[#22C55E]"
                              title={`Matches: ${pt.matches}`}
                            />
                          </div>
                          <span className="text-[10px] font-mono text-[#52525B]">
                            {pt.bucket.slice(-2)}h
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Audit Feed */}
                <div className="lg:col-span-4 border border-[#18181B] bg-white p-6 space-y-4">
                  <div className="flex items-center justify-between pb-3 border-b border-[#E4E4E7]">
                    <h2 className="font-display text-sm font-bold uppercase tracking-wider">
                      Audit Stream
                    </h2>
                    <span className="rounded-full bg-[#22C55E] px-2 py-0.5 text-[9px] font-mono font-bold text-[#0B0B0D]">
                      ACTIVE
                    </span>
                  </div>
                  <div className="space-y-3 max-h-52 overflow-y-auto pr-1">
                    {(overview?.recent_activity || []).length === 0 ? (
                      <p className="text-xs font-mono text-[#52525B]">No audit entries yet.</p>
                    ) : (
                      overview?.recent_activity.map((a) => (
                        <div key={a.id} className="border-b border-[#E4E4E7] pb-2.5 text-xs">
                          <div className="flex justify-between font-mono font-semibold text-[#0B0B0D]">
                            <span>{a.action}</span>
                            <span className="text-[10px] text-[#2F5BFF] uppercase">
                              {a.actor_type}
                            </span>
                          </div>
                          <div className="text-[11px] font-mono text-[#52525B] truncate mt-0.5">
                            {a.details_json}
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              </div>

              {/* Events Architectural Table */}
              <div className="border border-[#18181B] bg-white overflow-x-auto">
                <table className="w-full text-left text-xs font-mono">
                  <thead className="bg-[#F4F5F7] border-b border-[#18181B] text-[10px] uppercase tracking-wider text-[#52525B]">
                    <tr>
                      <th className="py-3 px-4">EVENT</th>
                      <th className="py-3 px-4">DATE</th>
                      <th className="py-3 px-4">PHOTOS</th>
                      <th className="py-3 px-4">FACES</th>
                      <th className="py-3 px-4 text-right">STATE</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E4E4E7]">
                    {events.map((ev) => (
                      <tr key={ev.id} className="hover:bg-[#FAFAFA]">
                        <td className="py-3 px-4 font-sans font-semibold text-[#0B0B0D]">
                          {ev.name}
                        </td>
                        <td className="py-3 px-4 text-[#52525B]">{ev.event_date}</td>
                        <td className="py-3 px-4">{ev.photo_count.toLocaleString()}</td>
                        <td className="py-3 px-4">{ev.indexed_face_count.toLocaleString()}</td>
                        <td className="py-3 px-4 text-right">
                          <span
                            className={`inline-block rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase ${
                              ev.status === "ready"
                                ? "bg-[#22C55E] text-[#0B0B0D]"
                                : "bg-zinc-200 text-zinc-800"
                            }`}
                          >
                            {ev.status}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* EVENTS */}
          {section === "events" && (
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
              <div className="lg:col-span-5 border border-[#18181B] bg-white p-6">
                <h2 className="font-display text-lg font-bold uppercase tracking-tight mb-4">
                  Create New Event
                </h2>
                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    try {
                      const created = await adminApi.createEvent(token, {
                        name: newEvtName,
                        slug: newEvtSlug,
                        event_date: newEvtDate,
                        source_type: "local",
                        source_ref: newEvtFolder || undefined,
                      });
                      setSelectedEventId(created.id);
                      setNewEvtName("");
                      setNewEvtSlug("");
                      setBanner(`Created event "${created.name}"`);
                      await refreshAll();
                    } catch (err) {
                      setBanner(err instanceof Error ? err.message : "Failed to create event");
                    }
                  }}
                  className="space-y-3"
                >
                  <input
                    required
                    placeholder="Event Name (e.g. Mumbai Design Gala)"
                    value={newEvtName}
                    onChange={(e) => setNewEvtName(e.target.value)}
                    className="w-full border border-[#18181B] bg-[#FAFAFA] px-3.5 py-2.5 text-sm"
                  />
                  <input
                    required
                    placeholder="URL Slug (e.g. mumbai-gala-2026)"
                    value={newEvtSlug}
                    onChange={(e) => setNewEvtSlug(e.target.value.toLowerCase().replace(/\s+/g, "-"))}
                    className="w-full border border-[#18181B] bg-[#FAFAFA] px-3.5 py-2.5 text-sm font-mono"
                  />
                  <input
                    required
                    type="date"
                    value={newEvtDate}
                    onChange={(e) => setNewEvtDate(e.target.value)}
                    className="w-full border border-[#18181B] bg-[#FAFAFA] px-3.5 py-2.5 text-sm font-mono"
                  />
                  <input
                    placeholder="Local Photo Folder Path (optional)"
                    value={newEvtFolder}
                    onChange={(e) => setNewEvtFolder(e.target.value)}
                    className="w-full border border-[#18181B] bg-[#FAFAFA] px-3.5 py-2.5 text-sm font-mono"
                  />
                  <button
                    type="submit"
                    className="w-full rounded-full bg-[#2F5BFF] py-3 text-xs font-mono font-semibold uppercase tracking-wider text-white hover:bg-[#1D46E8] cursor-pointer"
                  >
                    Create Event
                  </button>
                </form>
              </div>

              <div className="lg:col-span-7 border border-[#18181B] bg-white p-6 space-y-4">
                <h2 className="font-display text-lg font-bold uppercase tracking-tight">
                  Managed Events
                </h2>
                <div className="divide-y divide-[#E4E4E7] border border-[#E4E4E7]">
                  {events.map((ev) => (
                    <div
                      key={ev.id}
                      className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4 hover:bg-[#FAFAFA]"
                    >
                      <div>
                        <div className="font-display font-bold text-[#0B0B0D]">{ev.name}</div>
                        <div className="text-xs text-[#52525B] font-mono mt-1">
                          /{ev.slug} • {ev.photo_count} photos • {ev.indexed_face_count} faces •{" "}
                          {ev.index_version || "unindexed"}
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={async () => {
                          const res = await adminApi.syncCloud(token, ev.id);
                          setBanner(
                            `Synced ${res.uploaded_originals} originals, active index ${res.index_version}`
                          );
                          refreshAll();
                        }}
                        className="inline-flex items-center gap-1.5 rounded-full bg-[#22C55E] px-4 py-1.5 text-[11px] font-mono font-bold uppercase text-[#0B0B0D] hover:brightness-95 cursor-pointer"
                      >
                        <CloudUpload className="h-3.5 w-3.5" />
                        Sync Cloud
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* INDEXING JOBS */}
          {section === "jobs" && activeEvent && (
            <div className="border border-[#18181B] bg-white p-6 space-y-6">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-[#E4E4E7]">
                <div>
                  <h2 className="font-display text-lg font-bold uppercase tracking-tight">
                    Indexing Pipeline
                  </h2>
                  <p className="text-xs font-mono text-[#52525B]">
                    Model: <span className="text-[#2F5BFF] font-semibold">{indexProgress?.model_version}</span>
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={async () => {
                      try {
                        await adminApi.startIndexing(token, activeEvent.id, indexFolder);
                        setBanner("Indexing started");
                        refreshAll();
                      } catch (err) {
                        setBanner(err instanceof Error ? err.message : "Failed to start");
                      }
                    }}
                    className="inline-flex items-center gap-1.5 rounded-full bg-[#2F5BFF] px-4 py-2 text-[11px] font-mono font-semibold uppercase text-white hover:bg-[#1D46E8] cursor-pointer"
                  >
                    <Play className="h-3.5 w-3.5" /> Start
                  </button>
                  <button
                    type="button"
                    onClick={() => adminApi.pauseIndexing(token, activeEvent.id).then(refreshAll)}
                    className="inline-flex items-center gap-1.5 border border-[#18181B] px-4 py-2 text-[11px] font-mono uppercase hover:bg-[#F4F5F7] cursor-pointer"
                  >
                    <Pause className="h-3.5 w-3.5" /> Pause
                  </button>
                  <button
                    type="button"
                    onClick={() => adminApi.resumeIndexing(token, activeEvent.id).then(refreshAll)}
                    className="inline-flex items-center gap-1.5 border border-[#18181B] px-4 py-2 text-[11px] font-mono uppercase hover:bg-[#F4F5F7] cursor-pointer"
                  >
                    <RotateCcw className="h-3.5 w-3.5" /> Resume
                  </button>
                  <button
                    type="button"
                    onClick={() => adminApi.cancelIndexing(token, activeEvent.id).then(refreshAll)}
                    className="inline-flex items-center gap-1.5 border border-rose-500 bg-rose-50 px-4 py-2 text-[11px] font-mono uppercase text-rose-800 hover:bg-rose-100 cursor-pointer"
                  >
                    <Square className="h-3.5 w-3.5" /> Cancel
                  </button>
                  <button
                    type="button"
                    onClick={() => adminApi.retryFailed(token, activeEvent.id).then(refreshAll)}
                    className="inline-flex items-center gap-1.5 border border-amber-500 bg-amber-50 px-4 py-2 text-[11px] font-mono uppercase text-amber-900 cursor-pointer"
                  >
                    Retry Failed
                  </button>
                </div>
              </div>

              <div>
                <label className="block text-[11px] font-mono font-semibold uppercase tracking-wider text-[#52525B] mb-1.5">
                  Local Event Folder Path
                </label>
                <input
                  value={indexFolder}
                  onChange={(e) => setIndexFolder(e.target.value)}
                  placeholder="D:\Events\Gala2026\Originals"
                  className="w-full border border-[#18181B] bg-[#FAFAFA] px-3.5 py-2.5 text-sm font-mono"
                />
              </div>

              <div>
                <div className="flex justify-between text-xs font-mono mb-2">
                  <span className="font-bold uppercase text-[#2F5BFF]">
                    {indexProgress?.status || "idle"}
                  </span>
                  <span>
                    {indexProgress?.processed_images ?? 0} / {indexProgress?.total_discovered ?? 0}{" "}
                    images
                  </span>
                </div>
                <div className="h-3 w-full border border-[#18181B] bg-[#F4F5F7] overflow-hidden">
                  <motion.div
                    className="h-full bg-[#2F5BFF]"
                    animate={{
                      width: `${Math.min(
                        100,
                        ((indexProgress?.processed_images ?? 0) /
                          Math.max(1, indexProgress?.total_discovered ?? 1)) *
                          100
                      )}%`,
                    }}
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs font-mono">
                <div className="border border-[#E4E4E7] bg-[#FAFAFA] p-3">
                  <div className="text-[10px] text-[#52525B] uppercase">SPEED</div>
                  <div className="font-bold text-sm mt-1">{indexProgress?.images_per_sec ?? 0} img/s</div>
                </div>
                <div className="border border-[#E4E4E7] bg-[#FAFAFA] p-3">
                  <div className="text-[10px] text-[#52525B] uppercase">DETECTED FACES</div>
                  <div className="font-bold text-sm mt-1">{indexProgress?.detected_faces ?? 0}</div>
                </div>
                <div className="border border-[#E4E4E7] bg-[#FAFAFA] p-3">
                  <div className="text-[10px] text-[#52525B] uppercase">RAM / CPU</div>
                  <div className="font-bold text-sm mt-1">
                    {indexProgress?.ram_used_mb ?? 0} MB / {indexProgress?.cpu_percent ?? 0}%
                  </div>
                </div>
                <div className="border border-[#E4E4E7] bg-[#FAFAFA] p-3">
                  <div className="text-[10px] text-[#52525B] uppercase">SKIPPED / FAILED</div>
                  <div className="font-bold text-sm mt-1">
                    {indexProgress?.skipped_images ?? 0} / {indexProgress?.failed_images ?? 0}
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* PHOTO LIBRARY */}
          {section === "library" && activeEvent && (
            <div className="space-y-5">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div className="flex flex-wrap items-center gap-2">
                  <div className="relative">
                    <Search className="h-3.5 w-3.5 text-[#52525B] absolute left-3 top-2.5" />
                    <input
                      value={photoSearch}
                      onChange={(e) => setPhotoSearch(e.target.value)}
                      placeholder="Filter filename..."
                      className="border border-[#18181B] bg-white pl-8 pr-3 py-2 text-xs font-mono"
                    />
                  </div>
                  <select
                    value={photoFilter}
                    onChange={(e) => setPhotoFilter(e.target.value)}
                    className="border border-[#18181B] bg-white px-3 py-2 text-xs font-mono"
                  >
                    <option value="all">ALL ({photoCounts.total ?? 0})</option>
                    <option value="indexed">INDEXED ({photoCounts.indexed ?? 0})</option>
                    <option value="failed">FAILED ({photoCounts.failed ?? 0})</option>
                    <option value="pending">PENDING ({photoCounts.pending ?? 0})</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-4">
                {photos.map((p) => (
                  <div key={p.id} className="border border-[#18181B] bg-white flex flex-col">
                    <div className="aspect-[4/3] bg-[#F4F5F7] relative border-b border-[#E4E4E7]">
                      {p.thumbnail_url ? (
                        <img
                          src={resolveApiUrl(p.thumbnail_url)}
                          alt={p.original_filename}
                          className="h-full w-full object-cover"
                        />
                      ) : (
                        <div className="h-full flex items-center justify-center text-xs font-mono text-[#52525B]">
                          No preview
                        </div>
                      )}
                      <span className="absolute top-2 right-2 bg-[#0B0B0D] px-2 py-0.5 text-[10px] font-mono font-bold text-white">
                        {p.face_count} FACES
                      </span>
                    </div>
                    <div className="p-3 flex items-center justify-between gap-2 text-xs">
                      <div className="min-w-0">
                        <div className="truncate font-mono font-semibold text-[#0B0B0D]">
                          {p.original_filename}
                        </div>
                        <div className="text-[10px] text-[#52525B] font-mono mt-0.5">
                          {p.indexing_status} • {p.width}×{p.height}
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={async () => {
                          await adminApi.deletePhoto(token, activeEvent.id, p.id);
                          refreshAll();
                        }}
                        title="Delete photo"
                        className="p-1.5 border border-transparent hover:border-rose-500 text-[#52525B] hover:text-rose-600 cursor-pointer"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* FACE INDEX */}
          {section === "index" && activeEvent && (
            <div className="border border-[#18181B] bg-white p-6 space-y-5">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                <div>
                  <h2 className="font-display text-lg font-bold uppercase tracking-tight">
                    FAISS Vector Index Versions
                  </h2>
                  <p className="text-xs font-mono text-[#52525B] mt-1">
                    Active version:{" "}
                    <span className="text-[#2F5BFF] font-semibold">
                      {activeEvent.index_version || "None"}
                    </span>
                  </p>
                </div>
                <button
                  type="button"
                  onClick={async () => {
                    const res = await adminApi.rebuildIndex(token, activeEvent.id);
                    setBanner(`Rebuilt index ${res.index_version} (${res.rebuilt_faces} faces)`);
                    refreshAll();
                  }}
                  className="inline-flex items-center gap-2 rounded-full bg-[#2F5BFF] px-5 py-2 text-xs font-mono font-semibold uppercase text-white hover:bg-[#1D46E8] cursor-pointer"
                >
                  <FolderSync className="h-3.5 w-3.5" />
                  Rebuild &amp; Publish
                </button>
              </div>

              <div className="overflow-x-auto border border-[#E4E4E7]">
                <table className="w-full text-left text-xs font-mono">
                  <thead className="bg-[#F4F5F7] text-[#52525B] border-b border-[#18181B] text-[10px] uppercase">
                    <tr>
                      <th className="py-2.5 px-4">Version</th>
                      <th className="py-2.5 px-4">Model</th>
                      <th className="py-2.5 px-4">Faces</th>
                      <th className="py-2.5 px-4">SHA-256</th>
                      <th className="py-2.5 px-4">Status</th>
                      <th className="py-2.5 px-4 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E4E4E7]">
                    {indexVersions.map((v) => (
                      <tr key={v.id}>
                        <td className="py-3 px-4 font-semibold text-[#0B0B0D]">{v.version}</td>
                        <td className="py-3 px-4 text-[#52525B]">{v.model_version}</td>
                        <td className="py-3 px-4">{v.face_count}</td>
                        <td className="py-3 px-4 text-[#52525B]">{v.checksum.slice(0, 14)}...</td>
                        <td className="py-3 px-4">
                          <span
                            className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase ${
                              v.status === "active"
                                ? "bg-[#22C55E] text-[#0B0B0D]"
                                : "bg-zinc-200 text-zinc-700"
                            }`}
                          >
                            {v.status}
                          </span>
                        </td>
                        <td className="py-3 px-4 text-right">
                          {v.status !== "active" && (
                            <button
                              type="button"
                              onClick={() =>
                                adminApi
                                  .activateIndexVersion(token, activeEvent.id, v.version)
                                  .then(refreshAll)
                              }
                              className="border border-[#2F5BFF] px-3 py-1 text-[10px] uppercase text-[#2F5BFF] hover:bg-[#2F5BFF] hover:text-white cursor-pointer"
                            >
                              Activate / Rollback
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* SYSTEM HEALTH */}
          {section === "health" && (
            <div className="border border-[#18181B] bg-white p-6 space-y-4">
              <div className="flex items-center gap-2 pb-3 border-b border-[#E4E4E7]">
                <Database className="h-4 w-4 text-[#2F5BFF]" />
                <h2 className="font-display text-base font-bold uppercase tracking-wider">
                  Infrastructure &amp; Worker Telemetry
                </h2>
              </div>
              <pre className="bg-[#0B0B0D] text-zinc-200 p-5 text-xs font-mono overflow-x-auto border border-[#18181B]">
                {JSON.stringify(systemHealth, null, 2)}
              </pre>
            </div>
          )}

          {/* SETTINGS */}
          {section === "settings" && activeEvent && (
            <div className="border border-[#18181B] bg-white p-6 max-w-xl space-y-5">
              <h2 className="font-display text-lg font-bold uppercase tracking-tight">
                Recognition &amp; Retention Settings
              </h2>
              <div>
                <label className="block text-xs font-mono font-semibold uppercase text-[#52525B] mb-2">
                  Cosine Similarity Threshold ({thresholdInput.toFixed(2)})
                </label>
                <input
                  type="range"
                  min={0.25}
                  max={0.75}
                  step={0.01}
                  value={thresholdInput}
                  onChange={(e) => setThresholdInput(parseFloat(e.target.value))}
                  className="w-full accent-[#2F5BFF]"
                />
                <p className="text-[11px] font-mono text-[#52525B] mt-1">
                  Lower values increase recall; higher values reduce false positives. Calibrate via CLI before event launch.
                </p>
              </div>
              <div>
                <label className="block text-xs font-mono font-semibold uppercase text-[#52525B] mb-1.5">
                  Event Retention (Hours)
                </label>
                <input
                  type="number"
                  min={24}
                  max={8760}
                  value={retentionInput}
                  onChange={(e) => setRetentionInput(parseInt(e.target.value, 10) || 720)}
                  className="w-full border border-[#18181B] bg-[#FAFAFA] px-3.5 py-2 text-sm font-mono"
                />
              </div>
              <button
                type="button"
                onClick={async () => {
                  await adminApi.updateEvent(token, activeEvent.id, {
                    similarity_threshold: thresholdInput,
                    retention_hours: retentionInput,
                  });
                  setBanner("Event settings saved");
                  refreshAll();
                }}
                className="rounded-full bg-[#2F5BFF] px-6 py-2.5 text-xs font-mono font-semibold uppercase text-white hover:bg-[#1D46E8] cursor-pointer"
              >
                Save Settings
              </button>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
