export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL !== undefined
    ? process.env.NEXT_PUBLIC_API_BASE_URL.replace(/\/$/, "")
    : "http://localhost:8000";

export function resolveApiUrl(pathOrUrl: string): string {
  if (!pathOrUrl) return "";
  if (pathOrUrl.startsWith("http://") || pathOrUrl.startsWith("https://")) {
    return pathOrUrl;
  }
  return `${API_BASE}${pathOrUrl.startsWith("/") ? "" : "/"}${pathOrUrl}`;
}

export interface PublicEventInfo {
  id: string;
  name: string;
  slug: string;
  event_date: string;
  status: string;
  photo_count: number;
  index_ready: boolean;
  privacy_notice?: string;
  retention_hours?: number;
}

export interface GuestSessionResponse {
  session_id: string;
  event_id: string;
  event_name: string;
  token: string;
  expires_at: string;
}

export interface DetectedSelfieFace {
  index: number;
  bbox: { x: number; y: number; width: number; height: number };
  confidence: number;
  blur_score: number;
}

export interface SelfieValidationResponse {
  status: "ready" | "select_face" | "invalid";
  message: string;
  image_width: number;
  image_height: number;
  usable_faces: DetectedSelfieFace[];
  rejected_faces: Array<{ bbox: Record<string, number>; reason: string }>;
}

export interface SearchJobStatusResponse {
  job_id: string;
  status: "queued" | "processing" | "completed" | "failed";
  match_count: number;
  error_message?: string | null;
  submitted_at?: string;
  completed_at?: string | null;
}

export interface PhotoMatchItem {
  photo_id: string;
  filename: string;
  width: number;
  height: number;
  file_size: number;
  thumbnail_url: string | null;
  similarity_score: number;
  confidence_band: string;
}

export interface SearchResultsResponse {
  job_id: string;
  status: string;
  total: number;
  items: PhotoMatchItem[];
}

export interface ZipStatusResponse {
  download_job_id: string;
  status: "queued" | "building" | "ready" | "failed" | "expired";
  processed_files: number;
  total_files: number;
  file_size: number;
  download_url?: string | null;
  expires_at?: string | null;
  error_message?: string | null;
}

export interface AdminEvent {
  id: string;
  name: string;
  slug: string;
  event_date: string;
  status: string;
  photo_count: number;
  indexed_face_count: number;
  index_version: string | null;
  similarity_threshold: number;
  retention_hours: number;
  source_type: string;
  source_ref: string | null;
  created_at: string;
}

export interface AdminOverviewResponse {
  active_event: AdminEvent | null;
  events_count: number;
  metrics: {
    total_photos: number;
    indexed_photos: number;
    failed_photos: number;
    skipped_photos: number;
    storage_bytes: number;
    indexed_faces: number;
    guest_sessions: number;
    total_searches: number;
    successful_matches: number;
    no_match_searches: number;
    queue_backlog: number;
    avg_search_latency_ms: number;
    total_downloads: number;
    search_timeline: Array<{ bucket: string; searches: number; matches: number }>;
  };
  system: {
    api_status: string;
    worker: Record<string, unknown>;
    queue: Record<string, number>;
    cpu_percent: number;
    ram_percent: number;
  };
  recent_activity: Array<{
    id: string;
    actor_type: string;
    actor_id: string;
    action: string;
    details_json: string;
    created_at: string;
  }>;
}

async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, init);
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body?.detail) detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      // ignore non-json errors
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const publicApi = {
  listEvents: () => apiFetch<PublicEventInfo[]>("/api/v1/events"),
  getEvent: (slug: string) => apiFetch<PublicEventInfo>(`/api/v1/events/${encodeURIComponent(slug)}`),
  health: () => apiFetch<Record<string, unknown>>("/api/v1/health"),
};

