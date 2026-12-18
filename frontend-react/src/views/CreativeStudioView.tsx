/* Jalora Creative Studio View — professional multitrack editor + AI generation.

Models the industry-standard workspace layout (DaVinci Resolve / Adobe Premiere /
Final Cut Pro): a media bin, a source/program preview + multitrack timeline, and a
context-aware inspector, plus AI image/video generation, transcription, versioned
history and collaboration shares. All editing is persisted to the real Creative
Studio backend (see plans/jalora-creative-studio-implementation-plan.md).
*/
import { useState, useEffect, useRef, useCallback } from "react";
import type { Dispatch, FormEvent, MutableRefObject, SetStateAction } from "react";
import { api, mediaUrl } from "../lib/api";
import { registerBackHandler } from "../lib/backNavigation";
import { observeScrollProgress } from "../lib/scrollProgress";
import * as THREE from "three";
// --------------------------------------------------------------------------- types

type MediaType = "image" | "video" | "audio";

interface MediaAsset {
  id: string;
  project_id?: string | null;
  filename: string;
  file_type: MediaType;
  source?: string;
  size_bytes: number;
  duration?: number | null;
  width?: number | null;
  height?: number | null;
  thumbnail_url?: string | null;
  metadata?: Record<string, unknown>;
  url?: string;
  file_path?: string;
  created_at?: string | null;
}

interface TimelineClip {
  id: string;
  track_id: string;
  asset_id?: string | null;
  clip_type: string;
  name?: string | null;
  start_time: number;
  duration: number;
  trim_start: number;
  trim_end: number;
  speed: number;
  opacity: number;
  z_index: number;
  link_group?: string | null;
  transform: Record<string, unknown>;
  effects: Record<string, unknown>;
  keyframes: Record<string, unknown>;
  text: Record<string, unknown>;
}

interface TimelineTrack {
  id: string;
  track_index: number;
  track_type: string;
  name: string;
  is_muted: boolean;
  is_locked: boolean;
  is_hidden: boolean;
  is_solo: boolean;
  volume: number;
  clips: TimelineClip[];
}

interface ProjectDetail {
  id: string;
  title: string;
  description?: string | null;
  project_type: string;
  aspect_ratio: string;
  status?: string;
  settings: Record<string, unknown>;
  thumbnail_url?: string | null;
  tracks: TimelineTrack[];
  assets: MediaAsset[];
  transcripts: TranscriptSegment[];
  created_at?: string | null;
  updated_at?: string | null;
}

interface Project {
  id: string;
  title: string;
  description?: string | null;
  project_type: string;
  thumbnail_url?: string | null;
  created_at?: string | null;
}

interface Template {
  id: string;
  title: string;
  category: string;
  kind: string;
  aspect_ratio?: string;
  preview_url?: string | null;
  tags?: unknown[];
  is_public?: boolean;
  data?: Record<string, unknown>;
}

interface EffectPreset {
  id: string;
  name: string;
  kind: string;
  category: string;
  params: Record<string, unknown>;
  is_builtin: boolean;
}

interface BrandKit {
  id: string;
  name: string;
  colors: string[];
  fonts: string[];
  logo_asset_id?: string | null;
  created_at?: string | null;
}

interface TranscriptSegment {
  id?: string;
  asset_id?: string | null;
  start_time: number;
  end_time: number;
  text: string;
  is_filler: boolean;
}

interface Share {
  id: string;
  role: "viewer" | "editor";
  shared_with_email?: string | null;
  shared_with_user_id?: string | null;
  token?: string | null;
  expires_at?: string | null;
  created_at?: string | null;
}

interface Version {
  id: string;
  version_no: number;
  label?: string | null;
  created_at?: string | null;
}

interface GenJob {
  id: string;
  kind: string;
  provider?: string;
  model?: string;
  status: string;
  progress_pct?: number;
  message?: string;
  error_code?: string | null;
  error_message?: string | null;
  outputs?: {
    asset_id?: string;
    url?: string;
    filename?: string;
    file_type?: MediaType;
    size_bytes?: number;
    meta?: Record<string, unknown>;
  }[];
  created_at?: string;
}

interface RenderJob {
  id: string;
  kind: string;
  status: string;
  progress_pct?: number;
  message?: string;
  output_url?: string | null;
  output_asset_id?: string | null;
  settings?: Record<string, unknown>;
  error_message?: string | null;
  created_at?: string;
}

interface PlanOp {
  op: string;
  [k: string]: unknown;
}

interface AiPlan {
  ops: PlanOp[];
  planner: string;
  errors?: string[];
  explanation: string;
}

interface ToastFn {
  (msg: string, err?: boolean): void;
}

// Drag state shared between timeline rail and clip blocks.
type ClipDrag = {
  kind: "move" | "trim";
  clip: TimelineClip;
  startX: number;
  start: number;
  width: number;
} | null;

// --------------------------------------------------------------------------- helpers

function fmtTime(t: number | null | undefined): string {
  if (t == null || !isFinite(t)) return "00:00.00";
  const total = Math.max(0, t);
  const m = Math.floor(total / 60);
  const s = total - m * 60;
  return `${String(m).padStart(2, "0")}:${String(s.toFixed(2)).padStart(5, "0")}`;
}

function num(v: unknown, def = 0): number {
  const n = Number(v);
  return Number.isFinite(n) ? n : def;
}

function assetDuration(a: MediaAsset | null | undefined): number {
  return num(a?.duration, 5) || 5;
}

function friendlyPreset(p: string): string {
  return p.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

// --------------------------------------------------------------------------- Projects

function ProjectsView({
  projects, onOpen, onUpdated, toast,
}: {
  projects: Project[];
  onOpen: (id: string) => void;
  onUpdated: () => void;
  toast: ToastFn;
}) {
  const [showNew, setShowNew] = useState(false);
  const [title, setTitle] = useState("");
  const [type, setType] = useState("video");
  const [busy, setBusy] = useState(false);

  const create = async (e: FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;
    setBusy(true);
    try {
      const res = await api<{ success: boolean; project: Project }>(
        "/api/creative/projects", { method: "POST", body: { title, project_type: type } });
      if (res.success) {
        toast("Project created"); setShowNew(false); setTitle("");
        onUpdated(); onOpen(res.project.id);
      }
    } catch (err: unknown) {
      toast((err as Error).message || "Create failed", true);
    } finally {
      setBusy(false);
    }
  };

  const duplicate = async (id: string) => {
    try {
      await api<{ success: boolean }>("/api/creative/projects/" + id + "/duplicate", { method: "POST" });
      toast("Project duplicated"); onUpdated();
    } catch (err: unknown) {
      toast((err as Error).message || "Duplicate failed", true);
    }
  };

  const rename = async (id: string, newTitle: string) => {
    try {
      await api<{ success: boolean }>("/api/creative/projects/" + id,
        { method: "PATCH", body: { title: newTitle } });
      onUpdated();
    } catch (err: unknown) {
      toast((err as Error).message || "Rename failed", true);
    }
  };

  const del = async (id: string) => {
    if (!confirm("Delete this project? This cannot be undone.")) return;
    try {
      await api<{ success: boolean }>("/api/creative/projects/" + id, { method: "DELETE" });
      toast("Project deleted"); onUpdated();
    } catch (err: unknown) {
      toast((err as Error).message || "Delete failed", true);
    }
  };

  return (
    <div style={{ maxWidth: 1200, width: "100%", margin: "0 auto" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 20 }}>
        <div>
          <h1 style={{ fontSize: 22, fontWeight: 700 }}>Your Creative Projects</h1>
          <p style={{ fontSize: 13, color: "var(--text-dim)", marginTop: 4 }}>
            Videos, images, and AI generation sessions.
          </p>
        </div>
        <button onClick={() => setShowNew(true)} className="btn primary"
          style={{ padding: "10px 18px", fontWeight: 600, fontSize: 13 }}>+ New Project</button>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill,minmax(280px,1fr))", gap: 20 }}>
        {projects.map((p) => (
          <div key={p.id} onClick={() => onOpen(p.id)}
            style={{ background: "var(--bg-2)", border: "1px solid var(--border)", borderRadius: 12,
              padding: 16, cursor: "pointer" }}>
            <div style={{ height: 140, borderRadius: 8, background: "var(--bg-3)", marginBottom: 12,
              border: "1px solid var(--border)", display: "flex", alignItems: "center",
              justifyContent: "center", position: "relative" }}>
              {p.thumbnail_url ? (
                <img src={mediaUrl(p.thumbnail_url)} alt={p.title}
                  style={{ width: "100%", height: "100%", objectFit: "cover" }} />
              ) : (
                <span style={{ fontSize: 36 }}>🎬</span>
              )}
              <span style={{ position: "absolute", top: 8, right: 8, fontSize: 10,
                textTransform: "uppercase", padding: "2px 6px", borderRadius: 4,
                background: "rgba(0,0,0,0.7)" }}>{p.project_type}</span>
            </div>
            <h3 style={{ fontSize: 15, fontWeight: 600, whiteSpace: "nowrap", overflow: "hidden",
              textOverflow: "ellipsis" }}>{p.title}</h3>
            <p style={{ fontSize: 12, color: "var(--text-dim)", marginTop: 4 }}>
              Updated {p.created_at ? new Date(p.created_at).toLocaleDateString() : "Recently"}
            </p>
            <div style={{ display: "flex", gap: 6, marginTop: 8 }}>
              <button onClick={(e) => { e.stopPropagation(); duplicate(p.id); }}
                className="btn small" title="Duplicate">📄</button>
              <button onClick={(e) => { e.stopPropagation(); const t = prompt("New title", p.title); if (t) rename(p.id, t); }}
                className="btn small" title="Rename">✏️</button>
              <button onClick={(e) => { e.stopPropagation(); del(p.id); }}
                className="btn small danger" title="Delete">🗑</button>
            </div>
          </div>
        ))}
        {projects.length === 0 && (
          <div style={{ gridColumn: "span 3", textAlign: "center", padding: 60, color: "var(--text-dim)" }}>
            No projects found. Create your first project to get started.
          </div>
        )}
      </div>

      {showNew && (
        <div style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.8)", display: "flex",
          alignItems: "center", justifyContent: "center", zIndex: 1000, padding: 16 }}>
          <div style={{ background: "var(--bg-2)", border: "1px solid var(--border)", borderRadius: 16,
            maxWidth: 420, width: "100%", padding: 24 }}>
            <h2 style={{ fontSize: 18, fontWeight: 700, marginBottom: 16 }}>New Creative Project</h2>
            <form onSubmit={create} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
              <div>
                <label style={{ fontSize: 12, fontWeight: 600, color: "var(--text-dim)" }}>Title</label>
                <input type="text" value={title} onChange={(e) => setTitle(e.target.value)}
                  placeholder="e.g. Cinematic Travel Vlog" style={{ width: "100%" }} required />
              </div>
              <div>
                <label style={{ fontSize: 12, fontWeight: 600, color: "var(--text-dim)" }}>Project Type</label>
                <select value={type} onChange={(e) => setType(e.target.value)} style={{ width: "100%" }}>
                  <option value="video">Multitrack Video Editor</option>
                  <option value="image">Advanced Image Studio</option>
                  <option value="audio">Audio & Voice Studio</option>
                </select>
              </div>
              <div style={{ display: "flex", justifyContent: "flex-end", gap: 10 }}>
                <button type="button" onClick={() => setShowNew(false)} className="btn">Cancel</button>
                <button type="submit" disabled={busy} className="btn primary">
                  {busy ? "Creating..." : "Create"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}

// ---- AI Image generation -----------------------------------------------------

function OfflineBanner() {
  return (
    <div style={{ background: "rgba(255,184,0,0.15)", border: "1px solid rgba(255,184,0,0.4)",
      borderRadius: 8, padding: "10px 14px", fontSize: 12, color: "#ffd43b" }}>
      <strong>Local mode:</strong> This device can create a basic procedural image without a cloud key.
      It is labeled non-AI and is not suitable for accurate portraits or photorealistic scenes.
      Connect a supported image provider for model-generated results.
    </div>
  );
}

function Sel({ label, value, onChange, options }: {
  label: string; value: string; onChange: (v: string) => void;
  options: [string, string][];
}) {
  return (
    <div style={{ flex: 1, minWidth: 140 }}>
      <label style={{ fontSize: 12, fontWeight: 600, color: "var(--text-dim)", marginBottom: 6 }}>
        {label}
      </label>
      <select value={value} onChange={(e) => onChange(e.target.value)} style={{ width: "100%" }}>
        {options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
      </select>
    </div>
  );
}

function ImageGenView({ toast }: { toast: ToastFn }) {
  const [prompt, setPrompt] = useState("");
  const [negative, setNegative] = useState("");
  const [aspect, setAspect] = useState("16:9");
  const [generationMode, setGenerationMode] = useState("cinematic");
  const [resolution, setResolution] = useState("1080p");
  const [provider, setProvider] = useState("auto");
  const [seed, setSeed] = useState("");
  const [strength, setStrength] = useState(0.75);
  const [refAsset, setRefAsset] = useState<string>("");
  const [maskAsset, setMaskAsset] = useState<string>("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<MediaAsset | null>(null);
  const [job, setJob] = useState<GenJob | null>(null);
  const [pollId, setPollId] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [grounding, setGrounding] = useState<Record<string, unknown> | null>(null);
  const [stockQuery, setStockQuery] = useState("");
  const [stockKind, setStockKind] = useState("image");
  const [stockItems, setStockItems] = useState<Array<Record<string, unknown>>>([]);
  const [stockBusy, setStockBusy] = useState(false);
  const searchStock = async () => {
    if (!stockQuery.trim()) return;
    setStockBusy(true);
    try {
      const res = await api<{ success: boolean; items: Array<Record<string, unknown>> }>(
        `/api/creative/stock/search?query=${encodeURIComponent(stockQuery.trim())}&kind=${encodeURIComponent(stockKind)}&per_page=16`,
      );
      setStockItems(res.items || []);
    } catch (err: unknown) {
      toast((err as Error).message || "Stock search failed", true);
    } finally {
      setStockBusy(false);
    }
  };
  const resolveTrends = async () => {
    if (!prompt.trim()) return;
    try {
      const res = await api<{ success: boolean; grounding: Record<string, unknown> }>(
        "/api/creative/trends/resolve",
        { method: "POST", body: { prompt } },
      );
      setGrounding(res.grounding);
      toast("Prompt grounding updated");
    } catch (err: unknown) {
      toast((err as Error).message || "Trend grounding failed", true);
    }
  };

  const gen = async () => {
    if (!prompt.trim()) return;
    setBusy(true);
    setErrorMessage(null);
    try {
      const body: Record<string, unknown> = {
        prompt, aspect_ratio: aspect, provider, num_variations: 1, strength,
        generation_mode: generationMode, resolution,
      };
      if (negative.trim()) body.negative_prompt = negative;
      if (seed.trim()) body.seed = parseInt(seed, 10);
      if (refAsset) body.reference_asset_id = refAsset;
      if (maskAsset) body.mask_asset_id = maskAsset;
      if (provider === "openai" || provider === "google") {
        // cloud providers ignore strength/mask; harmless to omit
        delete body.strength;
      }
      const res = await api<{ success: boolean; job?: GenJob }>(
        "/api/creative/generate/image/jobs", { method: "POST", body });
      if (res.success && res.job) {
        setResult(null);
        setJob(res.job);
        setPollId(res.job.id);
        toast("Image generation started");
      }
    } catch (err: unknown) {
      const message = (err as Error).message || "Image generation failed";
      setErrorMessage(message);
      toast(message, true);
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    if (!pollId) return;
    const iv = window.setInterval(async () => {
      try {
        const res = await api<{ success: boolean; job?: GenJob }>(
          "/api/creative/generation-jobs/" + pollId);
        const current = res.job;
        if (!current) return;
        setJob(current);
        if (current.status === "completed" && current.outputs?.length) {
          const output = current.outputs[0];
          setResult({
            id: output.asset_id || current.id,
            filename: output.filename || "generated-image",
            file_type: "image",
            size_bytes: output.size_bytes || 0,
            url: mediaUrl(output.url || ""),
            metadata: output.meta || {},
          });
          setPollId(null);
          toast(output.meta?.ai === false
            ? "Image created with the labeled local fallback"
            : "Image generated");
        } else if (current.status === "failed" || current.status === "cancelled") {
          const message = current.error_message || current.message || "Image generation failed";
          setErrorMessage(message);
          setPollId(null);
          toast(message, true);
        }
      } catch (err: unknown) {
        const message = (err as Error).message || "Image status check failed";
        setErrorMessage(message);
        setPollId(null);
        toast(message, true);
      }
    }, 1200);
    return () => window.clearInterval(iv);
  }, [pollId, toast]);

  const cancel = async () => {
    if (!job) return;
    try {
      await api<{ success: boolean }>(
        "/api/creative/generation-jobs/" + job.id + "/cancel", { method: "POST" });
    } catch (err: unknown) {
      toast((err as Error).message || "Cancel failed", true);
    }
    setPollId(null);
  };
  const isRunning = job?.status === "queued" || job?.status === "running";

  return (
    <div style={{ maxWidth: 820, width: "100%", margin: "0 auto" }}>
      <h1 style={{ fontSize: 22, fontWeight: 700, marginBottom: 16 }}>AI Image Generator &amp; Inpainting Studio</h1>
      <div style={{ background: "var(--bg-2)", border: "1px solid var(--border)", borderRadius: 16,
        padding: 24, display: "flex", flexDirection: "column", gap: 16 }}>
        <div>
          <label style={{ fontSize: 12, fontWeight: 600, color: "var(--text-dim)" }}>Prompt / Description</label>
          <textarea value={prompt} onChange={(e) => setPrompt(e.target.value)} rows={3}
            placeholder="Cinematic portrait of a cyberpunk explorer in neon rain, 8k..." style={{ width: "100%" }} />
          <div style={{ display: "flex", justifyContent: "flex-end", marginTop: 6 }}>
            <button type="button" className="btn small" onClick={() => void resolveTrends()}>
              Resolve current facts / trends
            </button>
          </div>
          {grounding && (
            <div style={{ marginTop: 8, fontSize: 11, color: "var(--text-dim)",
              border: "1px solid var(--border)", borderRadius: 8, padding: 10,
              background: "var(--bg-3)" }}>
              {grounding.entity ? <>Resolved entity: <strong>{String(grounding.entity)}</strong><br /></> : null}
              {grounding.office ? <>Office: {String(grounding.office)}<br /></> : null}
              {grounding.source ? <>Source: {String(grounding.source)}<br /></> : null}
              Synthetic/public-figure disclaimer: {String(grounding.policy || "AI-generated label recommended")}
            </div>
          )}
        </div>
        <div>
          <label style={{ fontSize: 12, fontWeight: 600, color: "var(--text-dim)" }}>Negative Prompt</label>
          <textarea value={negative} onChange={(e) => setNegative(e.target.value)} rows={2}
            placeholder="deformed hands, blurry, low quality, watermark..." style={{ width: "100%" }} />
        </div>
        <div style={{ display: "flex", gap: 16, flexWrap: "wrap" }}>
          <Sel label="Aspect" value={aspect} onChange={setAspect}
            options={[["16:9", "16:9 Landscape"], ["9:16", "9:16 Vertical"], ["1:1", "1:1 Square"], ["4:5", "4:5 Portrait"], ["4:3", "4:3 Standard"]]} />
          <Sel label="Style mode" value={generationMode} onChange={setGenerationMode}
            options={[["cinematic", "Cinematic"], ["photorealistic", "Photorealistic"],
              ["stylized_3d", "Stylized 3D"], ["editorial", "Editorial illustration"]]} />
          <Sel label="Target resolution" value={resolution} onChange={setResolution}
            options={[["1080p", "1080p"], ["2k", "2K"], ["4k", "4K"]]} />
          <Sel label="Provider" value={provider} onChange={setProvider}
            options={[["auto", "Auto"], ["openai", "OpenAI (GPT Image 1)"],
              ["google", "Google (Gemini)"], ["local-ai", "Local AI (SDXL-Lightning)"],
              ["local", "Local (Procedural)"]]} />
          <div style={{ flex: 1, minWidth: 100 }}>
            <label style={{ fontSize: 12, fontWeight: 600, color: "var(--text-dim)" }}>Seed</label>
            <input type="number" value={seed} onChange={(e) => setSeed(e.target.value)}
              placeholder="Random" style={{ width: "100%" }} />
          </div>
          <div style={{ flex: 1, minWidth: 100 }}>
            <label style={{ fontSize: 12, fontWeight: 600, color: "var(--text-dim)" }}>Reference asset id</label>
            <input type="text" value={refAsset} onChange={(e) => setRefAsset(e.target.value)}
              placeholder="for img2img" style={{ width: "100%" }} />
          </div>
          <div style={{ flex: 1, minWidth: 100 }}>
            <label style={{ fontSize: 12, fontWeight: 600, color: "var(--text-dim)" }}>Mask asset id</label>
            <input type="text" value={maskAsset} onChange={(e) => setMaskAsset(e.target.value)}
              placeholder="for in-painting" style={{ width: "100%" }} />
          </div>
        </div>
        <div style={{ display: "flex", gap: 16, alignItems: "flex-end" }}>
          <div style={{ flex: 1 }}>
            <label style={{ fontSize: 12, fontWeight: 600, color: "var(--text-dim)" }}>
              Img2Img Strength ({strength.toFixed(2)})
            </label>
            <input type="range" min={0} max={1} step={0.05} value={strength}
              onChange={(e) => setStrength(parseFloat(e.target.value) || 0)} style={{ width: "100%" }} />
          </div>
          <button onClick={gen} disabled={busy || !!isRunning} className="btn primary" style={{ padding: "11px 20px" }}>
            {busy ? "Starting..." : isRunning ? "Generating..." : "Generate Image"}
          </button>
          {isRunning && <button className="btn danger small" onClick={cancel}>Cancel</button>}
        </div>
        <p style={{ fontSize: 11, color: "var(--text-dim)", margin: 0 }}>
          Generation runs in a background job. Resolution and style are requests to the selected provider;
          actual output size depends on that provider. Local fallback images are labeled as non-AI.
        </p>
        <div style={{ borderTop: "1px solid var(--border)", paddingTop: 14 }}>
          <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            <strong style={{ fontSize: 13 }}>Royalty-free media</strong>
            <input
              value={stockQuery}
              onChange={(event) => setStockQuery(event.target.value)}
              placeholder="Search Pexels / Pixabay"
              style={{ flex: 1, minWidth: 220 }}
              onKeyDown={(event) => {
                if (event.key === "Enter") void searchStock();
              }}
            />
            <select value={stockKind} onChange={(event) => setStockKind(event.target.value)}>
              <option value="image">Photos</option>
              <option value="video">Videos</option>
            </select>
            <button type="button" className="btn small" disabled={stockBusy}
              onClick={() => void searchStock()}>
              {stockBusy ? "Searching..." : "Search"}
            </button>
          </div>
          {stockItems.length > 0 && (
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill,minmax(150px,1fr))",
              gap: 10, marginTop: 10 }}>
              {stockItems.map((item) => (
                <a key={String(item.id)} href={String(item.url || "")} target="_blank" rel="noreferrer"
                  style={{ color: "inherit", textDecoration: "none", border: "1px solid var(--border)",
                    borderRadius: 8, overflow: "hidden", background: "var(--bg-3)" }}>
                  {item.thumbnail ? (
                    <img src={String(item.thumbnail)} alt={String(item.title)}
                      style={{ width: "100%", height: 100, objectFit: "cover" }} />
                  ) : (
                    <div style={{ height: 100, display: "grid", placeItems: "center",
                      color: "var(--text-dim)", fontSize: 12 }}>Preview unavailable</div>
                  )}
                  <div style={{ padding: 8, fontSize: 11 }}>
                    <strong style={{ display: "block", overflow: "hidden",
                      textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{String(item.title)}</strong>
                    {String(item.provider)} · {String(item.license)}
                  </div>
                </a>
              ))}
            </div>
          )}
        </div>
        {job && isRunning && (
          <div role="status" style={{ border: "1px solid var(--border)", borderRadius: 8,
            padding: 12, background: "var(--bg-3)" }}>
            <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 6 }}>
              {job.provider || "auto"} · {job.status}
            </div>
            <div style={{ height: 6, background: "var(--bg-2)", borderRadius: 3, overflow: "hidden" }}>
              <div style={{ width: `${num(job.progress_pct, 0)}%`, height: "100%",
                background: "linear-gradient(90deg,#087cff,#00df91)" }} />
            </div>
            <p style={{ fontSize: 11, color: "var(--text-dim)", margin: "6px 0 0" }}>
              {job.message || "Waiting for generation…"}
            </p>
          </div>
        )}
        {provider === "local" && <OfflineBanner />}
        {result && (
          <div style={{ marginTop: 20, border: "1px solid var(--border)", borderRadius: 12, padding: 16,
            background: "var(--bg-3)", display: "flex", flexDirection: "column", alignItems: "center" }}>
            <div style={{ position: "relative", display: "inline-block" }}>
              <img src={mediaUrl(result.url)} alt="generated"
                style={{ maxHeight: 380, borderRadius: 8, border: "1px solid var(--border)" }} />
              {(result.metadata?.ai === false || result.metadata?.mode === "procedural") && (
                <span style={{ position: "absolute", top: 4, right: 4, fontSize: 10,
                  fontWeight: 700, textTransform: "uppercase", padding: "3px 8px", borderRadius: 4,
                  background: "rgba(255,184,0,0.85)", color: "#1a1a1a",
                  border: "1px solid rgba(255,184,0,1)" }}>⚠ Procedural</span>
              )}
              {errorMessage && (
                <p role="alert" style={{ fontSize: 12, color: "#ff6b6b", margin: 0 }}>
                  {errorMessage}
                </p>
              )}
            </div>
            <p style={{ fontSize: 11, color: "var(--text-dim)", marginTop: 8 }}>
              {(result.metadata?.provider as string) || "unknown"} ·
              AI: {String(result.metadata?.ai)} ·
              Model: {(result.metadata?.model as string) || "n/a"}
              {result.metadata?.mode ? (" · Mode: " + String(result.metadata.mode)) : null}
            </p>
            {result.metadata?.fallback ? (
              <p style={{ fontSize: 10, color: "#ffd43b", marginTop: 2, marginBottom: 0 }}>
                Fallback: {String((result.metadata?.fallback as Record<string, unknown>)?.reason || "unknown")}
                {" from " + String((result.metadata?.fallback as Record<string, unknown>)?.from || "unknown")}
              </p>
            ) : null}
            <p style={{ fontSize: 12, color: "var(--text-dim)", marginTop: 4 }}>{result.filename}</p>
          </div>
        )}
      </div>
    </div>
  );
}

// ---- AI Video generation (async, polled) -------------------------------------

function VideoGenView({ toast }: { toast: ToastFn }) {
  const [prompt, setPrompt] = useState("");
  const [aspect, setAspect] = useState("16:9");
  const [duration, setDuration] = useState(5);
  const [generationMode, setGenerationMode] = useState("cinematic");
  const [resolution, setResolution] = useState("1080p");
  const [fps, setFps] = useState("30");
  const [includeAudio, setIncludeAudio] = useState(true);
  const [provider, setProvider] = useState("auto");
  const [refAsset, setRefAsset] = useState("");
  const [busy, setBusy] = useState(false);
  const [job, setJob] = useState<GenJob | null>(null);
  const [pollId, setPollId] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [result, setResult] = useState<{ url: string; provider?: string; model?: string; meta?: Record<string, unknown> } | null>(null);

  const gen = async () => {
    if (!prompt.trim()) return;
    setBusy(true);
    try {
      const body: Record<string, unknown> = { prompt, aspect_ratio: aspect,
        duration: parseFloat(String(duration)) || 5,
        generation_mode: generationMode, resolution, fps: Number(fps),
        include_audio: includeAudio };
      if (provider !== "auto") body.provider = provider;
      if (refAsset) body.reference_asset_id = refAsset;
      const res = await api<{ success: boolean; job?: GenJob }>(
        "/api/creative/generate/video", { method: "POST", body });
      if (res.success && res.job) {
        setJob(res.job); setPollId(res.job.id); setResult(null);
        toast("Video generation started");
      }
    } catch (err: unknown) {
      toast((err as Error).message || "Video generation failed", true);
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    if (!pollId) return;
    const iv = setInterval(async () => {
      try {
        const res = await api<{ success: boolean; job?: GenJob }>(
          "/api/creative/generation-jobs/" + pollId);
        const j = res.job;
        if (j) {
          setJob(j);
          if (["completed", "failed", "cancelled"].includes(j.status) && (!j.outputs || j.outputs.length === 0)) {
            setPollId(null);
          }
          if (j.status === "completed" && j.outputs && j.outputs.length) {
            setPollId(null);
            setResult({ url: mediaUrl(j.outputs[0].url), provider: j.provider, model: j.model, meta: j.outputs[0].meta });
            toast("Video generated");
          }
          if (j.status === "failed" || j.status === "cancelled") {
            setPollId(null);
            toast(j.message || "Video generation failed", true);
          }
          if (j.status === "failed" && j.message) {
            setErrorMessage(j.message);
          }
        }
      } catch (err: unknown) {
        setPollId(null); toast((err as Error).message || "Polling failed", true);
      }
    }, 1500);
    return () => clearInterval(iv);
  }, [pollId, toast]);

  const cancel = async () => {
    if (!job) return;
    try {
      await api<{ success: boolean }>(
        "/api/creative/generation-jobs/" + job.id + "/cancel", { method: "POST" });
    } catch (err: unknown) {
      toast((err as Error).message || "Cancel failed", true);
    }
    setPollId(null);
  };

  const isRunning = job && (job.status === "running" || job.status === "queued");

  return (
    <div style={{ maxWidth: 820, width: "100%", margin: "0 auto" }}>
      <h1 style={{ fontSize: 22, fontWeight: 700, marginBottom: 16 }}>AI Video Generator &amp; Storyboard Studio</h1>
      <div style={{ background: "var(--bg-2)", border: "1px solid var(--border)", borderRadius: 16,
        padding: 24, display: "flex", flexDirection: "column", gap: 16 }}>
        <div>
          <label style={{ fontSize: 12, fontWeight: 600, color: "var(--text-dim)" }}>Video Prompt / Script</label>
          <textarea value={prompt} onChange={(e) => setPrompt(e.target.value)} rows={3}
            placeholder="Drone shot flying over a futuristic neon city at sunset..." style={{ width: "100%" }} />
        </div>
        <div style={{ display: "flex", gap: 16, flexWrap: "wrap" }}>
          <Sel label="Format" value={aspect} onChange={setAspect}
            options={[["16:9", "16:9 Widescreen"], ["9:16", "9:16 TikTok / Reels"],
              ["1:1", "1:1 Square"], ["4:5", "4:5 Portrait"]]} />
          <Sel label="Generation mode" value={generationMode} onChange={setGenerationMode}
            options={[["cinematic", "Cinema"], ["stylized_3d", "Stylized 3D"],
              ["editorial", "Editorial / parody"], ["image_to_video", "Animate reference"]]} />
          <Sel label="Target resolution" value={resolution} onChange={setResolution}
            options={[["1080p", "1080p"], ["2k", "2K"], ["4k", "4K"]]} />
          <div style={{ flex: 1, minWidth: 110 }}>
            <label style={{ fontSize: 12, fontWeight: 600, color: "var(--text-dim)" }}>Duration (s)</label>
            <input type="number" min={1} max={15} value={duration}
              onChange={(e) => setDuration(Math.min(15, Math.max(1, parseInt(e.target.value, 10) || 5)))} style={{ width: "100%" }} />
          </div>
          <Sel label="Frame rate target" value={fps} onChange={setFps}
            options={[["24", "24 fps"], ["30", "30 fps"], ["60", "60 fps"]]} />
          <Sel label="Provider" value={provider} onChange={setProvider}
            options={[["auto", "Auto (best available)"], ["openai", "OpenAI (Sora)"],
              ["google", "Google (Veo)"], ["local", "Local (Ken Burns)"]]} />
          <div style={{ flex: 1, minWidth: 140 }}>
            <label style={{ fontSize: 12, fontWeight: 600, color: "var(--text-dim)" }}>Reference asset id</label>
            <input type="text" value={refAsset} onChange={(e) => setRefAsset(e.target.value)}
              placeholder="image/video to drive motion" style={{ width: "100%" }} />
          </div>
        </div>
        <div style={{ display: "flex", gap: 10, alignItems: "flex-end" }}>
          <label style={{ display: "inline-flex", gap: 8, alignItems: "center", fontSize: 12 }}>
            <input type="checkbox" checked={includeAudio}
              onChange={(event) => setIncludeAudio(event.target.checked)} />
            Request generated audio (if provider supports it)
          </label>
          <button onClick={gen} disabled={busy || !!job} className="btn primary"
            style={{ padding: "11px 20px" }}>{busy ? "Starting..." : "Generate Video Clip"}</button>
          {isRunning && <button className="btn danger small" onClick={cancel}>Cancel</button>}
        </div>
        <p style={{ fontSize: 11, color: "var(--text-dim)", margin: 0 }}>
          Provider APIs may cap resolution, duration, frame rate, and audio features below the selected target.
          Synthetic public-figure scenes should use an explicitly editorial or stylized treatment.
        </p>

        {job && isRunning && (
          <div style={{ border: "1px solid var(--border)", borderRadius: 8, padding: 12, background: "var(--bg-3)" }}>
            <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 6 }}>
              {job.provider} · {job.model} · {job.status}
            </div>
            <div style={{ height: 6, background: "var(--bg-3)", borderRadius: 3, overflow: "hidden" }}>
              <div style={{ width: `${num(job.progress_pct, 0)}%`, height: "100%",
                background: "linear-gradient(90,#087cff,#00df91)" }} />
            </div>
            <p style={{ fontSize: 11, color: "var(--text-dim)", marginTop: 4 }}>{job.message || "working…"}</p>
          </div>
        )}

        {result && (
          <div style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 16, background: "var(--bg-3)" }}>
            <h3 style={{ fontSize: 14, fontWeight: 600, marginBottom: 10 }}>Generated Video Clip</h3>
            <div style={{ position: "relative", display: "inline-block" }}>
              <video src={result.url} controls style={{ width: "100%", maxHeight: 320, borderRadius: 8,
                border: "1px solid var(--border)", background: "#000" }} />
              {result.meta?.fallback ? (
                <span style={{ position: "absolute", top: 4, right: 4, fontSize: 10,
                  fontWeight: 700, textTransform: "uppercase", padding: "3px 8px", borderRadius: 4,
                  background: "rgba(255,184,0,0.85)", color: "#1a1a1a",
                  border: "1px solid rgba(255,184,0,1)" }}>⚠ Procedural Fallback</span>
              ) : null}
            </div>
            <p style={{ fontSize: 11, color: "var(--text-dim)", marginTop: 6 }}>
              Provider: {result.provider || "unknown"} · Model: {result.model || "n/a"}
            </p>
            {result.meta?.fallback ? (
              <p style={{ fontSize: 10, color: "#ffd43b", marginTop: 2, marginBottom: 0 }}>
                Fallback: {(result.meta.fallback as Record<string, unknown>)?.reason as string || "unknown"}
                {" from " + String((result.meta.fallback as Record<string, unknown>)?.from || "unknown")}
              </p>
            ) : null}
          </div>
        )}
        {errorMessage && (
          <p style={{ fontSize: 11, color: "#ff6b6b", marginTop: 8, marginBottom: 0 }}>
            ⚠ {errorMessage}
          </p>
        )}
      </div>
    </div>
  );
}