export const guestApi = {
  createSession: (eventSlug: string, consentAccepted: boolean) =>
    apiFetch<GuestSessionResponse>("/api/v1/guest/sessions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ event_slug: eventSlug, consent_accepted: consentAccepted }),
    }),

  validateSelfie: (token: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return apiFetch<SelfieValidationResponse>("/api/v1/guest/selfie/validate", {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
      body: form,
    });
  },

  submitSearch: (token: string, file: File, selectedFaceIndex?: number, idempotencyKey?: string) => {
    const form = new FormData();
    form.append("file", file);
    if (selectedFaceIndex !== undefined) {
      form.append("selected_face_index", String(selectedFaceIndex));
    }
    const headers: Record<string, string> = { Authorization: `Bearer ${token}` };
    if (idempotencyKey) headers["X-Idempotency-Key"] = idempotencyKey;
    return apiFetch<{ job_id: string; status: string; deduplicated: boolean }>(
      "/api/v1/guest/search",
      { method: "POST", headers, body: form }
    );
  },

  getSearchStatus: (token: string, jobId: string) =>
    apiFetch<SearchJobStatusResponse>(`/api/v1/guest/search/${jobId}`, {
      headers: { Authorization: `Bearer ${token}` },
    }),

  getResults: (token: string, jobId: string, limit = 100, offset = 0) =>
    apiFetch<SearchResultsResponse>(
      `/api/v1/guest/search/${jobId}/results?limit=${limit}&offset=${offset}`,
      { headers: { Authorization: `Bearer ${token}` } }
    ),

  getSingleDownloadUrl: (token: string, photoId: string) =>
    apiFetch<{ photo_id: string; filename: string; download_url: string; expires_in_seconds: number }>(
      `/api/v1/guest/downloads/photo/${photoId}`,
      { method: "POST", headers: { Authorization: `Bearer ${token}` } }
    ),

  startZipDownload: (
    token: string,
    payload: { search_job_id?: string; photo_ids?: string[]; download_all?: boolean }
  ) =>
    apiFetch<{ download_job_id: string; status: string; total_files: number }>(
      "/api/v1/guest/downloads/zip",
      {
        method: "POST",
        headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }
    ),

  getZipStatus: (token: string, downloadJobId: string) =>
    apiFetch<ZipStatusResponse>(`/api/v1/guest/downloads/zip/${downloadJobId}`, {
      headers: { Authorization: `Bearer ${token}` },
    }),
};