// ---- Multitrack Editor -------------------------------------------------------

function MediaBin({
  assets, onUpload, onPick, onThumb,
}: {
  assets: MediaAsset[];
  onUpload: (files: FileList) => void;
  onPick: (a: MediaAsset) => void;
  onThumb: (a: MediaAsset) => void;
}) {
  const [dragOver, setDragOver] = useState(false);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10, height: "100%", overflow: "hidden" }}>
      <h3 style={{ fontSize: 13, fontWeight: 700, textTransform: "uppercase",
        letterSpacing: 0.5, color: "var(--text-dim)" }}>Media Bin</h3>
      <div
        onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => {
          e.preventDefault(); setDragOver(false); onUpload(e.dataTransfer.files);
        }}
        style={{ border: "1.5px dashed " + (dragOver ? "var(--accent)" : "var(--border)"),
          borderRadius: 8, padding: 12, background: "var(--bg-3)", minHeight: 90,
          display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center",
          gap: 6, cursor: "pointer" }}
        onClick={() => {
          const input = document.createElement("input");
          input.type = "file"; input.multiple = true;
          input.accept = "image/*,video/*,audio/*";
          input.onchange = () => { if (input.files && input.files.length) onUpload(input.files); };
          input.click();
        }}
      >
        <span style={{ fontSize: 22 }}>📁</span>
        <span style={{ fontSize: 12, color: "var(--text-dim)" }}>
          {dragOver ? "Drop to upload" : "Click or drag files to bin"}
        </span>
      </div>

      <div style={{ display: "flex", flexDirection: "column", gap: 8, overflowY: "auto", flex: 1 }}>
        {assets.map((a) => (
          <AssetRow key={a.id} a={a} onPick={onPick} onThumb={onThumb} />
        ))}
        {assets.length === 0 && (
          <p style={{ fontSize: 12, color: "var(--text-dim)", padding: "10px 4px" }}>No media assets yet.</p>
        )}
      </div>
    </div>
  );
}

function AssetRow({ a, onPick, onThumb }: {
  a: MediaAsset; onPick: (a: MediaAsset) => void; onThumb: (a: MediaAsset) => void;
}) {
  const typeIcon = { image: "🖼", video: "🎬", audio: "🎵" }[a.file_type] || "📄";
  const thumb = a.thumbnail_url || (a.file_type === "image" ? a.url : undefined);
  return (
    <div
      draggable
      onDragStart={(e) => { e.dataTransfer.setData("text/plain", a.id); }}
      onClick={() => onPick(a)}
      onContextMenu={(e) => { e.preventDefault(); onThumb(a); }}
      style={{ padding: 8, borderRadius: 6, background: "var(--bg-2)",
        border: "1px solid var(--border)", display: "flex", gap: 8, alignItems: "center",
        cursor: "grab" }}>
      {thumb ? (
        <img src={mediaUrl(thumb)} alt="" style={{ width: 40, height: 40, objectFit: "cover",
          borderRadius: 4, border: "1px solid var(--border)" }} />
      ) : <span style={{ fontSize: 20 }}>{typeIcon}</span>}
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ fontSize: 12, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
          {a.filename}
        </div>
        <div style={{ fontSize: 10, color: "var(--text-dim)" }}>
          {a.file_type} · {Math.round(a.size_bytes / 1024)} KB
          {a.duration ? " · " + fmtTime(a.duration) : ""}
        </div>
      </div>
    </div>
  );
}

function PreviewMonitor({
  src, title, canScrollScrub = false,
}: { src: string | null; title: string; canScrollScrub?: boolean }) {
  const stageRef = useRef<HTMLElement | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [scrollScrubbing, setScrollScrubbing] = useState(false);
  const [progress, setProgress] = useState(0);
  const progressRef = useRef(0);
  const reducedMotion = typeof window !== "undefined"
    && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  useEffect(() => {
    const stage = stageRef.current;
    if (!scrollScrubbing || reducedMotion || !stage) return;
    return observeScrollProgress(stage, (next) => {
      progressRef.current = next;
      setProgress(next);
      const video = videoRef.current;
      if (video && Number.isFinite(video.duration) && video.duration > 0 && video.readyState >= 1) {
        video.currentTime = video.duration * next;
      }
    });
  }, [reducedMotion, scrollScrubbing, src]);

  const syncVideoToScroll = () => {
    const video = videoRef.current;
    if (scrollScrubbing && video && Number.isFinite(video.duration) && video.duration > 0) {
      video.currentTime = video.duration * progressRef.current;
    }
  };

  return (
    <div style={{ background: "var(--bg-2)", border: "1px solid var(--border)", borderRadius: 12,
      padding: 16, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center" }}>
      {canScrollScrub && src && !scrollScrubbing && (
        <button
          type="button"
          className="btn small"
          disabled={reducedMotion}
          onClick={() => setScrollScrubbing(true)}
          style={{ alignSelf: "flex-end", marginBottom: 8 }}
        >
          Enable scroll-scrub preview
        </button>
      )}
      {canScrollScrub && reducedMotion && (
        <p className="muted small" role="note">
          Scroll scrubbing is disabled by your reduced-motion setting.
        </p>
      )}
      {scrollScrubbing && src ? (
        <section
          ref={stageRef}
          aria-label={`Scroll-scrub preview for ${title}`}
          style={{ width: "100%", minHeight: "130vh" }}
        >
          <div style={{ position: "sticky", top: 12, zIndex: 1 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
              <span className="muted small">Scroll to scrub through this video.</span>
              <button
                type="button"
                className="btn small"
                onClick={() => {
                  progressRef.current = 0;
                  setProgress(0);
                  setScrollScrubbing(false);
                }}
              >
                Use standard playback
              </button>
            </div>
            <div style={{ width: "100%", height: 260, background: "#000", borderRadius: 8,
              display: "flex", alignItems: "center", justifyContent: "center",
              border: "1px solid var(--border)", position: "relative", overflow: "hidden" }}>
              <video
                ref={videoRef}
                src={src}
                muted
                preload="metadata"
                onLoadedMetadata={syncVideoToScroll}
                style={{ width: "100%", height: "100%", objectFit: "contain" }}
              />
            </div>
            <div
              role="progressbar"
              aria-label="Scroll preview position"
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={Math.round(progress * 100)}
              style={{ height: 4, marginTop: 8, background: "var(--border)", borderRadius: 4 }}
            >
              <div style={{
                height: "100%",
                width: `${Math.round(progress * 100)}%`,
                background: "var(--accent)",
                borderRadius: 4,
              }} />
            </div>
            <p className="muted small" role="status" aria-live="polite">
              Scroll preview position: {Math.round(progress * 100)}%.
            </p>
          </div>
        </section>
      ) : (
        <div style={{ width: "100%", height: 260, background: "#000", borderRadius: 8,
          display: "flex", alignItems: "center", justifyContent: "center",
          border: "1px solid var(--border)", position: "relative", overflow: "hidden" }}>
          {src ? (
            <video
              key={src}
              src={src}
              controls
              style={{ width: "100%", height: "100%", objectFit: "contain" }}
            />
          ) : (
            <>
              <span style={{ fontSize: 48 }}>🎬</span>
              <p style={{ fontSize: 13, color: "var(--text-dim)", marginTop: 8 }}>{title}</p>
            </>
          )}
        </div>
      )}
    </div>
  );
}

function TimelineRail({
  project, setProject, pxPerSecond, setZoom, selectedClipId, onSelectClip, onAssetDrop, toast,
}: {
  project: ProjectDetail;
  setProject: Dispatch<SetStateAction<ProjectDetail | null>>;
  pxPerSecond: number;
  setZoom: (n: number) => void;
  selectedClipId: string | null;
  onSelectClip: (c: TimelineClip | null) => void;
  onAssetDrop: (track: TimelineTrack, assetId: string) => void;
  toast: ToastFn;
}) {
  const dragRef = useRef<ClipDrag>(null);
  const projectRef = useRef<ProjectDetail | null>(project);
  projectRef.current = project;

  const moveClip = useCallback((clip: TimelineClip, delta: number) => {
    const start = Math.max(0, clip.start_time + delta / pxPerSecond);
    setProject((p) => {
      if (!p) return p;
      return { ...p, tracks: p.tracks.map((t) => ({ ...t, clips: t.clips.map((c) =>
        c.id === clip.id ? { ...c, start_time: start } : c) })) };
    });
  }, [pxPerSecond, setProject]);

  const trimClip = useCallback((clip: TimelineClip, delta: number) => {
    const w = Math.max(24, clip.duration * pxPerSecond + delta);
    const duration = Math.max(0.1, w / pxPerSecond);
    setProject((p) => {
      if (!p) return p;
      return { ...p, tracks: p.tracks.map((t) => ({ ...t, clips: t.clips.map((c) =>
        c.id === clip.id ? { ...c, duration } : c) })) };
    });
  }, [pxPerSecond, setProject]);

  useEffect(() => {
    const onMove = (e: MouseEvent) => {
      const d = dragRef.current;
      if (!d) return;
      const dx = e.clientX - d.startX;
      if (d.kind === "move") moveClip(d.clip, dx);
      else trimClip(d.clip, dx);
    };
    const onUp = async () => {
      const d = dragRef.current;
      if (!d) return;
      const clip = d.clip;
      const cur = projectRef.current;
      const found = cur?.tracks.flatMap((t) => t.clips).find((c) => c.id === clip.id);
      if (found) {
        try {
          await api<{ success: boolean }>("/api/creative/clips/" + found.id, {
            method: "PATCH", body: { start_time: found.start_time, duration: found.duration },
          });
        } catch (err: unknown) {
          toast((err as Error).message || "Save clip failed", true);
        }
      }
      dragRef.current = null;
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
    return () => { window.removeEventListener("mousemove", onMove); window.removeEventListener("mouseup", onUp); };
  }, [moveClip, trimClip, toast]);

  const totalDur = project.tracks.flatMap((t) => t.clips)
    .reduce((max, c) => Math.max(max, c.start_time + c.duration), 0);
  const endHeadroom = totalDur < 10 ? 10 : totalDur + 2;
  const railW = Math.max(560, endHeadroom * pxPerSecond);
  const ticks = Math.ceil(endHeadroom);

  const toggleTrack = async (track: TimelineTrack, field: "is_muted" | "is_solo" | "is_locked") => {
    try {
      await api<{ success: boolean }>("/api/creative/tracks/" + track.id,
        { method: "PATCH", body: { [field]: !track[field as "is_muted" | "is_solo" | "is_locked"] } });
      setProject((p) => {
        if (!p) return p;
        return { ...p, tracks: p.tracks.map((t) =>
          t.id === track.id ? { ...t, [field]: !t[field as "is_muted" | "is_solo" | "is_locked"] } : t) };
      });
    } catch (err: unknown) {
      toast((err as Error).message || "Track update failed", true);
    }
  };

  return (
    <div style={{ background: "var(--bg-2)", border: "1px solid var(--border)", borderRadius: 12,
      padding: 12, display: "flex", flexDirection: "column", gap: 6 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
        <h3 style={{ fontSize: 13, fontWeight: 700, textTransform: "uppercase",
          letterSpacing: 0.5, color: "var(--text-dim)" }}>Multitrack Timeline</h3>
        <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
          <button className="btn small" onClick={() => setZoom(Math.max(20, pxPerSecond - 5))}>－</button>
          <span style={{ fontSize: 11, color: "var(--text-dim)" }}>{Math.round(pxPerSecond)} px/s</span>
          <button className="btn small" onClick={() => setZoom(Math.min(140, pxPerSecond + 5))}>＋</button>
        </div>
      </div>

      <div style={{ overflowX: "auto", overflowY: "hidden" }}>
        <div style={{ width: railW, display: "flex", flexDirection: "column" }}>
          {/* Ruler */}
          <div style={{ height: 26, background: "var(--bg-3)", borderRadius: 6,
            position: "relative", borderBottom: "1px solid var(--border)", width: railW }}>
            {Array.from({ length: ticks + 1 }).map((_, i) => {
              const t = i;
              return (
                <div key={i} style={{ position: "absolute", left: t * pxPerSecond, top: 0,
                  height: "100%", borderLeft: "1px solid var(--border)", fontSize: 9,
                  color: "var(--text-dim)", paddingLeft: 2 }}>
                  {fmtTime(t)}
                </div>
              );
            })}
          </div>
          {project.tracks.map((track) => (
            <TrackRow
              key={track.id} track={track} pxPerSecond={pxPerSecond} railW={railW}
              selectedClipId={selectedClipId} onSelectClip={onSelectClip}
              dragRef={dragRef}
              onToggle={(f) => toggleTrack(track, f)}
              onAssetDrop={onAssetDrop}
            />
          ))}
        </div>
      </div>
    </div>
  );
}

function TrackRow({
  track, pxPerSecond, railW, selectedClipId, onSelectClip, dragRef, onToggle, onAssetDrop,
}: {
  track: TimelineTrack; pxPerSecond: number; railW: number;
  selectedClipId: string | null; onSelectClip: (c: TimelineClip | null) => void;
  dragRef: MutableRefObject<ClipDrag>;
  onToggle: (f: "is_muted" | "is_solo" | "is_locked") => void;
  onAssetDrop: (track: TimelineTrack, assetId: string) => void;
}) {
  const typeIcon: Record<string, string> = { video: "🔊", audio: "🎧", text: "📝", subtitle: "📝" };
  const bodyH = track.track_type === "audio" ? 40 : 30;
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12,
      height: track.track_type === "audio" ? 64 : 56, opacity: track.is_hidden ? 0.5 : 1 }}>
      <div style={{ width: 110, fontWeight: 600, color: "var(--text-dim)", whiteSpace: "nowrap",
        overflow: "hidden", textOverflow: "ellipsis", display: "flex", alignItems: "center", gap: 4 }}>
        {typeIcon[track.track_type] || "🔷"} {track.name}
      </div>
      <div style={{ display: "flex", gap: 4, alignItems: "center" }}>
        <button className={`btn small ${track.is_muted ? "primary" : ""}`}
          onClick={() => onToggle("is_muted")}>{track.is_muted ? "🔊" : "🔇"}</button>
        <button className={`btn small ${track.is_solo ? "primary" : ""}`}
          onClick={() => onToggle("is_solo")}>S</button>
        <button className={`btn small ${track.is_locked ? "primary" : ""}`}
          onClick={() => onToggle("is_locked")}>L</button>
      </div>
      <div
        style={{ flex: 1, height: bodyH, background: "var(--bg-3)", borderRadius: 6,
          position: "relative", minWidth: 0, border: "1px solid var(--border)" }}
        onDragOver={(e) => { e.preventDefault(); }}
        onDrop={(e) => {
          e.preventDefault();
          const id = e.dataTransfer.getData("text/plain");
          if (id) onAssetDrop(track, id);
        }}
      >
        {track.clips.map((clip) => (
          <ClipBlock key={clip.id} clip={clip} trackType={track.track_type}
            locked={track.is_locked} pxPerSecond={pxPerSecond} railW={railW}
            selected={clip.id === selectedClipId} onSelect={() => onSelectClip(clip)}
            dragRef={dragRef} />
        ))}
        {track.clips.length === 0 && (
          <span style={{ fontSize: 11, color: "var(--text-dim)", fontStyle: "italic",
            padding: "0 8px" }}>empty track — drag an asset here</span>
        )}
      </div>
    </div>
  );
}

function ClipBlock({
  clip, trackType, locked, pxPerSecond, selected, onSelect, dragRef,
}: {
  clip: TimelineClip; trackType: string; locked: boolean;
  pxPerSecond: number; railW: number;
  selected: boolean; onSelect: () => void;
  dragRef: MutableRefObject<ClipDrag>;
}) {
  const left = clip.start_time * pxPerSecond;
  const width = Math.max(28, clip.duration * pxPerSecond);
  const isAudio = trackType === "audio";
  const isText = trackType === "text" || trackType === "subtitle";
  const baseColor = isText ? "rgba(130,80,255,0.55)"
    : isAudio ? "rgba(0,223,145,0.5)" : "rgba(8,127,255,0.55)";

  return (
    <div
      style={{ position: "absolute", left, top: 2, width, height: "calc(100% - 4px)",
        background: selected ? "var(--accent)" : baseColor,
        border: "1px solid " + (selected ? "#258dff" : "var(--border)"),
        borderRadius: 4, display: "flex", alignItems: "center", padding: "0 6px",
        cursor: locked ? "not-allowed" : "grab", fontSize: 10, color: "#fff",
        overflow: "hidden" }}
      onClick={onSelect}
      onMouseDown={(e) => {
        e.stopPropagation();
        if (locked) return;
        dragRef.current = { kind: "move", clip, startX: e.clientX, start: clip.start_time, width };
      }}
    >
      <span style={{ whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis", flex: 1 }}>
        {clip.name || (clip.clip_type === "text" ? "Text" : "Clip")}
      </span>
      <div
        onMouseDown={(e) => {
          e.stopPropagation();
          if (locked) return;
          dragRef.current = { kind: "trim", clip, startX: e.clientX, start: clip.start_time, width };
        }}
        style={{ position: "absolute", right: -4, top: 0, bottom: 0, width: 10,
          background: "rgba(255,255,255,0.25)", cursor: "col-resize", borderRadius: 2 }}
        title="Trim"
      />
    </div>
  );
}

function Inspector({
  clip, onUpdate, project, toast, filters,
}: {
  clip: TimelineClip | null;
  onUpdate: (patch: Record<string, unknown>) => void;
  project: ProjectDetail;
  toast: ToastFn;
  filters: string[];
}) {
  if (!clip) {
    return (
      <div style={{ background: "var(--bg-2)", border: "1px solid var(--border)", borderRadius: 12,
        padding: 16 }}>
        <h3 style={{ fontSize: 13, fontWeight: 700, textTransform: "uppercase",
          letterSpacing: 0.5, color: "var(--text-dim)" }}>Inspector</h3>
        <p style={{ fontSize: 12, color: "var(--text-dim)", marginTop: 8 }}>
          Select a clip to edit its properties.
        </p>
      </div>
    );
  }

  const isText = clip.clip_type === "text";
  const isAudio = clip.clip_type === "audio";
  const isMedia = clip.clip_type === "video" || clip.clip_type === "image";
  const tr = (clip.transform || {}) as Record<string, number>;
  const fx = (clip.effects || {}) as Record<string, unknown>;
  const tx = (clip.text || {}) as Record<string, unknown>;
  const texts = (tx.texts as Array<Record<string, unknown>>) || [];
  const t0 = texts[0] || { text: "", x: 0, y: 0, size: 48, color: "#ffffff" };

  const setTransform = (k: string, v: number) => onUpdate({ transform_json: { ...tr, [k]: v } });
  const setEffect = (k: string, v: unknown) => onUpdate({ effects_json: { ...fx, [k]: v } });
  const setTxt = (k: string, v: unknown) =>
    onUpdate({ text_json: { ...tx, texts: [{ ...t0, [k]: v }] } });

  return (
    <div style={{ background: "var(--bg-2)", border: "1px solid var(--border)", borderRadius: 12,
      padding: 16 }}>
      <h3 style={{ fontSize: 13, fontWeight: 700, textTransform: "uppercase",
        letterSpacing: 0.5, color: "var(--text-dim)" }}>Inspector — {clip.name || "Clip"}</h3>
      <div style={{ display: "flex", flexDirection: "column", gap: 12, marginTop: 12, fontSize: 12 }}>

        <div>
          <label style={{ color: "var(--text-dim)" }}>Name</label>
          <input type="text" value={clip.name ?? ""} onChange={(e) => onUpdate({ name: e.target.value })}
            style={{ width: "100%", marginTop: 4 }} />
        </div>

        <div>
          <label style={{ color: "var(--text-dim)" }}>Duration (s)</label>
          <input type="number" step={0.1} value={clip.duration}
            onChange={(e) => onUpdate({ duration: parseFloat(e.target.value) || clip.duration })}
            style={{ width: "100%", marginTop: 4 }} />
        </div>

        <div>
          <label style={{ color: "var(--text-dim)" }}>Opacity ({Math.round(clip.opacity * 100)}%)</label>
          <input type="range" min={0} max={1} step={0.01} value={clip.opacity}
            onChange={(e) => onUpdate({ opacity: parseFloat(e.target.value) })} style={{ width: "100%" }} />
        </div>

        <div>
          <label style={{ color: "var(--text-dim)" }}>Speed ({clip.speed.toFixed(2)}x)</label>
          <input type="range" min={0.25} max={4} step={0.05} value={clip.speed}
            onChange={(e) => onUpdate({ speed: parseFloat(e.target.value) })} style={{ width: "100%" }} />
        </div>

        <div>
          <label style={{ color: "var(--text-dim)" }}>Transform</label>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 6, marginTop: 4 }}>
            <Num label="X" v={num(tr.x)} onChange={(v) => setTransform("x", v)} />
            <Num label="Y" v={num(tr.y)} onChange={(v) => setTransform("y", v)} />
            <Num label="Scale" v={num(tr.scale, 1)} onChange={(v) => setTransform("scale", v)} />
            <Num label="Rotation" v={num(tr.rotation)} onChange={(v) => setTransform("rotation", v)} />
          </div>
        </div>

        {isMedia && (
          <div>
            <label style={{ color: "var(--text-dim)" }}>Filter / LUT</label>
            <select style={{ width: "100%", marginTop: 4 }}
              value={(fx.filter as string) || ""}
              onChange={(e) => setEffect("filter", e.target.value || null)}>
              <option value="">None</option>
              {filters.map((f) => <option key={f} value={f}>{f}</option>)}
            </select>
          </div>
        )}

        {isMedia && (
          <div>
            <label style={{ color: "var(--text-dim)" }}>Adjustments (render-time)</label>
            <AdjustInline fx={fx} setEffect={setEffect} />
          </div>
        )}

        {isText && (
          <div>
            <label style={{ color: "var(--text-dim)" }}>Caption Text</label>
            <input type="text" value={String((t0.text as string) || "")}
              onChange={(e) => setTxt("text", e.target.value)} style={{ width: "100%", marginTop: 4 }} />
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 6, marginTop: 6 }}>
              <Num label="Size" v={num(t0.size as number, 48)} onChange={(v) => setTxt("size", v)} />
              <div style={{ display: "flex", gap: 6, alignItems: "flex-end" }}>
                <input type="color" value={(t0.color as string) || "#ffffff"}
                  onChange={(e) => setTxt("color", e.target.value)} />
                <label style={{ fontSize: 10, color: "var(--text-dim)" }}>Color</label>
              </div>
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 6, marginTop: 6 }}>
              <Num label="X" v={num(t0.x)} onChange={(v) => setTxt("x", v)} />
              <Num label="Y" v={num(t0.y)} onChange={(v) => setTxt("y", v)} />
            </div>
          </div>
        )}

        {isAudio && (
          <AudioOps assetId={clip.asset_id} project={project} onUpdate={onUpdate} toast={toast} />
        )}

        {clip.asset_id && clip.clip_type === "image" && (
          <button className="btn small" style={{ marginTop: 4 }}
            onClick={async () => {
              try {
                const res = await api<{ success: boolean; asset?: MediaAsset }>(
                  "/api/creative/image/ops", {
                    method: "POST",
                    body: { asset_id: clip.asset_id, ops: [{ op: "background_remove", mode: "edge" }] },
                  });
                if (res.success && res.asset) { onUpdate({ asset_id: res.asset.id }); toast("Background removed"); }
              } catch (err: unknown) { toast((err as Error).message || "op failed", true); }
            }}>Remove Background</button>
        )}
      </div>
    </div>
  );
}

function Num({ label, v, onChange }: { label: string; v: number; onChange: (n: number) => void }) {
  return (
    <div style={{ display: "flex", flexDirection: "column" }}>
      <label style={{ fontSize: 10, color: "var(--text-dim)" }}>{label}</label>
      <input type="number" step={0.1} value={isNaN(v) ? "" : String(v)}
        onChange={(e) => onChange(parseFloat(e.target.value) || 0)}
        style={{ width: "100%", padding: "4px 6px" }} />
    </div>
  );
}

function AdjustInline({ fx, setEffect }: {
  fx: Record<string, unknown>; setEffect: (k: string, v: unknown) => void;
}) {
  const adj = (fx.adjust as Record<string, number> | undefined) || {};
  const set = (k: string, v: number) => setEffect("adjust", { ...adj, [k]: v });
  return (
    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 6, marginTop: 4 }}>
      <Num label="Brightness" v={num(adj.brightness)} onChange={(v) => set("brightness", v)} />
      <Num label="Contrast" v={num(adj.contrast)} onChange={(v) => set("contrast", v)} />
      <Num label="Saturation" v={num(adj.saturation)} onChange={(v) => set("saturation", v)} />
    </div>
  );
}

function AudioOps({
  assetId, project, onUpdate, toast,
}: {
  assetId?: string | null; project: ProjectDetail;
  onUpdate: (patch: Record<string, unknown>) => void; toast: ToastFn;
}) {
  const [db, setDb] = useState(-6);
  const apply = async (op: string, params: Record<string, unknown> = {}) => {
    if (!assetId) return;
    try {
      const res = await api<{ success: boolean; asset?: MediaAsset }>(
        "/api/creative/audio/ops", {
          method: "POST",
          body: { asset_id: assetId, project_id: project.id, ops: [{ op, ...params }] },
        });
      if (res.success && res.asset) { onUpdate({ asset_id: res.asset.id }); toast("Audio processed"); }
    } catch (err: unknown) {
      toast((err as Error).message || "Audio op failed", true);
    }
  };
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      <div style={{ display: "flex", gap: 6, alignItems: "flex-end" }}>
        <input type="range" min={-24} max={12} step={1} value={db}
          onChange={(e) => setDb(parseInt(e.target.value, 10))} style={{ flex: 1 }} />
        <span style={{ fontSize: 11, width: 70 }}>{db} dB</span>
      </div>
      <div style={{ display: "flex", gap: 6 }}>
        <button className="btn small" onClick={() => apply("volume", { db })}>Apply Gain</button>
        <button className="btn small" onClick={() => apply("normalize", { target_lufs: -16 })}>Normalize LUFS</button>
        <button className="btn small" onClick={() => apply("denoise", { strength: 0.6 })}>Denoise</button>
      </div>
    </div>
  );
}

// ---- Editor workspace --------------------------------------------------------