export const adminApi = {
  login: (username: string, password: string) =>
    apiFetch<{ token: string; username: string; role: string }>("/api/v1/admin/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    }),

  overview: (token: string, eventId?: string) =>
    apiFetch<AdminOverviewResponse>(
      `/api/v1/admin/overview${eventId ? `?event_id=${encodeURIComponent(eventId)}` : ""}`,
      { headers: { Authorization: `Bearer ${token}` } }
    ),

  listEvents: (token: string) =>
    apiFetch<AdminEvent[]>("/api/v1/admin/events", {
      headers: { Authorization: `Bearer ${token}` },
    }),

  createEvent: (
    token: string,
    payload: {
      name: string;
      slug: string;
      event_date: string;
      similarity_threshold?: number;
      source_type?: string;
      source_ref?: string;
    }
  ) =>
    apiFetch<AdminEvent>("/api/v1/admin/events", {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  updateEvent: (token: string, eventId: string, payload: Partial<AdminEvent>) =>
    apiFetch<AdminEvent>(`/api/v1/admin/events/${eventId}`, {
      method: "PATCH",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  listPhotos: (token: string, eventId: string, statusFilter?: string, search?: string) => {
    const params = new URLSearchParams({ limit: "120" });
    if (statusFilter && statusFilter !== "all") params.set("status_filter", statusFilter);
    if (search) params.set("search", search);
    return apiFetch<{
      counts: Record<string, number>;
      items: Array<{
        id: string;
        original_filename: string;
        width: number;
        height: number;
        file_size: number;
        indexing_status: string;
        face_count: number;
        error_message?: string;
        thumbnail_url?: string | null;
      }>;
    }>(`/api/v1/admin/events/${eventId}/photos?${params.toString()}`, {
      headers: { Authorization: `Bearer ${token}` },
    });
  },

  deletePhoto: (token: string, eventId: string, photoId: string) =>
    apiFetch<{ deleted: boolean; removed_embeddings: number }>(
      `/api/v1/admin/events/${eventId}/photos/${photoId}`,
      { method: "DELETE", headers: { Authorization: `Bearer ${token}` } }
    ),

  getOriginalUrl: (token: string, eventId: string, photoId: string) =>
    apiFetch<{ download_url: string }>(
      `/api/v1/admin/events/${eventId}/photos/${photoId}/original-url`,
      { headers: { Authorization: `Bearer ${token}` } }
    ),

  startIndexing: (token: string, eventId: string, sourceRef: string) =>
    apiFetch<{ status: string; total_discovered: number }>(
      `/api/v1/admin/events/${eventId}/index/start`,
      {
        method: "POST",
        headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
        body: JSON.stringify({ source_type: "local", source_ref: sourceRef, publish_bundle: true }),
      }
    ),

  pauseIndexing: (token: string, eventId: string) =>
    apiFetch<{ status: string }>(`/api/v1/admin/events/${eventId}/index/pause`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
    }),

  resumeIndexing: (token: string, eventId: string) =>
    apiFetch<{ status: string }>(`/api/v1/admin/events/${eventId}/index/resume`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
    }),

  cancelIndexing: (token: string, eventId: string) =>
    apiFetch<{ status: string }>(`/api/v1/admin/events/${eventId}/index/cancel`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
    }),

  retryFailed: (token: string, eventId: string) =>
    apiFetch<{ reset_count: number; queued_retry: number }>(
      `/api/v1/admin/events/${eventId}/index/retry-failed`,
      { method: "POST", headers: { Authorization: `Bearer ${token}` } }
    ),

  indexProgress: (token: string, eventId: string) =>
    apiFetch<{
      status: string;
      total_discovered: number;
      processed_images: number;
      remaining_images: number;
      detected_faces: number;
      skipped_images: number;
      failed_images: number;
      current_batch: number;
      images_per_sec: number;
      eta_seconds: number | null;
      cpu_percent: number;
      ram_used_mb: number;
      gpu_util_percent: number | null;
      gpu_mem_used_mb: number | null;
      model_version: string;
      index_version: string | null;
    }>(`/api/v1/admin/events/${eventId}/index/progress`, {
      headers: { Authorization: `Bearer ${token}` },
    }),

  syncCloud: (token: string, eventId: string) =>
    apiFetch<{
      uploaded_originals: number;
      skipped_existing: number;
      index_version: string | null;
    }>(`/api/v1/admin/events/${eventId}/sync-cloud`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
    }),

  listIndexVersions: (token: string, eventId: string) =>
    apiFetch<
      Array<{
        id: string;
        version: string;
        checksum: string;
        model_version: string;
        face_count: number;
        created_at: string;
        status: string;
      }>
    >(`/api/v1/admin/events/${eventId}/index-versions`, {
      headers: { Authorization: `Bearer ${token}` },
    }),

  activateIndexVersion: (token: string, eventId: string, version: string) =>
    apiFetch<Record<string, unknown>>(
      `/api/v1/admin/events/${eventId}/index-versions/${version}/activate`,
      { method: "POST", headers: { Authorization: `Bearer ${token}` } }
    ),

  rebuildIndex: (token: string, eventId: string) =>
    apiFetch<{ rebuilt_faces: number; index_version: string }>(
      `/api/v1/admin/events/${eventId}/index/rebuild`,
      { method: "POST", headers: { Authorization: `Bearer ${token}` } }
    ),

  health: (token: string) =>
    apiFetch<Record<string, unknown>>("/api/v1/admin/health", {
      headers: { Authorization: `Bearer ${token}` },
    }),
};