function EditorView({
  project, setProject, toast, pxPerSecond, setZoom,
}: {
  project: ProjectDetail;
  setProject: Dispatch<SetStateAction<ProjectDetail | null>>;
  toast: ToastFn;
  pxPerSecond: number;
  setZoom: (n: number) => void;
}) {
  const [selectedClip, setSelectedClip] = useState<TimelineClip | null>(null);
  const [selectedAsset, setSelectedAsset] = useState<MediaAsset | null>(null);
  const [filters, setFilters] = useState<string[]>([]);
  const [presets, setPresets] = useState<EffectPreset[]>([]);
  const [brands, setBrands] = useState<BrandKit[]>([]);
  const [exportOpts, setExportOpts] = useState<Record<string, Record<string, unknown>> | null>(null);
  const [showShare, setShowShare] = useState(false);
  const [showVersion, setShowVersion] = useState(false);
  const [showTranscribe, setShowTranscribe] = useState(false);
  const [showAiEdit, setShowAiEdit] = useState(false);
  const [versionLabel, setVersionLabel] = useState("");
  const [renderPreset, setRenderPreset] = useState("youtube_1080p");
  const [renderJob, setRenderJob] = useState<RenderJob | null>(null);
  const [renderPollId, setRenderPollId] = useState<string | null>(null);

  const [localProject, setLocalProject] = useState<ProjectDetail | null>(project);
  useEffect(() => { setLocalProject(project); }, [project]);

  useEffect(() => {
    (async () => {
      try {
        const f = await api<{ success: boolean; filters?: string[] }>("/api/creative/image/filters");
        if (f.success && f.filters) setFilters(f.filters);
      } catch { /* optional */ }
      try {
        const e = await api<{ success: boolean; presets?: EffectPreset[] }>("/api/creative/effect-presets");
        if (e.success && e.presets) setPresets(e.presets);
      } catch { /* optional */ }
      try {
        const b = await api<{ success: boolean; brand_kits?: BrandKit[] }>("/api/creative/brand-kits");
        if (b.success && b.brand_kits) setBrands(b.brand_kits);
      } catch { /* optional */ }
      try {
        const r = await api<{ success: boolean; presets?: Record<string, Record<string, unknown>> }>(
          "/api/creative/export-presets");
        if (r.success && r.presets) setExportOpts(r.presets);
      } catch { /* optional */ }
    })();
  }, []);

  const resolvePresetOpts = (key: string): Record<string, unknown> => {
    const social = exportOpts?.social as Record<string, Record<string, unknown>> | undefined;
    return (social && social[key]) || { resolution: "1080p", fps: 30, aspect_ratio: "16:9", kind: "video" };
  };

  const updateClip = useCallback(async (patch: Record<string, unknown>) => {
    if (!selectedClip || !localProject) return;
    const clipId = selectedClip.id;
    const prevLocal = localProject;
    setLocalProject((p) => {
      if (!p) return p;
      return { ...p, tracks: p.tracks.map((tr) => ({ ...tr, clips: tr.clips.map((c) => {
        if (c.id !== clipId) return c;
        const next: TimelineClip = { ...c };
        if (patch.name !== undefined) next.name = patch.name as string;
        if (patch.duration !== undefined) next.duration = patch.duration as number;
        if (patch.opacity !== undefined) next.opacity = patch.opacity as number;
        if (patch.speed !== undefined) next.speed = patch.speed as number;
        if (patch.asset_id !== undefined) next.asset_id = patch.asset_id as string | null;
        if (patch.transform_json) next.transform = { ...c.transform, ...(patch.transform_json as Record<string, number>) };
        if (patch.effects_json) next.effects = { ...c.effects, ...(patch.effects_json as Record<string, unknown>) };
        if (patch.text_json) next.text = { ...c.text, ...(patch.text_json as Record<string, unknown>) };
        return next;
      }) })) };
    });
    try {
      await api<{ success: boolean }>("/api/creative/clips/" + clipId, { method: "PATCH", body: patch });
    } catch (err: unknown) {
      setLocalProject(prevLocal); toast((err as Error).message || "Update failed", true);
    }
  }, [localProject, selectedClip, toast]);

  const uploadAssets = useCallback(async (files: FileList) => {
    if (!localProject) return;
    for (const f of Array.from(files)) {
      const fd = new FormData(); fd.append("file", f);
      try {
        const res = await api<{ success: boolean; asset?: MediaAsset }>(
          "/api/creative/projects/" + localProject.id + "/assets",
          { method: "POST", formData: fd });
        if (res.success && res.asset) {
          setLocalProject((p) => { if (!p) return p; return { ...p, assets: [res.asset!, ...p.assets] }; });
          toast("Uploaded " + res.asset.filename);
        }
      } catch (err: unknown) {
        toast((err as Error).message || "Upload failed", true); return;
      }
    }
  }, [localProject, toast]);

  const placeClip = useCallback(async (track: TimelineTrack, asset: MediaAsset) => {
    if (!localProject) return;
    try {
      const res = await api<{ success: boolean; clip?: TimelineClip }>(
        "/api/creative/tracks/" + track.id + "/clips", {
        method: "POST", body: {
          asset_id: asset.id, clip_type: asset.file_type, duration: assetDuration(asset),
        },
      });
      if (res.success && res.clip) {
        setLocalProject((p) => {
          if (!p) return p;
          return { ...p, tracks: p.tracks.map((t) =>
            t.id === track.id ? { ...t, clips: [...t.clips, res.clip!] } : t) };
        });
        toast("Clip added to " + track.name);
      }
    } catch (err: unknown) {
      toast((err as Error).message || "Place clip failed", true);
    }
  }, [localProject, toast]);

  const handleAssetDrop = useCallback((track: TimelineTrack, assetId: string) => {
    if (!localProject) return;
    const a = localProject.assets.find((x) => x.id === assetId);
    if (a) placeClip(track, a);
  }, [localProject, placeClip]);

  const addTrack = useCallback(async () => {
    if (!localProject) return;
    try {
      const res = await api<{ success: boolean; track?: TimelineTrack }>(
        "/api/creative/projects/" + localProject.id + "/tracks", {
        method: "POST", body: { track_type: "video", name: "Video " + (localProject.tracks.length + 1) },
      });
      if (res.success && res.track) {
        setLocalProject((p) => { if (!p) return p; return { ...p, tracks: [...p.tracks, res.track!] }; });
        toast("Track added");
      }
    } catch (err: unknown) {
      toast((err as Error).message || "Add track failed", true);
    }
  }, [localProject, toast]);

  const saveTimeline = useCallback(async () => {
    if (!localProject) return;
    try {
      const res = await api<{ success: boolean; project?: ProjectDetail }>(
        "/api/creative/projects/" + localProject.id + "/timeline", {
        method: "PUT", body: { tracks: localProject.tracks, clips: [] },
      });
      if (res.success && res.project) setProject(res.project);
      toast("Timeline saved");
    } catch (err: unknown) {
      toast((err as Error).message || "Save failed", true);
    }
  }, [localProject, setProject, toast]);

  const snapshot = useCallback(async () => {
    if (!localProject) return;
    try {
      await api<{ success: boolean }>("/api/creative/projects/" + localProject.id + "/versions",
        { method: "POST", body: { label: versionLabel || "Snapshot" } });
      toast("Version saved"); setVersionLabel("");
    } catch (err: unknown) {
      toast((err as Error).message || "Snapshot failed", true);
    }
  }, [localProject, versionLabel, toast]);

  const render = useCallback(async (presetKey: string) => {
    if (!localProject) return;
    try {
      const res = await api<{ success: boolean; render_job?: RenderJob }>(
        "/api/creative/render", {
        method: "POST",
        body: { project_id: localProject.id, kind: "video", options: resolvePresetOpts(presetKey) },
      });
      if (res.success && res.render_job) { setRenderJob(res.render_job); setRenderPollId(res.render_job.id); }
    } catch (err: unknown) {
      toast((err as Error).message || "Render failed", true);
    }
  }, [localProject, toast]);

  useEffect(() => {
    if (!renderPollId) return;
    const iv = setInterval(async () => {
      try {
        const res = await api<{ success: boolean; render_job?: RenderJob }>(
          "/api/creative/render-jobs/" + renderPollId);
        if (res.render_job) {
          setRenderJob(res.render_job);
          if (["completed", "failed", "cancelled"].includes(res.render_job.status)) setRenderPollId(null);
        }
      } catch (err: unknown) {
        setRenderPollId(null); toast((err as Error).message || "Render poll failed", true);
      }
    }, 1500);
    return () => clearInterval(iv);
  }, [renderPollId, toast]);

  const cancelRender = useCallback(async () => {
    if (!renderJob) return;
    try {
      await api<{ success: boolean }>(
        "/api/creative/render-jobs/" + renderJob.id + "/cancel", { method: "POST" });
    } catch (err: unknown) {
      toast((err as Error).message || "Cancel failed", true);
    }
  }, [renderJob, toast]);

  const handleThumb = useCallback((a: MediaAsset) => {
    api<{ success: boolean; thumbnail_url?: string }>(
      "/api/creative/assets/" + a.id + "/thumbnail", { method: "POST" })
      .then((r) => {
        if (r.success && r.thumbnail_url) {
          setLocalProject((p) => {
            if (!p) return p;
            return { ...p, assets: p.assets.map((x) =>
              x.id === a.id ? { ...x, thumbnail_url: r.thumbnail_url } : x) };
          });
        }
      }).catch(() => { /* ignore */ });
  }, [localProject]);

  const handleSelectClip = useCallback((c: TimelineClip | null) => {
    setSelectedClip(c);
    if (c?.asset_id && localProject) {
      const a = localProject.assets.find((x) => x.id === c.asset_id);
      setSelectedAsset(a ?? null);
    } else {
      setSelectedAsset(null);
    }
  }, [localProject]);

  const previewSrc = selectedAsset ? mediaUrl(selectedAsset.url)
    : (renderJob?.output_url ? mediaUrl(renderJob.output_url) : null);

  const dispProject = localProject;
  if (!dispProject) return null;

  return (
    <div style={{ display: "flex", flexDirection: "column", flex: 1, gap: 12 }}>
      {/* Workspace header / action bar */}
      <div style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center",
        background: "var(--bg-2)", padding: "12px 16px", borderRadius: 12, border: "1px solid var(--border)" }}>
        <div style={{ flex: 1, minWidth: 200 }}>
          <h2 style={{ fontSize: 16, fontWeight: 700 }}>{dispProject.title}</h2>
          <p style={{ fontSize: 12, color: "var(--text-dim)" }}>
            Type: {dispProject.project_type} · Ratio: {dispProject.aspect_ratio}
          </p>
        </div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
          <button className="btn small" onClick={addTrack}>＋ Track</button>
          <button className="btn small" onClick={saveTimeline}>Save Timeline</button>
          <button className="btn small" onClick={() => setShowVersion(true)}>Versions</button>
          <button className="btn small" onClick={() => setShowShare(true)}>Share</button>
          <button className="btn small" onClick={() => setShowTranscribe(true)}>Transcribe</button>
          <button className="btn small" onClick={() => setShowAiEdit(true)}>AI Auto-Edit</button>
          {brands.length > 0 && (
            <span style={{ fontSize: 11, color: "var(--cyan)" }}>
              {brands.length} brand kit{brands.length > 1 ? "s" : ""} · {presets.length} effect preset
              {presets.length === 1 ? "" : "s"}
            </span>
          )}
          <div style={{ display: "flex", alignItems: "center", gap: 4, background: "var(--bg-3)",
            borderRadius: 6, padding: "2px 6px" }}>
            <button className="btn small" onClick={() => setZoom(Math.max(20, pxPerSecond - 5))}>－</button>
            <span style={{ fontSize: 11, color: "var(--text-dim)" }}>{Math.round(pxPerSecond)}px/s</span>
            <button className="btn small" onClick={() => setZoom(Math.min(140, pxPerSecond + 5))}>＋</button>
          </div>
          <select value={renderPreset} onChange={(e) => setRenderPreset(e.target.value)} className="btn small">
            {(Object.keys((exportOpts?.social) || { youtube_1080p: {} }))
              .map((p) => <option key={p} value={p}>{friendlyPreset(p)}</option>)}
          </select>
          <button className="btn primary small" onClick={() => render(renderPreset)} style={{
            background: "linear-gradient(135deg,#00df91,#00b070)", borderColor: "#00df91" }}>
            Render
          </button>
        </div>
      </div>

      {/* 3-panel professional layout: bin | viewer+timeline | inspector */}
      <div style={{ display: "grid", gridTemplateColumns: "240px 1fr 320px", gap: 12, flex: 1, minHeight: 0 }}>
        <div style={{ background: "var(--bg-2)", border: "1px solid var(--border)", borderRadius: 12,
          padding: 12, display: "flex", flexDirection: "column", overflow: "hidden" }}>
          <MediaBin assets={dispProject.assets} onUpload={uploadAssets}
            onPick={(a) => { setSelectedAsset(a); setSelectedClip(null); }}
            onThumb={handleThumb} />
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: 10, flex: 1, minHeight: 0 }}>
          <PreviewMonitor
            key={selectedAsset?.id || renderJob?.id || "empty"}
            src={previewSrc}
            title={selectedAsset?.filename || "Source / Program Monitor"}
            canScrollScrub={selectedAsset?.file_type === "video"}
          />
          <TimelineRail project={dispProject} setProject={setLocalProject} pxPerSecond={pxPerSecond}
            setZoom={setZoom} selectedClipId={selectedClip?.id ?? null}
            onSelectClip={handleSelectClip} onAssetDrop={handleAssetDrop} toast={toast} />
        </div>

        <div style={{ overflowY: "auto" }}>
          <Inspector clip={selectedClip} onUpdate={updateClip} project={dispProject}
            toast={toast} filters={filters} />
        </div>
      </div>

      {renderJob && (
        <RenderStatus job={renderJob} onCancel={cancelRender} toast={toast} />
      )}

      {showTranscribe && dispProject && (
        <TranscribePanel project={dispProject} toast={toast} />
      )}

      {showShare && dispProject && (
        <ShareModal project={dispProject} onClose={() => setShowShare(false)} toast={toast} />
      )}

      {showVersion && dispProject && (
        <VersionModal project={dispProject} label={versionLabel} setLabel={setVersionLabel}
          onSnapshot={snapshot} onClose={() => setShowVersion(false)} toast={toast} />
      )}

      {showAiEdit && dispProject && (
        <AiEditModal project={dispProject} onClose={() => setShowAiEdit(false)}
          onApplied={(a) => setLocalProject((p) => p ? { ...p, assets: [a, ...p.assets] } : p)}
          toast={toast} />
      )}
    </div>
  );
}

// ---- Render status -----------------------------------------------------------

function RenderStatus({
  job, onCancel, toast,
}: { job: RenderJob; onCancel: () => void; toast: ToastFn; }) {
  void toast;
  return (
    <div style={{ border: "1px solid var(--border)", borderRadius: 8, padding: 10, background: "var(--bg-3)" }}>
      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12, fontWeight: 600 }}>
        <span>Export — {job.status}</span>
        {job.status === "running" || job.status === "queued" || job.status === "processing" ? (
          <button className="btn small danger" onClick={onCancel}>Cancel</button>
        ) : null}
      </div>
      <div style={{ height: 6, background: "var(--bg-3)", borderRadius: 3, overflow: "hidden", marginTop: 6 }}>
        <div style={{ width: `${num(job.progress_pct, 0)}%`, height: "100%",
          background: "linear-gradient(90,#087cff,#00df91)" }} />
      </div>
      {job.message && <p style={{ fontSize: 11, color: "var(--text-dim)", marginTop: 4 }}>{job.message}</p>}
      {job.status === "completed" && job.output_url && (
        <div style={{ marginTop: 6, fontSize: 12 }}>
          <a href={mediaUrl(job.output_url)} target="_blank" rel="noopener noreferrer"
            style={{ color: "var(--cyan)" }}>⬇ Open / download exported video</a>
        </div>
      )}
      {job.status === "failed" && (
        <p style={{ fontSize: 11, color: "var(--danger)", marginTop: 4 }}>
          {job.error_message || job.message || "Render failed"}
        </p>
      )}
    </div>
  );
}

// ---- Transcription -----------------------------------------------------------

function TranscribePanel({
  project, toast,
}: { project: ProjectDetail; toast: ToastFn; }) {
  const [assetId, setAssetId] = useState("");
  const [busy, setBusy] = useState(false);
  const [segments, setSegments] = useState<TranscriptSegment[]>(project.transcripts || []);
  const [fmt, setFmt] = useState("srt");

  const load = useCallback(async () => {
    try {
      const res = await api<{ success: boolean; transcripts?: TranscriptSegment[] }>(
        "/api/creative/projects/" + project.id + "/transcripts");
      if (res.success) setSegments(res.transcripts || []);
    } catch (err: unknown) {
      toast((err as Error).message || "Failed to load transcripts", true);
    }
  }, [project.id, toast]);
  useEffect(() => { load(); }, [load]);

  const run = async () => {
    if (!assetId) return;
    setBusy(true);
    try {
      const res = await api<{ success: boolean; saved?: number; language?: string }>(
        "/api/creative/transcribe", {
        method: "POST",
        body: { asset_id: assetId, project_id: project.id, save_to_project: true },
      });
      if (res.success) {
        toast(`Transcribed (${res.saved} segments) · ${res.language || "auto"}`);
        load();
      }
    } catch (err: unknown) {
      toast((err as Error).message || "Transcribe failed", true);
    } finally {
      setBusy(false);
    }
  };

  const exportSub = async () => {
    try {
      const res = await api<{ success: boolean; content?: string }>(
        "/api/creative/projects/" + project.id + "/subtitles?fmt=" + fmt);
      if (res.content !== undefined) {
        const blob = new Blob([res.content],
          { type: fmt === "vtt" ? "text/vtt" : "application/x-subrip" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a"); a.href = url; a.download = "captions." + fmt;
        a.click(); URL.revokeObjectURL(url);
      }
    } catch (err: unknown) {
      toast((err as Error).message || "Export failed", true);
    }
  };

  return (
    <div style={{ background: "var(--bg-2)", border: "1px solid var(--border)", borderRadius: 12,
      padding: 14, display: "flex", flexDirection: "column", gap: 10 }}>
      <h3 style={{ fontSize: 13, fontWeight: 700, margin: 0 }}>Transcription & Captions</h3>
      <div style={{ display: "flex", gap: 8, alignItems: "flex-end" }}>
        <select value={assetId} onChange={(e) => setAssetId(e.target.value)}
          style={{ flex: 1, minWidth: 160 }} className="btn small">
          <option value="">Select an audio/video asset…</option>
          {project.assets.filter((a) => a.file_type === "audio" || a.file_type === "video").map((a) =>
            <option key={a.id} value={a.id}>{a.filename}</option>)}
        </select>
        <button className="btn primary small" onClick={run} disabled={busy || !assetId}>
          {busy ? "Transcribing…" : "Transcribe"}
        </button>
        <select value={fmt} onChange={(e) => setFmt(e.target.value)} className="btn small">
          <option value="srt">SRT</option><option value="vtt">VTT</option>
        </select>
        <button className="btn small" onClick={exportSub} disabled={!segments.length}>Export</button>
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 6, maxHeight: 170, overflowY: "auto" }}>
        {segments.map((s) => (
          <div key={s.id || s.start_time}
            style={{ fontSize: 11, padding: "4px 8px", borderRadius: 4,
              background: s.is_filler ? "rgba(210,151,34,0.15)" : "var(--bg-3)" }}>
            <span style={{ color: "var(--cyan)" }}>{fmtTime(s.start_time)}–{fmtTime(s.end_time)}</span>
            {" "} {s.text}
            {s.is_filler && <span style={{ color: "#ffd43b" }}> (filler)</span>}
          </div>
        ))}
        {segments.length === 0 && <p style={{ fontSize: 11, color: "var(--text-dim)" }}>No transcripts yet.</p>}
      </div>
    </div>
  );
}

// ---- AI Auto-Edit ------------------------------------------------------------

function AiEditModal({
  project, onClose, onApplied, toast,
}: {
  project: ProjectDetail;
  onClose: () => void;
  onApplied: (a: MediaAsset) => void;
  toast: ToastFn;
}) {
  const [assetId, setAssetId] = useState("");
  const [instr, setInstr] = useState("");
  const [exec, setExec] = useState(false);
  const [provider, setProvider] = useState("auto");
  const [model, setModel] = useState("");
  const [w, setW] = useState(1280);
  const [h, setH] = useState(720);
  const [busy, setBusy] = useState(false);
  const [plan, setPlan] = useState<AiPlan | null>(null);

  const submit = async () => {
    if (!instr.trim() || !assetId) { toast("Instruction + asset required", true); return; }
    setBusy(true);
    try {
      const body: Record<string, unknown> = {
        instruction: instr, asset_id: assetId, project_id: project.id,
        execute: exec, save_to_project: true, width: w, height: h,
      };
      if (provider !== "auto") body.provider = provider;
      if (model) body.model = model;
      const res = await api<{ success: boolean; plan?: AiPlan; applied?: unknown[];
        skipped?: unknown[]; asset?: MediaAsset }>(
        "/api/creative/ai-edit", { method: "POST", body });
      if (res.success) {
        setPlan(res.plan ?? null);
        if (res.asset) onApplied(res.asset);
        toast(exec ? "AI edit applied" : "Auto-edit plan ready");
      }
    } catch (err: unknown) {
      toast((err as Error).message || "AI edit failed", true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.85)", zIndex: 1000,
      display: "flex", alignItems: "center", justifyContent: "center", padding: 16 }}>
      <div style={{ background: "var(--bg-2)", border: "1px solid var(--border)", borderRadius: 16,
        maxWidth: 520, width: "100%", padding: 22, maxHeight: "85vh", overflowY: "auto" }}>
        <h2 style={{ fontSize: 18, fontWeight: 700, marginBottom: 14 }}>AI Auto-Edit</h2>
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <div>
            <label style={{ fontSize: 12, fontWeight: 600, color: "var(--text-dim)" }}>Asset</label>
            <select value={assetId} onChange={(e) => setAssetId(e.target.value)} style={{ width: "100%" }}>
              <option value="">Choose an asset…</option>
              {project.assets.map((a) => <option key={a.id} value={a.id}>{a.filename}</option>)}
            </select>
          </div>
          <div>
            <label style={{ fontSize: 12, fontWeight: 600, color: "var(--text-dim)" }}>Instruction</label>
            <textarea value={instr} onChange={(e) => setInstr(e.target.value)} rows={3}
              placeholder="Make it cinematic with a warm color grade and add a subtle film grain."
              style={{ width: "100%" }} />
          </div>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <Sel label="Provider" value={provider} onChange={setProvider}
              options={[["auto", "Auto"], ["anthropic", "Anthropic"], ["openai", "OpenAI"]]} />
            <div style={{ flex: 1, minWidth: 110 }}>
              <label style={{ fontSize: 12, fontWeight: 600, color: "var(--text-dim)" }}>Model</label>
              <input type="text" value={model} onChange={(e) => setModel(e.target.value)}
                placeholder="e.g. gpt-image-edit" style={{ width: "100%" }} />
            </div>
            <Num label="Width" v={w} onChange={setW} />
            <Num label="Height" v={h} onChange={setH} />
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <input type="checkbox" id="aiedit-exec" checked={exec}
              onChange={(e) => setExec(e.target.checked)} />
            <label htmlFor="aiedit-exec" style={{ fontSize: 12 }}>Execute plan (renders a new asset)</label>
          </div>
        </div>

        {plan && (
          <div style={{ marginTop: 14, border: "1px solid var(--border)", borderRadius: 8,
            padding: 10, background: "var(--bg-3)" }}>
            <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 6 }}>AI Plan</div>
            {plan.explanation && (
              <p style={{ fontSize: 11, color: "var(--text-dim)" }}>{plan.explanation}</p>
            )}
            <div style={{ display: "flex", flexDirection: "column", gap: 4, marginTop: 6 }}>
              {plan.ops.map((op, i) => (
                <div key={i} style={{ fontSize: 11, fontFamily: "monospace" }}>
                  {op.op}{op.name ? " · " + String(op.name) : ""}
                </div>
              ))}
            </div>
            {plan.errors && plan.errors.length > 0 && (
              <p style={{ fontSize: 11, color: "var(--danger)", marginTop: 4 }}>{plan.errors.join("; ")}</p>
            )}
          </div>
        )}

        <div style={{ display: "flex", justifyContent: "flex-end", gap: 10, marginTop: 18 }}>
          <button className="btn" onClick={onClose}>Close</button>
          <button className="btn primary" disabled={busy} onClick={submit}>
            {busy ? "Working…" : (exec ? "Plan &amp; Execute" : "Plan")}
          </button>
        </div>
      </div>
    </div>
  );
}

// ---- Share / Version modals --------------------------------------------------

function ShareModal({ project, onClose, toast }: {
  project: ProjectDetail; onClose: () => void; toast: ToastFn;
}) {
  const [shares, setShares] = useState<Share[]>([]);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<"viewer" | "editor">("viewer");
  const [days, setDays] = useState("");
  const [inviteToken, setInviteToken] = useState("");

  const load = useCallback(async () => {
    try {
      const res = await api<{ success: boolean; shares?: Share[] }>(
        "/api/creative/projects/" + project.id + "/shares");
      if (res.success) setShares(res.shares || []);
    } catch (err: unknown) {
      toast((err as Error).message || "Failed to load shares", true);
    }
  }, [project.id, toast]);
  useEffect(() => { load(); }, [load]);

  const create = async () => {
    try {
      const res = await api<{ success: boolean; share?: Share }>(
        "/api/creative/projects/" + project.id + "/shares", {
        method: "POST", body: { shared_with_email: email || undefined, role,
          expires_in_days: days ? parseInt(days, 10) : undefined },
      });
      if (res.success && res.share) {
        setShares([res.share, ...shares]);
        toast("Pending invite saved; access is not active yet");
        setEmail("");
      }
    } catch (err: unknown) {
      toast((err as Error).message || "Create share failed", true);
    }
  };
  const revoke = async (id: string) => {
    try {
      await api<{ success: boolean }>(
        "/api/creative/projects/" + project.id + "/shares/" + id, { method: "DELETE" });
      setShares(shares.filter((s) => s.id !== id)); toast("Share revoked");
    } catch (err: unknown) {
      toast((err as Error).message || "Revoke failed", true);
    }
  };
  const acceptInvitation = async () => {
    if (!inviteToken.trim()) {
      toast("Enter an invite token", true);
      return;
    }
    try {
      await api<{ success: boolean }>(
        "/api/creative/shares/accept",
        { method: "POST", body: { token: inviteToken.trim() } },
      );
      toast("Project share accepted");
      setInviteToken("");
      load();
    } catch (err: unknown) {
      toast((err as Error).message || "Accept invite failed", true);
    }
  };

  return (
    <div style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.8)", zIndex: 1000,
      display: "flex", alignItems: "center", justifyContent: "center", padding: 16 }}>
      <div style={{ background: "var(--bg-2)", border: "1px solid var(--border)", borderRadius: 16,
        maxWidth: 420, width: "100%", padding: 20 }}>
        <h2 style={{ fontSize: 18, fontWeight: 700, marginBottom: 8 }}>Share Project</h2>
        <p style={{ fontSize: 12, color: "var(--text-dim)", marginBottom: 14 }}>
          Email delivery is not available yet. Share the generated invite token with the
          intended Jalora account; access becomes active only after that account accepts it.
        </p>
        <div style={{ display: "flex", gap: 8, marginBottom: 14 }}>
          <input type="email" placeholder="email@example.com" value={email}
            onChange={(e) => setEmail(e.target.value)} style={{ flex: 1 }} />
          <select value={role} onChange={(event) => {
            if (event.target.value === "viewer" || event.target.value === "editor") {
              setRole(event.target.value);
            }
          }}>
            <option value="viewer">Viewer</option><option value="editor">Editor</option>
          </select>
        </div>
        <div style={{ display: "flex", gap: 8, marginBottom: 14 }}>
          <input type="number" min={1} max={365} placeholder="expires in days" value={days}
            onChange={(e) => setDays(e.target.value)} style={{ width: 140 }} />
          <button className="btn primary small" disabled={!email.trim()} onClick={create}
            style={{ flex: 1 }}>
            Save Pending Invite
          </button>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 8, maxHeight: 180, overflowY: "auto" }}>
          {shares.map((s) => (
            <div key={s.id} style={{ fontSize: 12, padding: 8, borderRadius: 6, background: "var(--bg-3)",
              display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <div style={{ minWidth: 0 }}>
                <div style={{ color: "var(--text-dim)" }}>
                  {s.shared_with_user_id ? "Active" : "Pending"} · {s.role} {s.shared_with_email ? "· " + s.shared_with_email : ""}
                </div>
                {s.token && !s.shared_with_user_id && (
                  <div style={{ marginTop: 4, fontFamily: "monospace", wordBreak: "break-all" }}>
                    Invite token: {s.token}
                  </div>
                )}
              </div>
              <button className="btn small danger" onClick={() => revoke(s.id)}>✕</button>
            </div>
          ))}
          {shares.length === 0 && <p style={{ fontSize: 12, color: "var(--text-dim)" }}>No active shares.</p>}
        </div>
        <div style={{ display: "flex", gap: 8, marginTop: 14 }}>
          <input
            placeholder="Invite token"
            value={inviteToken}
            onChange={(event) => setInviteToken(event.target.value)}
            style={{ flex: 1 }}
          />
          <button className="btn primary small" onClick={acceptInvitation}>
            Accept
          </button>
        </div>
        <div style={{ marginTop: 14, textAlign: "right" }}>
          <button className="btn" onClick={onClose}>Close</button>
        </div>
      </div>
    </div>
  );
}

function VersionModal({ project, label, setLabel, onSnapshot, onClose, toast }: {
  project: ProjectDetail; label: string; setLabel: (v: string) => void;
  onSnapshot: () => void; onClose: () => void; toast: ToastFn;
}) {
  const [versions, setVersions] = useState<Version[]>([]);
  const load = useCallback(async () => {
    try {
      const res = await api<{ success: boolean; versions?: Version[] }>(
        "/api/creative/projects/" + project.id + "/versions");
      if (res.success) setVersions(res.versions || []);
    } catch (err: unknown) {
      toast((err as Error).message || "Failed to load versions", true);
    }
  }, [project.id, toast]);
  useEffect(() => { load(); }, [load]);

  const restore = async (v: Version) => {
    if (!confirm(`Restore version ${v.version_no}? The current timeline will be replaced.`)) return;
    try {
      const res = await api<{ success: boolean; project?: ProjectDetail }>(
        "/api/creative/projects/" + project.id + "/versions/" + v.id + "/restore",
        { method: "POST" });
      if (res.success) { toast("Version restored"); onClose(); }
    } catch (err: unknown) {
      toast((err as Error).message || "Restore failed", true);
    }
  };

  return (
    <div style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.8)", zIndex: 1000,
      display: "flex", alignItems: "center", justifyContent: "center", padding: 16 }}>
      <div style={{ background: "var(--bg-2)", border: "1px solid var(--border)", borderRadius: 16,
        maxWidth: 420, width: "100%", padding: 20 }}>
        <h2 style={{ fontSize: 18, fontWeight: 700, marginBottom: 14 }}>Version History</h2>
        <div style={{ display: "flex", gap: 8, marginBottom: 16 }}>
          <input type="text" placeholder="version label" value={label}
            onChange={(e) => setLabel(e.target.value)} style={{ flex: 1 }} />
          <button className="btn primary small" onClick={onSnapshot}>Snapshot</button>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 6, maxHeight: 200, overflowY: "auto" }}>
          {versions.map((v) => (
            <div key={v.id} style={{ fontSize: 12, padding: 8, borderRadius: 6, background: "var(--bg-3)",
              display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <div>v{v.version_no} {v.label ? "· " + v.label : ""}
                <span style={{ color: "var(--text-dim)", float: "right", fontSize: 10 }}>
                  {v.created_at ? new Date(v.created_at).toLocaleString() : ""}
                </span>
              </div>
              <button className="btn small danger" onClick={() => restore(v)}>Restore</button>
            </div>
          ))}
          {versions.length === 0 && <p style={{ fontSize: 12, color: "var(--text-dim)" }}>No snapshots yet.</p>}
        </div>
        <div style={{ marginTop: 14, textAlign: "right" }}>
          <button className="btn" onClick={onClose}>Close</button>
        </div>
      </div>
    </div>
  );
}

// ---- Templates / Brands / Presets view ---------------------------------------

function TemplatesView({ toast }: { toast: ToastFn }) {
  const [templates, setTemplates] = useState<Template[]>([]);
  const [presets, setPresets] = useState<EffectPreset[]>([]);
  const [brands, setBrands] = useState<BrandKit[]>([]);
  const [applyId, setApplyId] = useState<string | null>(null);
  const [applyTitle, setApplyTitle] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [t, e, b] = await Promise.all([
        api<{ success: boolean; templates?: Template[] }>("/api/creative/templates"),
        api<{ success: boolean; presets?: EffectPreset[] }>("/api/creative/effect-presets"),
        api<{ success: boolean; brand_kits?: BrandKit[] }>("/api/creative/brand-kits"),
      ]);
      if (t.success) setTemplates(t.templates || []);
      if (e.success) setPresets(e.presets || []);
      if (b.success) setBrands(b.brand_kits || []);
    } catch (err: unknown) {
      toast((err as Error).message || "Failed to load templates", true);
    }
  }, [toast]);
  useEffect(() => { load(); }, [load]);

  const apply = async (id: string) => {
    setBusy(true);
    try {
      const res = await api<{ success: boolean }>(
        "/api/creative/templates/" + id + "/apply", { method: "POST", body: { title: applyTitle } });
      if (res.success) { toast("Template applied"); setApplyId(null); setApplyTitle(""); }
    } catch (err: unknown) {
      toast((err as Error).message || "Apply failed", true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ maxWidth: 1200, width: "100%", margin: "0 auto" }}>
      <h1 style={{ fontSize: 22, fontWeight: 700, marginBottom: 20 }}>Templates &amp; Brand Kits</h1>

      <h2 style={{ fontSize: 16, fontWeight: 700, marginTop: 16 }}>Templates</h2>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill,minmax(260px,1fr))", gap: 16 }}>
        {templates.map((tpl) => (
          <div key={tpl.id} style={{ background: "var(--bg-2)", border: "1px solid var(--border)",
            borderRadius: 12, padding: 16, display: "flex", flexDirection: "column", gap: 10 }}>
            <div style={{ height: 120, background: "var(--bg-3)", borderRadius: 8,
              display: "flex", alignItems: "center", justifyContent: "center",
              border: "1px solid var(--border)" }}>
              <span style={{ fontSize: 32 }}>{tpl.kind === "video" ? "🎞" : "🖼"}</span>
            </div>
            <h3 style={{ fontSize: 15, fontWeight: 600 }}>{tpl.title}</h3>
            <span style={{ fontSize: 10, textTransform: "uppercase", padding: "2px 8px", borderRadius: 4,
              background: "rgba(8,127,255,0.15)", color: "var(--cyan)" }}>{tpl.category} · {tpl.kind}</span>
            <button className="btn primary small"
              onClick={() => { setApplyId(tpl.id); setApplyTitle(""); }}>Apply</button>
          </div>
        ))}
        {templates.length === 0 && <p style={{ fontSize: 12, color: "var(--text-dim)" }}>No templates.</p>}
      </div>

      <h2 style={{ fontSize: 16, fontWeight: 700, marginTop: 24 }}>Effect Presets</h2>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill,minmax(200px,1fr))", gap: 10, marginTop: 12 }}>
        {presets.map((p) => (
          <div key={p.id} style={{ background: "var(--bg-3)", border: "1px solid var(--border)",
            borderRadius: 8, padding: 10, fontSize: 12 }}>
            <div style={{ fontWeight: 600 }}>{p.name}</div>
            <div style={{ color: "var(--text-dim)" }}>{p.category} · {p.kind}</div>
          </div>
        ))}
      </div>

      <h2 style={{ fontSize: 16, fontWeight: 700, marginTop: 24 }}>Brand Kits</h2>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill,minmax(200px,1fr))", gap: 10, marginTop: 12 }}>
        {brands.map((bk) => (
          <div key={bk.id} style={{ background: "var(--bg-3)", border: "1px solid var(--border)",
            borderRadius: 8, padding: 10, fontSize: 12 }}>
            <div style={{ fontWeight: 600 }}>{bk.name}</div>
            <div style={{ display: "flex", gap: 4, marginTop: 4 }}>
              {bk.colors.map((c) => <span key={c} style={{ width: 14, height: 14, borderRadius: 3,
                background: c, border: "1px solid var(--border)" }} title={c} />)}
            </div>
            {bk.fonts.length > 0 && <div style={{ color: "var(--text-dim)" }}>Fonts: {bk.fonts.join(", ")}</div>}
          </div>
        ))}
        {brands.length === 0 && <p style={{ fontSize: 12, color: "var(--text-dim)" }}>No brand kits saved.</p>}
      </div>

      {applyId && (
        <div style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.8)", zIndex: 1000,
          display: "flex", alignItems: "center", justifyContent: "center", padding: 16 }}>
          <div style={{ background: "var(--bg-2)", border: "1px solid var(--border)", borderRadius: 16,
            maxWidth: 360, width: "100%", padding: 20 }}>
            <h2 style={{ fontSize: 17, fontWeight: 700, marginBottom: 12 }}>Apply Template</h2>
            <input type="text" placeholder="project title (optional)" value={applyTitle}
              onChange={(e) => setApplyTitle(e.target.value)} style={{ width: "100%", marginBottom: 16 }} />
            <div style={{ display: "flex", gap: 10, justifyContent: "flex-end" }}>
              <button className="btn" onClick={() => setApplyId(null)}>Cancel</button>
              <button className="btn primary" disabled={busy} onClick={() => apply(applyId)}>
                {busy ? "Applying…" : "Apply"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

// ---- App (top-level wiring) --------------------------------------------------

function ThreeDDataChart({
  kind,
  title,
  labels,
  values,
  zAxisLabel,
}: {
  kind: "3d_line" | "3d_scatter" | "3d_surface";
  title: string;
  labels: string;
  values: string;
  zAxisLabel: string;
}) {
  const hostRef = useRef<HTMLDivElement | null>(null);
  const [status, setStatus] = useState("Preparing 3D chart...");

  useEffect(() => {
    const host = hostRef.current;
    if (!host) return;
    let frame = 0;
    let cleanup: (() => void) | undefined;

    void (async () => {
      try {
        const { OrbitControls } = await import("three/examples/jsm/controls/OrbitControls.js");
        const parsedLabels = labels.split(",").map((value) => value.trim()).filter(Boolean);
        const parsedSeries = values.split("\n").map((line) => {
          const separator = line.indexOf(":");
          const name = separator >= 0 ? line.slice(0, separator).trim() : "Series";
          const raw = separator >= 0 ? line.slice(separator + 1) : line;
          const numbers = raw.split(",").map((value) => Number(value.trim())).filter((value) => Number.isFinite(value));
          return { name, numbers };
        }).filter((series) => series.numbers.length);
        if (!parsedLabels.length || !parsedSeries.length) {
          setStatus("Enter X labels and at least one Y value series.");
          return;
        }

        const scene = new THREE.Scene();
        scene.background = new THREE.Color("#07111f");
        const camera = new THREE.PerspectiveCamera(42, host.clientWidth / Math.max(host.clientHeight, 1), 0.1, 1000);
        camera.position.set(7, 5.5, 8);
        const renderer = new THREE.WebGLRenderer({ antialias: true });
        renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
        renderer.setSize(host.clientWidth, host.clientHeight);
        host.appendChild(renderer.domElement);

        const controls = new OrbitControls(camera, renderer.domElement);
        controls.enableDamping = true;
        controls.dampingFactor = 0.08;
        controls.enablePan = true;

        scene.add(new THREE.GridHelper(10, 10, "#20c997", "#25384f"));
        scene.add(new THREE.AmbientLight(0xffffff, 1.5));
        const light = new THREE.DirectionalLight(0xffffff, 2);
        light.position.set(5, 8, 6);
        scene.add(light);

        const allValues = parsedSeries.flatMap((series) => series.numbers);
        const minValue = Math.min(...allValues, 0);
        const maxValue = Math.max(...allValues, 1);
        const ySpan = maxValue - minValue || 1;
        const xCount = Math.max(...parsedLabels.map((_, index) => index + 1), 1);
        const zCount = Math.max(parsedSeries.length - 1, 1);
        const palette = [0x20c997, 0x087cff, 0xf59f00, 0x845ef7, 0xfa5252, 0x15aabf];
        const pointObjects: THREE.Mesh[] = [];

        const point = (xIndex: number, yValue: number, zIndex: number) => {
          const x = xCount <= 1 ? 0 : (xIndex / (xCount - 1) - 0.5) * 8;
          const y = ((yValue - minValue) / ySpan - 0.5) * 5;
          const z = parsedSeries.length <= 1 ? 0 : (zIndex / zCount - 0.5) * 5;
          return new THREE.Vector3(x, y, z);
        };

        parsedSeries.forEach((series, zIndex) => {
          const positions: THREE.Vector3[] = [];
          series.numbers.forEach((value, xIndex) => {
            if (xIndex >= parsedLabels.length) return;
            positions.push(point(xIndex, value, zIndex));
          });

          if (kind === "3d_surface" && positions.length > 1) {
            series.numbers.forEach((value, xIndex) => {
              if (xIndex >= parsedLabels.length) return;
              const position = point(xIndex, value, zIndex);
              const sphere = new THREE.Mesh(
                new THREE.SphereGeometry(0.07, 12, 12),
                new THREE.MeshStandardMaterial({ color: palette[zIndex % palette.length], roughness: 0.45 }),
              );
              sphere.position.copy(position);
              sphere.userData = { label: `${parsedLabels[xIndex]} · ${series.name}: ${value}` };
              scene.add(sphere);
              pointObjects.push(sphere);
            });
            if (zIndex < parsedSeries.length - 1) {
              const next = parsedSeries[zIndex + 1];
              const vertices: number[] = [];
              const indices: number[] = [];
              const rowCount = Math.min(series.numbers.length, next.numbers.length, parsedLabels.length);
              for (let xIndex = 0; xIndex < rowCount; xIndex++) {
                vertices.push(...point(xIndex, series.numbers[xIndex], zIndex).toArray());
                vertices.push(...point(xIndex, next.numbers[xIndex], zIndex + 1).toArray());
              }
              for (let xIndex = 0; xIndex < rowCount - 1; xIndex++) {
                const base = xIndex * 2;
                indices.push(base, base + 1, base + 2, base + 1, base + 3, base + 2);
              }
              const geometry = new THREE.BufferGeometry();
              geometry.setAttribute("position", new THREE.Float32BufferAttribute(vertices, 3));
              geometry.setIndex(indices);
              geometry.computeVertexNormals();
              const surface = new THREE.Mesh(
                geometry,
                new THREE.MeshStandardMaterial({ color: palette[zIndex % palette.length], transparent: true, opacity: 0.42, side: THREE.DoubleSide, wireframe: false }),
              );
              scene.add(surface);
            }
          } else {
            positions.forEach((position, xIndex) => {
              const sphere = new THREE.Mesh(
                new THREE.SphereGeometry(kind === "3d_line" ? 0.09 : 0.13, 16, 16),
                new THREE.MeshStandardMaterial({ color: palette[zIndex % palette.length], roughness: 0.45 }),
              );
              sphere.position.copy(position);
              sphere.userData = { label: `${parsedLabels[xIndex]} · ${series.name}: ${series.numbers[xIndex]}` };
              scene.add(sphere);
              pointObjects.push(sphere);
            });
          }

          if (kind === "3d_line" && positions.length > 1) {
            const geometry = new THREE.BufferGeometry().setFromPoints(positions);
            const line = new THREE.Line(
              geometry,
              new THREE.LineBasicMaterial({ color: palette[zIndex % palette.length], linewidth: 2 }),
            );
            scene.add(line);
          }
        });

        const raycaster = new THREE.Raycaster();
        const pointer = new THREE.Vector2();
        const inspect = (event: PointerEvent) => {
          const rect = renderer.domElement.getBoundingClientRect();
          pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
          pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
          raycaster.setFromCamera(pointer, camera);
          const hit = raycaster.intersectObjects(pointObjects, false)[0];
          setStatus(hit ? String(hit.object.userData.label) : `X: period · Y: value · Z: ${zAxisLabel} (${parsedSeries.map((series) => series.name).join(", ")})`);
        };
        renderer.domElement.addEventListener("pointermove", inspect);

        const animate = () => {
          frame = requestAnimationFrame(animate);
          controls.update();
          renderer.render(scene, camera);
        };
        animate();

        const resize = () => {
          camera.aspect = host.clientWidth / Math.max(host.clientHeight, 1);
          camera.updateProjectionMatrix();
          renderer.setSize(host.clientWidth, host.clientHeight);
        };
        window.addEventListener("resize", resize);
        setStatus(`X: period · Y: actual value · Z: ${zAxisLabel} (${parsedSeries.map((series) => series.name).join(", ")})`);
        cleanup = () => {
          cancelAnimationFrame(frame);
          window.removeEventListener("resize", resize);
          renderer.domElement.removeEventListener("pointermove", inspect);
          controls.dispose();
          renderer.dispose();
          renderer.domElement.remove();
        };
      } catch {
        setStatus("The 3D chart could not initialize in this browser.");
      }
    })();

    return () => cleanup?.();
  }, [kind, title, labels, values, zAxisLabel]);

  return (
    <div style={{ display: "grid", gap: 8 }}>
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        <button type="button" className="btn" onClick={() => hostRef.current?.requestFullscreen?.()}>Full-screen chart</button>
      </div>
      <div
        ref={hostRef}
        aria-label={`${title} true 3D chart. Use pointer or touch to rotate, pan and zoom.`}
        style={{ height: 420, border: "1px solid var(--border)", borderRadius: 12, overflow: "hidden", background: "#07111f" }}
      />
      <small role="status" style={{ color: "var(--text-dim)" }}>{status}</small>
    </div>
  );
}

function DataVisualizationView({
  toast,
  initialChartType = "bar",
}: {
  toast: (msg: string, err?: boolean) => void;
  initialChartType?: "table" | "bar" | "line" | "pie" | "scatter" | "area" | "3d_line" | "3d_scatter" | "3d_surface";
}) {
  const [chartType, setChartType] = useState(initialChartType);
  const [title, setTitle] = useState("Comparison");
  const [labels, setLabels] = useState("Q1,Q2,Q3,Q4");
  const [values, setValues] = useState("Income:120,150,140,180\nExpenses:80,95,110,100");
  const [resultAsset, setResultAsset] = useState<MediaAsset | null>(null);
  const [busy, setBusy] = useState(false);
  const [uploadBusy, setUploadBusy] = useState(false);
  const [uploadInfo, setUploadInfo] = useState("");
  const [zAxisLabel, setZAxisLabel] = useState("Series");
  const [analysisSummaries, setAnalysisSummaries] = useState<Array<Record<string, unknown>>>([]);
  const [search, setSearch] = useState("");
  const [sortColumn, setSortColumn] = useState("label");
  const [sortAscending, setSortAscending] = useState(true);

  const uploadCsv = async (file: File) => {
    setUploadBusy(true);
    setUploadInfo("");
    try {
      const form = new FormData();
      form.append("file", file, file.name);
      const result = await api<{
        success: boolean;
        asset: MediaAsset;
        labels: string[];
        columns: Array<{ name: string; type: string; missing: number }>;
        row_count: number;
        column_count: number;
        preview: string[][];
      }>("/api/creative/visualize/csv", { method: "POST", formData: form });
      setResultAsset(result.asset);
      try {
        const analysis = await api<{ success: boolean; summaries: Array<Record<string, unknown>> }>(
          "/api/creative/visualize/analyze",
          { method: "POST", body: { asset_id: result.asset.id } },
        );
        setAnalysisSummaries(analysis.summaries || []);
      } catch {
        setAnalysisSummaries([]);
      }
      setChartType("table");
      setLabels(result.labels.join(","));
      const numericColumns = result.columns
        .map((column, index) => ({ column, index }))
        .filter(({ column }) => column.type === "number");
      if (numericColumns.length) {
        setValues(numericColumns.map(({ column, index }) =>
          `${column.name}:${result.preview.map((row) => row[index] || "").join(",")}`
        ).join("\n"));
      }
      const missing = result.columns.reduce((total, column) => total + column.missing, 0);
      setUploadInfo(`Imported ${result.row_count} rows and ${result.column_count} columns. Missing values: ${missing}.`);
      toast("CSV imported and analyzed");
    } catch (error) {
      toast(error instanceof Error ? error.message : String(error), true);
    } finally {
      setUploadBusy(false);
    }
  };

  const createVisualization = async () => {
    const parsedLabels = labels.split(",").map((value) => value.trim()).filter(Boolean);
    const series = values.split("\n").map((line) => {
      const separator = line.indexOf(":");
      const name = separator >= 0 ? line.slice(0, separator).trim() : "Series";
      const raw = separator >= 0 ? line.slice(separator + 1) : line;
      const parsedValues = raw.split(",").map((value) => Number(value.trim())).filter((value) => Number.isFinite(value));
      return { name, values: parsedValues };
    }).filter((series) => series.name && series.values.length);
    if (!series.length) {
      toast("Enter at least one named data series.", true);
      return;
    }
    setBusy(true);
    try {
      const result = await api<{ success: boolean; asset: MediaAsset }>(
        "/api/creative/visualize",
        {
          method: "POST",
          body: { chart_type: chartType, title: title.trim(), labels: parsedLabels, series },
        },
      );
      setResultAsset(result.asset);
      toast("Visualization created from the supplied data");
    } catch (error) {
      toast(error instanceof Error ? error.message : String(error), true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ maxWidth: 820, width: "100%", margin: "0 auto", display: "grid", gap: 14 }}>
      <h1 style={{ fontSize: 22, margin: 0 }}>{chartType.startsWith("3d_") ? "3D Data Visualization" : "Data Visualization"}</h1>
      <p style={{ color: "var(--text-dim)", fontSize: 13 }}>
        Tables and charts are generated only from values supplied in this form. Missing values are not invented.
      </p>
      <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap", border: "1px dashed var(--border)", borderRadius: 12, padding: 12 }}>
        <label style={{ display: "grid", gap: 5 }}>
          <span>Upload CSV for analysis</span>
          <input
            type="file"
            accept=".csv,text/csv"
            disabled={uploadBusy}
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file) void uploadCsv(file);
              event.currentTarget.value = "";
            }}
          />
        </label>
        {uploadBusy && <small style={{ color: "var(--text-dim)" }}>Analyzing CSV...</small>}
        {uploadInfo && <small role="status" style={{ color: "var(--accent)" }}>{uploadInfo}</small>}
      </div>
      {analysisSummaries.length > 0 && (
        <div aria-label="CSV analysis summary" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))", gap: 8 }}>
          {analysisSummaries.map((summary) => (
            <div key={String(summary.name)} style={{ border: "1px solid var(--border)", borderRadius: 10, padding: 10 }}>
              <strong>{String(summary.name)}</strong>
              <div style={{ color: "var(--text-dim)", fontSize: 12, marginTop: 4 }}>
                {String(summary.type)} · {String(summary.count)} values · {String(summary.missing)} missing
              </div>
              {summary.type === "number" && (
                <div style={{ fontSize: 12, marginTop: 5 }}>
                  Min {Number(summary.minimum).toLocaleString()} · Max {Number(summary.maximum).toLocaleString()} · Mean {Number(summary.mean).toFixed(2)}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(220px,1fr))", gap: 10 }}>
        <label>
          <span>Visualization type</span>
          <select value={chartType} onChange={(event) => setChartType(event.target.value as typeof chartType)}>
            <option value="table">Table / CSV</option>
            <option value="bar">Bar chart</option>
            <option value="line">Line chart</option>
            <option value="pie">Pie chart</option>
            <option value="scatter">Scatter chart</option>
            <option value="area">Area chart</option>
            <option value="3d_line">3D line graph</option>
            <option value="3d_scatter">3D scatter plot</option>
            <option value="3d_surface">3D surface plot</option>
          </select>
        </label>
        <label>
          <span>Title</span>
          <input value={title} onChange={(event) => setTitle(event.target.value)} />
        </label>
        {chartType.startsWith("3d_") && (
          <label>
            <span>Z-axis label</span>
            <input value={zAxisLabel} onChange={(event) => setZAxisLabel(event.target.value)} />
          </label>
        )}
      </div>
      <label>
        <span>Labels (comma separated)</span>
        <input value={labels} onChange={(event) => setLabels(event.target.value)} />
      </label>
      <label>
        <span>Series (Name:value,value)</span>
        <textarea value={values} onChange={(event) => setValues(event.target.value)} rows={5} />
      </label>
      <button type="button" className="btn primary" disabled={busy} onClick={() => void createVisualization()}>
        {busy ? "Creating..." : "Create visualization"}
      </button>
      {chartType.startsWith("3d_") && (
        <div style={{ display: "grid", gap: 8 }}>
          <small style={{ color: "var(--text-dim)" }}>
            3D mode uses period on X, actual values on Y, and series names as categorical Z positions. No Z values are invented.
          </small>
          <ThreeDDataChart
            kind={chartType as "3d_line" | "3d_scatter" | "3d_surface"}
            title={title}
            labels={labels}
            values={values}
            zAxisLabel={zAxisLabel}
          />
        </div>
      )}
      {resultAsset && (
        <div style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 12 }}>
          {chartType.startsWith("3d_") ? (
            <a className="btn" href={mediaUrl(resultAsset.url)} download={resultAsset.filename}>Download 3D chart data (JSON)</a>
          ) : chartType === "table" ? (
            <div style={{ display: "grid", gap: 10 }}>
              <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                <input
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  placeholder="Search table"
                  aria-label="Search table"
                  style={{ maxWidth: 260 }}
                />
                <a className="btn" href={mediaUrl(resultAsset.url)} download={resultAsset.filename}>Download CSV</a>
              </div>
              <div style={{ overflowX: "auto" }}>
                <table style={{ width: "100%", borderCollapse: "collapse" }}>
                  <thead>
                    <tr>
                      {["label", ...values.split("\n").map((line) => line.indexOf(":") >= 0 ? line.slice(0, line.indexOf(":")).trim() : "Series")].map((column) => (
                        <th
                          key={column}
                          style={{ textAlign: "left", borderBottom: "1px solid var(--border)", padding: 8, cursor: "pointer" }}
                          onClick={() => {
                            setSortColumn((current) => current === column ? current : column);
                            setSortAscending((current) => sortColumn === column ? !current : true);
                          }}
                        >
                          {column} {sortColumn === column ? (sortAscending ? "▲" : "▼") : ""}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {labels.split(",").map((label, labelIndex) => ({ label: label.trim(), labelIndex }))
                      .filter(({ label }) => label.toLowerCase().includes(search.trim().toLowerCase()))
                      .sort((a, b) => {
                        if (sortColumn === "label") return sortAscending ? a.label.localeCompare(b.label) : b.label.localeCompare(a.label);
                        const seriesIndex = values.split("\n").findIndex((line) => (line.indexOf(":") >= 0 ? line.slice(0, line.indexOf(":")).trim() : "Series") === sortColumn);
                        const readValue = (rowIndex: number) => {
                          const line = values.split("\n")[seriesIndex];
                          if (!line) return 0;
                          const separator = line.indexOf(":");
                          const raw = separator >= 0 ? line.slice(separator + 1) : line;
                          return Number(raw.split(",")[rowIndex]?.trim()) || 0;
                        };
                        return sortAscending ? readValue(a.labelIndex) - readValue(b.labelIndex) : readValue(b.labelIndex) - readValue(a.labelIndex);
                      })
                      .map(({ label, labelIndex }) => (
                        <tr key={`${label}-${labelIndex}`}>
                          <td style={{ borderBottom: "1px solid var(--border)", padding: 8 }}>{label}</td>
                          {values.split("\n").map((line, seriesIndex) => {
                            const separator = line.indexOf(":");
                            const raw = separator >= 0 ? line.slice(separator + 1) : line;
                            return <td key={seriesIndex} style={{ borderBottom: "1px solid var(--border)", padding: 8 }}>{raw.split(",")[labelIndex]?.trim() || ""}</td>;
                          })}
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
            </div>
          ) : (
            <img
              src={mediaUrl(resultAsset.url)}
              alt={title}
              style={{ width: "100%", maxHeight: 540, objectFit: "contain", borderRadius: 8 }}
            />
          )}
        </div>
      )}
    </div>
  );
}

function ThreeDViewerView({ toast }: { toast: (msg: string, err?: boolean) => void }) {
  const hostRef = useRef<HTMLDivElement | null>(null);
  const [assetId, setAssetId] = useState("");
  const [assetUrl, setAssetUrl] = useState("");
  const [assetFormat, setAssetFormat] = useState("");
  const [assets, setAssets] = useState<MediaAsset[]>([]);
  const [status, setStatus] = useState("No 3D asset loaded.");
  const [wireframe, setWireframe] = useState(false);
  const [lightIntensity, setLightIntensity] = useState(2);
  const [resetVersion, setResetVersion] = useState(0);
  const [uploadBusy, setUploadBusy] = useState(false);
  const [meshPrompt, setMeshPrompt] = useState("");
  const [meshBusy, setMeshBusy] = useState(false);

  useEffect(() => {
    let cancelled = false;
    void api<{ success: boolean; assets: MediaAsset[] }>("/api/creative/assets?file_type=model")
      .then((result) => {
        if (!cancelled) setAssets(Array.isArray(result.assets) ? result.assets : []);
      })
      .catch(() => {
        if (!cancelled) setAssets([]);
      });
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    const host = hostRef.current;
    if (!host || !assetUrl) return;
    let frame = 0;
    let cleanup: (() => void) | undefined;
    (async () => {
      try {
        const [{ Scene, PerspectiveCamera, WebGLRenderer, Box3, GridHelper, AmbientLight, DirectionalLight },
          { GLTFLoader },
          { OrbitControls },
          { OBJLoader },
          { STLLoader }] = await Promise.all([
          import("three"),
          import("three/examples/jsm/loaders/GLTFLoader.js"),
          import("three/examples/jsm/controls/OrbitControls.js"),
          import("three/examples/jsm/loaders/OBJLoader.js"),
          import("three/examples/jsm/loaders/STLLoader.js"),
        ]);
        const scene = new Scene();
        scene.background = new THREE.Color("#07111f");
        const camera = new PerspectiveCamera(45, host.clientWidth / host.clientHeight, 0.1, 1000);
        camera.position.set(3, 2.5, 5);
        const renderer = new WebGLRenderer({ antialias: true });
        renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
        renderer.setSize(host.clientWidth, host.clientHeight);
        host.appendChild(renderer.domElement);
        const controls = new OrbitControls(camera, renderer.domElement);
        controls.enableDamping = true;
        controls.dampingFactor = 0.08;
        controls.enablePan = true;
        controls.minDistance = 0.5;
        controls.maxDistance = 50;
        scene.add(new GridHelper(10, 20, "#20c997", "#25384f"));
        scene.add(new AmbientLight(0xffffff, 1.4));
        const light = new DirectionalLight(0xffffff, lightIntensity);
        light.position.set(4, 6, 8);
        scene.add(light);

        const fitModel = (model: THREE.Object3D) => {
          scene.add(model);
          model.traverse((child) => {
            if ((child as THREE.Mesh).isMesh) {
              const mesh = child as THREE.Mesh;
              if (mesh.material) {
                const materials = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
                materials.forEach((material) => {
                  if ("wireframe" in material) material.wireframe = wireframe;
                });
              }
            }
          });
          const box = new Box3().setFromObject(model);
          const center = box.getCenter(new THREE.Vector3());
          const size = box.getSize(new THREE.Vector3()).length();
          model.position.sub(center);
          camera.position.set(0, Math.max(size * 0.25, 1), Math.max(size * 1.2, 3));
          camera.lookAt(0, 0, 0);
          controls.target.set(0, 0, 0);
          controls.update();
          setStatus("3D model loaded.");
        };

        if (assetFormat === "obj") {
          new OBJLoader().load(assetUrl, fitModel, undefined, () => setStatus("The OBJ model could not be loaded."));
        } else if (assetFormat === "stl") {
          new STLLoader().load(assetUrl, (geometry) => {
            geometry.computeVertexNormals();
            const material = new THREE.MeshStandardMaterial({ color: 0x7dd3fc, roughness: 0.55, metalness: 0.05, wireframe });
            fitModel(new THREE.Mesh(geometry, material));
          }, undefined, () => setStatus("The STL model could not be loaded."));
        } else {
          new GLTFLoader().load(assetUrl, (gltf) => fitModel(gltf.scene), undefined, () => setStatus("The GLB/glTF model could not be loaded."));
        }

        const animate = () => {
          frame = requestAnimationFrame(animate);
          controls.update();
          renderer.render(scene, camera);
        };
        animate();
        const resize = () => {
          camera.aspect = host.clientWidth / host.clientHeight;
          camera.updateProjectionMatrix();
          renderer.setSize(host.clientWidth, host.clientHeight);
        };
        window.addEventListener("resize", resize);
        cleanup = () => {
          cancelAnimationFrame(frame);
          window.removeEventListener("resize", resize);
          controls.dispose();
          renderer.dispose();
          renderer.domElement.remove();
        };
      } catch {
        setStatus("The WebGL 3D viewer could not initialize.");
      }
    })();
    return () => cleanup?.();
  }, [assetUrl, assetFormat, wireframe, lightIntensity, resetVersion]);

  const uploadModel = async (file: File) => {
    setUploadBusy(true);
    try {
      const projectList = await api<{ success: boolean; projects: Array<{ id: string }> }>("/api/creative/projects");
      let projectId = projectList.projects?.[0]?.id;
      if (!projectId) {
        const created = await api<{ success: boolean; project: { id: string } }>(
          "/api/creative/projects",
          { method: "POST", body: { title: "3D Viewer uploads", project_type: "3d" } },
        );
        projectId = created.project.id;
      }
      const form = new FormData();
      form.append("file", file, file.name);
      const uploaded = await api<{ success: boolean; asset: MediaAsset }>(
        `/api/creative/projects/${projectId}/assets`,
        { method: "POST", formData: form },
      );
      setAssetId(uploaded.asset.id);
      setAssetUrl("");
      setAssetFormat("");
      setStatus(`Uploaded ${file.name}. Load it to validate and inspect.`);
      const assetsResult = await api<{ success: boolean; assets: MediaAsset[] }>("/api/creative/assets?file_type=model");
      setAssets(Array.isArray(assetsResult.assets) ? assetsResult.assets : []);
      toast("3D model uploaded");
    } catch (error) {
      toast(error instanceof Error ? error.message : String(error), true);
    } finally {
      setUploadBusy(false);
    }
  };

  const loadAsset = async () => {
    if (!assetId.trim()) {
      toast("Enter an uploaded 3D asset ID.", true);
      return;
    }
    try {
      const result = await api<{ success: boolean; asset: MediaAsset; format: string }>(
        "/api/creative/3d/validate",
        { method: "POST", body: { asset_id: assetId.trim() } },
      );
      if (result.asset.url) setAssetUrl(mediaUrl(result.asset.url));
      setAssetFormat(result.format);
      setStatus(`Validated ${result.format.toUpperCase()} asset. Provider generation is not claimed.`);
    } catch (error) {
      toast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const generateMesh = async () => {
    if (!meshPrompt.trim()) {
      toast("Enter a 3D mesh prompt.", true);
      return;
    }
    setMeshBusy(true);
    try {
      const result = await api<{ success: boolean; job: GenJob }>(
        "/api/creative/generate/3d",
        { method: "POST", body: { prompt: meshPrompt, style: "realistic" } },
      );
      toast(`3D generation queued (${result.job.id.slice(0, 8)}).`);
    } catch (error) {
      toast(error instanceof Error ? error.message : String(error), true);
    } finally {
      setMeshBusy(false);
    }
  };

  return (
    <div style={{ maxWidth: 1000, width: "100%", margin: "0 auto", display: "grid", gap: 12 }}>
      <h1 style={{ fontSize: 22, margin: 0 }}>3D Viewer</h1>
      <p style={{ color: "var(--text-dim)", fontSize: 13 }}>
        Open and inspect 3D objects, products, architectural models and scenes. Supported uploads: GLB, glTF, OBJ and STL. This is a model viewer, not a numerical chart.
      </p>
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        <input
          value={meshPrompt}
          onChange={(event) => setMeshPrompt(event.target.value)}
          placeholder="Generate a rotatable 3D model, e.g. a low-poly Nairobi matatu"
          style={{ flex: 1, minWidth: 260 }}
        />
        <button type="button" className="btn primary" disabled={meshBusy}
          onClick={() => void generateMesh()}>
          {meshBusy ? "Queuing..." : "Generate 3D mesh"}
        </button>
      </div>
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        <input value={assetId} onChange={(event) => setAssetId(event.target.value)} placeholder="Uploaded 3D asset ID" style={{ flex: 1, minWidth: 220 }} />
        <button type="button" className="btn primary" onClick={() => void loadAsset()}>Load 3D asset</button>
        <label className="btn" style={{ cursor: uploadBusy ? "wait" : "pointer" }}>
          {uploadBusy ? "Uploading..." : "Upload 3D file"}
          <input
            type="file"
            accept=".glb,.gltf,.obj,.stl"
            disabled={uploadBusy}
            style={{ display: "none" }}
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file) void uploadModel(file);
              event.currentTarget.value = "";
            }}
          />
        </label>
      </div>
      {assets.length > 0 && (
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
          <label style={{ minWidth: 260, flex: 1 }}>
            <span>Uploaded 3D assets</span>
            <select
              value={assetId}
              onChange={(event) => setAssetId(event.target.value)}
              aria-label="Select uploaded 3D asset"
            >
              <option value="">Select an asset</option>
              {assets.map((asset) => (
                <option key={asset.id} value={asset.id}>{asset.filename}</option>
              ))}
            </select>
          </label>
          <button type="button" className="btn" disabled={!assetId} onClick={() => void loadAsset()}>Load selected asset</button>
        </div>
      )}
      <div style={{ display: "flex", gap: 12, flexWrap: "wrap", alignItems: "center" }}>
        <label style={{ display: "flex", gap: 6, alignItems: "center" }}>
          <input type="checkbox" checked={wireframe} onChange={(event) => setWireframe(event.target.checked)} />
          Wireframe
        </label>
        <label style={{ display: "flex", gap: 8, alignItems: "center", minWidth: 220 }}>
          Lighting
          <input
            type="range"
            min="0"
            max="5"
            step="0.25"
            value={lightIntensity}
            onChange={(event) => setLightIntensity(Number(event.target.value))}
            aria-label="3D lighting intensity"
          />
        </label>
        <button type="button" className="btn" disabled={!assetUrl} onClick={() => setResetVersion((value) => value + 1)}>Reset camera</button>
      </div>
      <div ref={hostRef} style={{ height: 520, border: "1px solid var(--border)", borderRadius: 12, overflow: "hidden", background: "#07111f" }} />
      {!assetUrl && (
        <div style={{ marginTop: -532, height: 520, display: "grid", placeItems: "center", pointerEvents: "none", color: "var(--text-dim)", textAlign: "center", padding: 20 }}>
          <div>
            <strong style={{ color: "var(--text)" }}>Choose a model to begin</strong>
            <div style={{ marginTop: 6 }}>Select an uploaded asset above or enter an asset ID, then load it.</div>
          </div>
        </div>
      )}
      <small style={{ color: "var(--text-dim)" }}>{status}</small>
    </div>
  );
}

const TABS = [
  { id: "projects", label: "Projects" },
  { id: "imageGen", label: "AI Image Generator" },
  { id: "videoGen", label: "AI Video Generator" },
  { id: "visualization", label: "Tables & Charts" },
  { id: "3dData", label: "3D Data Charts" },
  { id: "threeD", label: "3D Viewer" },
  { id: "editor", label: "Multitrack Editor" },
  { id: "templates", label: "Templates & Brands" },
] as const;
type TabId = (typeof TABS)[number]["id"];

export function CreativeStudioView({ toast }: {
  toast: (msg: string, err?: boolean) => void;
}) {
  const [activeTab, setActiveTab] = useState<TabId>("projects");
  const [projects, setProjects] = useState<Project[]>([]);
  const [currentProject, setCurrentProject] = useState<ProjectDetail | null>(null);
  const [pxPerSecond, setPxPerSecond] = useState(40);
  const [loading, setLoading] = useState(false);

  useEffect(() => registerBackHandler(() => {
    if (activeTab === "projects") return false;
    setActiveTab("projects");
    return true;
  }, activeTab !== "projects"), [activeTab]);

  const loadProjects = useCallback(async () => {
    try {
      const res = await api<{ success: boolean; projects: Project[] }>("/api/creative/projects");
      if (res.success) setProjects(res.projects);
    } catch (err: unknown) {
      toast((err as Error).message || "Failed to load projects", true);
    }
  }, [toast]);

  useEffect(() => { loadProjects(); }, [loadProjects]);

  const openProject = useCallback(async (id: string) => {
    setLoading(true);
    try {
      const res = await api<{ success: boolean; project: ProjectDetail }>("/api/creative/projects/" + id);
      if (res.success) { setCurrentProject(res.project); setActiveTab("editor"); }
    } catch (err: unknown) {
      toast((err as Error).message || "Failed to open project", true);
    } finally {
      setLoading(false);
    }
  }, [toast]);

  return (
    <div style={{ width: "100%", minHeight: "100%", display: "flex", flexDirection: "column",
      background: "var(--bg)", color: "var(--text)" }}>
      <div className="creative-studio-header" style={{ display: "flex", alignItems: "center", justifyContent: "space-between",
        padding: "14px 20px", borderBottom: "1px solid var(--border)", background: "var(--bg-2)" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <span style={{ fontSize: 18, fontWeight: 700, color: "var(--accent)", letterSpacing: 1 }}>
            Jalora Creative Studio
          </span>
          <span style={{ fontSize: 11, padding: "2px 8px", borderRadius: 6,
            background: "rgba(8,127,255,0.15)", color: "var(--cyan)",
            border: "1px solid rgba(8,127,255,0.3)" }}>Pro Suite</span>
        </div>
        <div className="creative-studio-tabs" aria-label="Creative Studio sections" style={{ display: "flex", gap: 8 }}>
          {TABS.map((t) => (
            <button key={t.id} type="button" onClick={() => setActiveTab(t.id)}
              style={{ padding: "8px 14px", borderRadius: 8, fontSize: 13, fontWeight: 600,
                cursor: "pointer",
                background: activeTab === t.id ? "var(--accent)" : "var(--bg-3)",
                color: activeTab === t.id ? "#fff" : "var(--text-dim)",
                border: "1px solid var(--border)" }}>
              {t.label}
            </button>
          ))}
        </div>
      </div>

      <div className="creative-studio-body" style={{ flex: 1, padding: 20, overflow: "auto" }}>
        {loading && <div style={{ padding: 16, color: "var(--cyan)" }}>Loading…</div>}
        {activeTab === "projects" && (
          <ProjectsView projects={projects} onOpen={openProject} onUpdated={loadProjects} toast={toast} />
        )}
        {activeTab === "imageGen" && <ImageGenView toast={toast} />}
        {activeTab === "videoGen" && <VideoGenView toast={toast} />}
        {activeTab === "visualization" && <DataVisualizationView toast={toast} />}
        {activeTab === "3dData" && <DataVisualizationView toast={toast} initialChartType="3d_line" />}
        {activeTab === "threeD" && <ThreeDViewerView toast={toast} />}
        {activeTab === "editor" && currentProject && (
          <EditorView project={currentProject} setProject={setCurrentProject}
            pxPerSecond={pxPerSecond} setZoom={setPxPerSecond} toast={toast} />
        )}
        {activeTab === "editor" && !currentProject && (
          <div style={{ textAlign: "center", padding: 80, color: "var(--text-dim)" }}>
            <p style={{ fontSize: 18, marginBottom: 16 }}>No project open.</p>
            <button className="btn primary" onClick={() => setActiveTab("projects")}
              style={{ padding: "10px 20px" }}>Go to Projects</button>
          </div>
        )}
        {activeTab === "templates" && <TemplatesView toast={toast} />}
      </div>
    </div>
  );
}
