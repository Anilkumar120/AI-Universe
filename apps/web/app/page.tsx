"use client";

/* eslint @next/next/no-img-element: off -- generated assets are streamed through the authenticated same-origin proxy. */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import ThreeDVFXStudio from "./ThreeDVFXStudio";

type Mode = "auto" | "chat" | "code" | "image" | "video" | "cartoon" | "3d";
type GenerationMode = "text-to-image" | "image-to-image" | "text-to-video" | "image-to-video" | "text-and-image-to-video" | "text-to-image-and-video";
type PlatformPreset = "general" | "youtube" | "youtube-shorts" | "instagram-reels" | "instagram-post" | "facebook" | "all-screens";
type AspectRatio = "16:9" | "9:16" | "1:1" | "4:5" | "4:3";
type QualityPreset = "sd" | "hd" | "full-hd" | "hdr-style";
type ApiStatus = { configured?: boolean; reachable?: boolean; configured_model?: string; message?: string };
type UserSession = { id: string; email: string; name: string };
type Capabilities = { engine?: string; engine_mode?: string; cpu_enabled?: boolean; reachable?: boolean; providers?: { openai_images?: boolean; gemini_video?: boolean }; modes?: Record<string, { workflow_configured?: boolean; cpu_ready?: boolean; hosted_ready?: boolean; ready?: boolean }>; note?: string };
type GeneratedAsset = { media_type: string; filename: string; asset_path?: string; subfolder?: string; type?: string };
type Job = { id: string; kind: string; status: string; prompt: string; progress?: number; error?: string | null; queue_number?: number | null; engine?: string; result?: { assets?: GeneratedAsset[]; prompt_id?: string; engine?: string; note?: string } | null };
type Message = { id: string; conversation_id: string; role: "user" | "assistant"; content: string; mode: Mode; created_at: string; job_id?: string | null; status?: string | null; model?: string | null; reference_asset_id?: string | null; audio_asset_id?: string | null; job?: Job };
type Conversation = { id: string; title: string; created_at: string; updated_at: string; message_count?: number };
type SpeechRecognitionResultLike = ArrayLike<{ transcript: string }>;
type SpeechRecognitionEventLike = { resultIndex: number; results: ArrayLike<SpeechRecognitionResultLike> };
type SpeechRecognitionErrorLike = { error: string };
type BrowserSpeechRecognition = {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event: SpeechRecognitionErrorLike) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
};
type BrowserSpeechWindow = Window & {
  SpeechRecognition?: new () => BrowserSpeechRecognition;
  webkitSpeechRecognition?: new () => BrowserSpeechRecognition;
};

const LOCAL_DEV_AUTH_ENABLED =
  process.env.NODE_ENV === "development" && process.env.NEXT_PUBLIC_LOCAL_DEV_AUTH === "true";

const MODES: { id: Mode; label: string; glyph: string }[] = [
  { id: "auto", label: "Auto", glyph: "✦" }, { id: "chat", label: "Chat", glyph: "◌" },
  { id: "code", label: "Coding", glyph: "{ }" }, { id: "image", label: "Image", glyph: "▧" },
  { id: "video", label: "Video", glyph: "▷" }, { id: "cartoon", label: "Cartoon animation", glyph: "◈" }, { id: "3d", label: "3D + VFX", glyph: "✧" },
];

const VIDEO_STARTERS: { title: string; description: string; prompt: string; platform: PlatformPreset; aspectRatio: AspectRatio; duration: string }[] = [
  { title: "Funny short", description: "Vertical · 30 seconds", prompt: "Create a funny 30-second YouTube Shorts video: a curious cat tries to help with a simple everyday task, with playful visual moments and a cheerful ending.", platform: "youtube-shorts", aspectRatio: "9:16", duration: "30" },
  { title: "Teaching explainer", description: "YouTube · 60 seconds", prompt: "Create a clear 60-second educational video explaining how a rainbow forms, using simple visual examples and a friendly tone.", platform: "youtube", aspectRatio: "16:9", duration: "60" },
  { title: "Short story", description: "YouTube · 5 minutes", prompt: "Create a five-minute visual story about a small act of kindness that brightens a difficult day, with a hopeful ending.", platform: "youtube", aspectRatio: "16:9", duration: "300" },
];

function detectMode(text: string): Mode {
  const value = text.toLowerCase();
  const threeDIntent = /\b(3d|three[- ]dimensional|vfx|visual effects)\b/.test(value);
  if (threeDIntent) return "3d";
  const videoIntent = /\b(video|animation|animated|reel|movie|film|clip|shorts?|motion|animate)\b|create\s+(a\s+)?video|generate\s+(a\s+)?video|make\s+(a\s+)?video|video\s+(banao|bana|bnao|create|generate)|(?:video|animation)\s+(bana\s*do|bna\s*do|bana\s*dein)|animation\s+banao/.test(value);
  const imageIntent = /\b(image|picture|photo|illustration|thumbnail|poster|wallpaper|draw|painting|artwork|logo|banner|sticker|portrait|tasveer|chitra)\b|create\s+(an?\s+)?image|generate\s+(an?\s+)?image|make\s+(an?\s+)?(image|picture)|image\s+(of|banao|bana|bnao|create|generate)|photo\s+banao|tasveer\s+banao|chitra\s+banao/.test(value);
  const isCartoon = /\b(cartoon\s+(video|animation)|animated\s+cartoon|toon\s+animation)\b/.test(value);
  if (videoIntent && isCartoon) return "cartoon";
  if (videoIntent) return "video";
  if (imageIntent) return "image";
  if (/\b(code|coding|program|programming|debug|typescript|javascript|python|react|next\.js|html|css|sql|powershell|api|function|class|component)\b|write\s+(code|a\s+program)|build\s+(an?\s+)?(app|website)|fix\s+(this\s+)?(bug|error)|create\s+(an?\s+)?(app|website)/.test(value)) return "code";
  if (/^(what|why|how|when|where|who|which|explain|tell me|search|find|look up|define|translate|summari[sz]e|can you|could you|would you|do you|does|is there|i want to know|kya|kyun|kaise|kab|kahan|batao|samjhao|hello|helo|hlo|hi|hii+|hy|hey|he+y+|thanks|thank you|namaste|salam)\b|[?؟]/.test(value)) return "chat";
  return "image";
}

function modeWithoutReference(mode: GenerationMode): GenerationMode {
  if (mode === "image-to-image") return "text-to-image";
  if (mode === "image-to-video" || mode === "text-and-image-to-video") return "text-to-video";
  return mode;
}

async function readResponse<T>(response: Response): Promise<T> {
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = payload?.detail;
    const message = typeof detail === "string" ? detail : detail?.message || detail?.reason || JSON.stringify(detail || payload);
    throw new Error(message || `Request failed (${response.status})`);
  }
  return payload as T;
}

function assetUrl(jobId: string, index: number, download = false) {
  return `/api/backend/jobs/${encodeURIComponent(jobId)}/assets/${index}${download ? "?download=true" : ""}`;
}

function assetKind(asset: GeneratedAsset): "image" | "video" | "audio" | "file" {
  const name = asset.filename.toLowerCase();
  if (["images", "gifs"].includes(asset.media_type) || /\.(png|jpe?g|webp|gif|avif)$/.test(name)) return "image";
  if (["videos"].includes(asset.media_type) || /\.(mp4|webm|mov|m4v)$/.test(name)) return "video";
  if (["audio"].includes(asset.media_type) || /\.(mp3|wav|m4a|flac|ogg)$/.test(name)) return "audio";
  return "file";
}

function formatDate(value: string) {
  try { return new Date(value).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }); }
  catch { return ""; }
}

function InlineText({ text }: { text: string }) {
  const parts = text.split(/(`[^`]+`|\*\*[^*]+\*\*)/g);
  return <>{parts.map((part, index) => {
    if (part.startsWith("`") && part.endsWith("`")) return <code className="inlineCode" key={index}>{part.slice(1, -1)}</code>;
    if (part.startsWith("**") && part.endsWith("**")) return <strong key={index}>{part.slice(2, -2)}</strong>;
    return <span key={index}>{part}</span>;
  })}</>;
}

function CodeBlock({ language, code }: { language: string; code: string }) {
  const [copied, setCopied] = useState(false);
  async function copy() {
    try { await navigator.clipboard.writeText(code); setCopied(true); window.setTimeout(() => setCopied(false), 1400); }
    catch { setCopied(false); }
  }
  return <div className="codeBlock"><div className="codeHead"><span>{language || "code"}</span><button type="button" onClick={copy}>{copied ? "Copied" : "Copy code"}</button></div><pre><code>{code}</code></pre></div>;
}

function RichContent({ content }: { content: string }) {
  const blocks: ReactNode[] = [];
  const expression = /```([^\n`]*)\n([\s\S]*?)```/g;
  let last = 0; let match: RegExpExecArray | null; let key = 0;
  while ((match = expression.exec(content)) !== null) {
    const before = content.slice(last, match.index).trim();
    if (before) blocks.push(<div className="richParagraph" key={`p-${key++}`}>{before.split("\n").map((line, i) => <span key={i}>{i > 0 && <br/>}<InlineText text={line}/></span>)}</div>);
    blocks.push(<CodeBlock key={`c-${key++}`} language={match[1].trim()} code={match[2].replace(/\n$/, "")}/>);
    last = expression.lastIndex;
  }
  const after = content.slice(last).trim();
  if (after) blocks.push(<div className="richParagraph" key={`p-${key++}`}>{after.split("\n").map((line, i) => <span key={i}>{i > 0 && <br/>}<InlineText text={line}/></span>)}</div>);
  return <div className="richContent">{blocks.length ? blocks : <div className="richParagraph"><InlineText text={content}/></div>}</div>;
}

function MediaJob({ job, onRefresh }: { job: Job; onRefresh: () => void }) {
  const status = job.status.toLowerCase();
  const assets = job.result?.assets || [];
  const engineName = job.engine || job.result?.engine || "Media engine";
  const cpuPreview = engineName.toLowerCase().includes("cpu");
  const active = ["queued", "submitted", "running", "preparing"].includes(status);
  const statusText: Record<string, string> = {
    preparing: "Preparing generation", queued: "Waiting for renderer", submitted: "Submitted to renderer",
    running: "Creating your media", completed: "Creation complete", failed: "Generation failed",
    needs_configuration: "Engine setup required",
  };
  return <div className="mediaJob">
    <div className="mediaJobHead"><div className="mediaJobIcon">{job.kind === "video" ? "▷" : "▧"}</div><div className="mediaJobTitles"><b>{cpuPreview ? (job.kind === "video" ? "Procedural 2.5D video preview" : "Procedural image preview") : job.kind === "video" ? "AI video generation" : job.kind === "cartoon" ? "Cartoon animation" : "AI image generation"}</b><small>{statusText[status] || status.replaceAll("_", " ")}</small></div><span className={`jobPill ${status}`}>{status.replaceAll("_", " ")}</span></div>
    {active && <div className="progressTrack"><span style={{ width: `${Math.max(4, Math.min(100, job.progress || (status === "queued" ? 7 : 22)))}%` }}/></div>}
    {status === "queued" && <p className="jobHint">Your prompt is queued for {engineName}. The preview will appear here when generation finishes.</p>}
    {status === "running" && <p className="jobHint">Your media is being generated on {engineName}. This message will update automatically.</p>}
    {(status === "failed" || status === "needs_configuration") && <p className="jobFailure">{job.error || "The generation workflow could not complete."}</p>}
    {status === "completed" && assets.length === 0 && <p className="jobFailure">The renderer reported completion but did not return an output file. Check its output configuration.</p>}
    {cpuPreview && <div className="engineNotice"><b>CPU preview, not full AI animation</b><span>CPU mode draws a procedural still and moves the camera/overlays. Configure Gemini video and OpenAI image providers on the backend for generative media.</span></div>}
    {assets.map((asset, index) => {
      const kind = assetKind(asset); const preview = assetUrl(job.id, index); const download = assetUrl(job.id, index, true);
      return <div className="mediaOutput" key={`${asset.filename}-${index}`}>
        {kind === "image" && <a href={preview} target="_blank" rel="noreferrer" className="imagePreviewLink"><img src={preview} alt={`Generated image ${asset.filename}`} className="imagePreview"/></a>}
        {kind === "video" && <video className="videoPreview" controls playsInline preload="metadata"><source src={preview}/></video>}
        {kind === "audio" && <audio controls className="audioPreview"><source src={preview}/></audio>}
        <div className="assetToolbar"><span title={asset.filename}>{asset.filename}</span><a href={download} download={asset.filename}>↓ Download {kind}</a>{kind === "image" && <a href={preview} target="_blank" rel="noreferrer">Open full size ↗</a>}</div>
      </div>;
    })}
    {job.result?.note && <p className="jobHint">{job.result.note}</p>}
    <div className="mediaJobFoot"><small>{engineName} · Job {job.id.slice(0, 8)} · {job.progress ?? (status === "completed" ? 100 : 0)}%</small><button type="button" onClick={onRefresh}>Check now</button></div>
  </div>;
}

function SavedUploadMedia({ uploadId }: { uploadId: string }) {
  const src = `/api/backend/uploads/${encodeURIComponent(uploadId)}`;
  return <div className="mediaOutput">
    <video className="videoPreview" controls playsInline preload="metadata"><source src={src}/></video>
    <div className="assetToolbar"><span>{uploadId}</span><a href={`${src}?download=true`} download={uploadId}>↓ Download video</a></div>
  </div>;
}

function MessageView({ message, onRefreshJob, scenePrompt, referenceImageUrl, onSaveThreeD, durationSeconds, fps, aspectRatio, quality }: { message: Message; onRefreshJob: (messageId: string) => void; scenePrompt: string; referenceImageUrl?: string; onSaveThreeD: (uploadId: string) => Promise<void> | void; durationSeconds: number; fps: number; aspectRatio: AspectRatio; quality: QualityPreset }) {
  const isUser = message.role === "user";
  const saved3dUpload = !isUser && message.mode === "3d" ? message.content.match(/\[MEDIA_UPLOAD:([a-f0-9]{32}\.webm)\]/)?.[1] : undefined;
  const displayContent = saved3dUpload ? message.content.replace(/\n?\[MEDIA_UPLOAD:[a-f0-9]{32}\.webm\]/, "").trim() : message.content;
  return <article className={`messageRow ${isUser ? "userRow" : "assistantRow"}`}>
    <div className={`avatar ${isUser ? "userAvatar" : "assistantAvatar"}`}>{isUser ? "A" : "✦"}</div>
    <div className="messageBody"><div className="messageMeta"><b>{isUser ? "You" : "AI Universe"}</b>{!isUser && message.model && <span>{message.model}</span>}{message.mode === "code" && <span className="codeModeLabel">CODING</span>}<time>{formatDate(message.created_at)}</time></div>
      {displayContent && <RichContent content={displayContent}/>}
      {isUser && message.reference_asset_id && <div className="referenceAttachment"><img src={`/api/backend/uploads/${encodeURIComponent(message.reference_asset_id)}`} alt="Uploaded reference"/><span>Attached reference image</span></div>}
      {isUser && message.audio_asset_id && <div className="referenceAttachment"><span>Attached soundtrack</span><audio controls className="audioPreview"><source src={`/api/backend/uploads/${encodeURIComponent(message.audio_asset_id)}`}/></audio></div>}
      {message.mode === "3d" && !isUser && (saved3dUpload ? <SavedUploadMedia uploadId={saved3dUpload}/> : <ThreeDVFXStudio prompt={scenePrompt} referenceImageUrl={referenceImageUrl} onSaved={onSaveThreeD} durationSeconds={durationSeconds} fps={fps} aspectRatio={aspectRatio} quality={quality}/>)}
      {message.job && <MediaJob job={message.job} onRefresh={() => onRefreshJob(message.id)}/>}
    </div>
  </article>;
}
export default function Home() {
  const [user, setUser] = useState<UserSession | null>(null);
  const [authChecking, setAuthChecking] = useState(true);
  const [authError, setAuthError] = useState("");
  const [prompt, setPrompt] = useState("");
  const [referenceFile, setReferenceFile] = useState<File | null>(null);
  const [audioFile, setAudioFile] = useState<File | null>(null);
  const [mode, setMode] = useState<Mode>("auto");
  const [generationMode, setGenerationMode] = useState<GenerationMode>("text-to-image");
  const [platform, setPlatform] = useState<PlatformPreset>("youtube");
  const [aspectRatio, setAspectRatio] = useState<AspectRatio>("16:9");
  const [quality, setQuality] = useState<QualityPreset>("sd");
  const [durationSeconds, setDurationSeconds] = useState("5");
  const [fps, setFps] = useState("8");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null);
  const [agentStatus, setAgentStatus] = useState<ApiStatus | null>(null);
  const [capabilities, setCapabilities] = useState<Capabilities | null>(null);
  const [historyOpen, setHistoryOpen] = useState(false);
  const bottomRef = useRef<HTMLDivElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const audioInputRef = useRef<HTMLInputElement | null>(null);
  const speechRecognitionRef = useRef<BrowserSpeechRecognition | null>(null);
  const [isListening, setIsListening] = useState(false);
  const qualityChosenByUser = useRef(false);
  const referencePreviewUrl = useMemo(() => referenceFile ? URL.createObjectURL(referenceFile) : "", [referenceFile]);
  const audioPreviewUrl = useMemo(() => audioFile ? URL.createObjectURL(audioFile) : "", [audioFile]);
  useEffect(() => () => { if (referencePreviewUrl) URL.revokeObjectURL(referencePreviewUrl); }, [referencePreviewUrl]);
  useEffect(() => () => { if (audioPreviewUrl) URL.revokeObjectURL(audioPreviewUrl); }, [audioPreviewUrl]);
  useEffect(() => () => {
    const recognition = speechRecognitionRef.current;
    if (recognition) {
      recognition.onresult = null;
      recognition.onerror = null;
      recognition.onend = null;
      recognition.abort();
    }
  }, []);

  useEffect(() => {
    let active = true;
    const authFailure = new URLSearchParams(window.location.search).get("authError");
    if (authFailure) {
      const message = authFailure === "google-not-configured"
        ? "Add GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET to the ai-universe Vercel project to enable Google sign-in."
        : authFailure === "auth-not-configured"
          ? "Authentication signing secrets are missing. Check AUTH_SESSION_SECRET and AUTH_SHARED_SECRET."
          : "Google sign-in could not be completed. Please try again.";
      setAuthError(message);
      window.history.replaceState({}, "", window.location.pathname);
    }
    void fetch("/api/auth/me", { cache: "no-store" })
      .then(async (response) => {
        if (!response.ok) return null;
        const payload = await response.json() as { user?: UserSession | null };
        return payload.user || null;
      })
      .then((session) => { if (active) setUser(session); })
      .catch(() => { if (active) setAuthError("Could not verify your sign-in. Please refresh and try again."); })
      .finally(() => { if (active) setAuthChecking(false); });
    return () => { active = false; };
  }, []);

  const api = useCallback(async <T,>(path: string, init?: RequestInit) => readResponse<T>(await fetch(`/api/backend/${path}`, { cache: "no-store", ...init })), []);
  const refreshStatus = useCallback(async () => {
    const [agent, generation] = await Promise.allSettled([api<ApiStatus>("agent/status"), api<Capabilities>("generation/capabilities")]);
    if (agent.status === "fulfilled") setAgentStatus(agent.value);
    if (generation.status === "fulfilled") setCapabilities(generation.value);
  }, [api]);

  const loadConversation = useCallback(async (id: string) => {
    const data = await api<{ conversation: Conversation; messages: Message[] }>(`conversations/${encodeURIComponent(id)}`);
    const hydrated = await Promise.all(data.messages.map(async (message) => {
      if (!message.job_id) return message;
      try { const job = await api<Job>(`jobs/${encodeURIComponent(message.job_id)}`); return { ...message, status: job.status, job }; }
      catch { return message; }
    }));
    setActiveConversationId(id); setMessages(hydrated); setError(""); setHistoryOpen(false);
  }, [api]);

  const refreshConversations = useCallback(async () => {
    const data = await api<{ items: Conversation[] }>("conversations");
    setConversations(data.items || []);
  }, [api]);

  useEffect(() => {
    if (!user) return;
    void refreshStatus();
    void (async () => {
      try {
        const data = await api<{ items: Conversation[] }>("conversations");
        setConversations(data.items || []);
        if (data.items?.length) {
          await loadConversation(data.items[0].id);
        } else {
          // Preserve generation jobs created by the previous single-job dashboard.
          try {
            const oldJobs = await api<{ items: Job[] }>("jobs");
            if (oldJobs.items?.length) {
              const previous = await api<Conversation>("conversations", {
                method: "POST", headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ title: "Previous generations" }),
              });
              for (const oldJob of [...oldJobs.items].reverse()) {
                await api(`conversations/${encodeURIComponent(previous.id)}/messages`, {
                  method: "POST", headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({ role: "user", content: oldJob.prompt, mode: oldJob.kind }),
                });
                await api(`conversations/${encodeURIComponent(previous.id)}/messages`, {
                  method: "POST", headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({ role: "assistant", content: "Previous generation request restored from job history.", mode: oldJob.kind, job_id: oldJob.id, status: oldJob.status }),
                });
              }
              setConversations([previous]);
              await loadConversation(previous.id);
            }
          } catch { /* Older job history is optional; the new chat screen can still be used. */ }
        }
      } catch (e) {
        const message = e instanceof Error ? e.message : "Could not load chat history.";
        if (!message.startsWith("AI backend is not connected.")) setError(message);
      }
    })();
  }, [api, loadConversation, refreshStatus, user]);

  useEffect(() => {
    if (!qualityChosenByUser.current && (capabilities?.providers?.openai_images || capabilities?.providers?.gemini_video)) {
      setQuality("hd");
    }
  }, [capabilities?.providers?.gemini_video, capabilities?.providers?.openai_images]);

  useEffect(() => { bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [messages, busy]);

  const activeJobs = useMemo(() => messages.filter((message) => message.job_id && message.job && ["queued", "submitted", "running", "preparing"].includes(message.job.status)).map((message) => `${message.id}:${message.job_id}`).join(","), [messages]);
  useEffect(() => {
    if (!activeJobs) return;
    const timer = window.setInterval(async () => {
      for (const entry of activeJobs.split(",")) {
        const separator = entry.indexOf(":"); const messageId = entry.slice(0, separator); const jobId = entry.slice(separator + 1);
        if (!messageId || !jobId) continue;
        try {
          const updated = await api<Job>(`jobs/${encodeURIComponent(jobId)}`);
          setMessages((current) => current.map((message) => message.id === messageId ? { ...message, status: updated.status, job: updated } : message));
          if (["completed", "failed", "needs_configuration"].includes(updated.status) && activeConversationId) {
            await api(`conversations/${encodeURIComponent(activeConversationId)}/messages/${encodeURIComponent(messageId)}`, {
              method: "PATCH", headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ status: updated.status, content: updated.status === "completed" ? "Your creation is ready." : updated.error || "Generation ended." }),
            });
          }
        } catch { /* Preserve the last job status; manual refresh remains available. */ }
      }
    }, 4000);
    return () => window.clearInterval(timer);
  }, [activeJobs, activeConversationId, api]);

  function startNewChat() {
    setActiveConversationId(null); setMessages([]); setPrompt(""); setError(""); setReferenceFile(null); setAudioFile(null); setMode("auto"); setGenerationMode("text-to-image"); setHistoryOpen(false);
    if (fileInputRef.current) fileInputRef.current.value = "";
    if (audioInputRef.current) audioInputRef.current.value = "";
  }

  async function createOrGetConversation(title: string) {
    if (activeConversationId) return activeConversationId;
    const conversation = await api<Conversation>("conversations", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ title: title.slice(0, 70) || "New chat" }) });
    setActiveConversationId(conversation.id); setConversations((current) => [conversation, ...current]);
    return conversation.id;
  }

  async function saveMessage(conversationId: string, data: { role: "user" | "assistant"; content: string; mode: Mode; job_id?: string; status?: string; model?: string; reference_asset_id?: string; audio_asset_id?: string }) {
    return api<Message>(`conversations/${encodeURIComponent(conversationId)}/messages`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
  }

  async function refreshJob(messageId: string) {
    const message = messages.find((item) => item.id === messageId);
    if (!message?.job_id) return;
    try { const job = await api<Job>(`jobs/${encodeURIComponent(message.job_id)}`); setMessages((current) => current.map((item) => item.id === messageId ? { ...item, status: job.status, job } : item)); }
    catch (e) { setError(e instanceof Error ? e.message : "Could not refresh this creation."); }
  }

  function toggleSpeechInput() {
    if (speechRecognitionRef.current) {
      speechRecognitionRef.current.stop();
      return;
    }
    const SpeechRecognition = (window as BrowserSpeechWindow).SpeechRecognition
      || (window as BrowserSpeechWindow).webkitSpeechRecognition;
    if (!SpeechRecognition) {
      setError("Voice input is not supported in this browser. Try a current version of Chrome or Edge.");
      return;
    }

    const recognition = new SpeechRecognition();
    const browserLanguage = navigator.language.toLowerCase();
    recognition.lang = browserLanguage.startsWith("hi") ? "hi-IN" : browserLanguage.startsWith("ur") ? "ur-PK" : "en-IN";
    recognition.interimResults = false;
    recognition.continuous = true;
    recognition.onresult = (event) => {
      const transcript = Array.from(event.results)
        .slice(event.resultIndex)
        .map((result) => result[0]?.transcript || "")
        .join(" ")
        .trim();
      if (transcript) {
        setPrompt((current) => `${current.trimEnd()}${current.trim() ? " " : ""}${transcript}`);
      }
    };
    recognition.onerror = (event) => {
      speechRecognitionRef.current = null;
      setIsListening(false);
      setError(event.error === "not-allowed"
        ? "Microphone permission was denied. Allow microphone access in your browser and try again."
        : `Voice input stopped: ${event.error}.`);
    };
    recognition.onend = () => {
      speechRecognitionRef.current = null;
      setIsListening(false);
    };
    speechRecognitionRef.current = recognition;
    setError("");
    setIsListening(true);
    try {
      recognition.start();
    } catch (error) {
      speechRecognitionRef.current = null;
      setIsListening(false);
      setError(error instanceof Error ? `Could not start voice input: ${error.message}` : "Could not start voice input.");
    }
  }

  async function send(event?: FormEvent) {
    event?.preventDefault();
    const cleanPrompt = prompt.trim();
    if (!cleanPrompt || busy) return;
    speechRecognitionRef.current?.stop();
    const detected = mode === "auto" ? detectMode(cleanPrompt) : mode;
    const target: Mode = mode === "auto" && referenceFile && detected === "chat" ? "image" : detected;
    if ((target === "chat" || target === "code") && !agentReady) {
      setError(agentStatus?.message || "The language model is not ready. Check the API deployment configuration.");
      return;
    }
    const requestedGenerationMode: GenerationMode = mode === "auto"
      ? (target === "image" ? (referenceFile ? "image-to-image" : "text-to-image")
        : target === "video" || target === "cartoon" ? (referenceFile ? "image-to-video" : "text-to-video") : generationMode)
      : generationMode;
    const activeGenerationMode = referenceFile ? requestedGenerationMode : modeWithoutReference(requestedGenerationMode);
    const isVideoRequest = ["text-to-video", "image-to-video", "text-and-image-to-video", "text-to-image-and-video"].includes(activeGenerationMode);
    const requestKind: Mode = isVideoRequest ? "video" : "image";
    const needsReference = !!referenceFile && ["image-to-image", "image-to-video", "text-and-image-to-video"].includes(activeGenerationMode);
    if (audioFile && (!isVideoRequest || target === "3d")) {
      setError("Audio soundtrack muxing is supported in MP4 Video modes. Browser 3D export currently saves WebM without an audio track.");
      return;
    }
    if (referenceFile && (target === "chat" || target === "code")) {
      setError("A text-only Qwen model cannot inspect an image. Select an image/video mode to use this reference image.");
      return;
    }
    if (isVideoRequest && capabilities?.providers?.gemini_video && Number(durationSeconds) > 15) {
      const clipCount = Math.ceil(Number(durationSeconds) / 15);
      const imageCall = activeGenerationMode === "text-to-image-and-video" ? "This also creates one OpenAI image. " : "";
      const confirmed = window.confirm(
        `${imageCall}This ${durationSeconds}-second video will create ${clipCount} separate Google AI video clips and stitch them. Provider usage charges apply to every generated clip; scene continuity is not guaranteed. Continue?`,
      );
      if (!confirmed) return;
    }
    setBusy(true); setError(""); setPrompt("");
    try {
      let inputAssetId: string | undefined;
      let audioAssetId: string | undefined;
      if (referenceFile && (needsReference || target === "3d")) {
        const form = new FormData();
        form.append("file", referenceFile);
        const uploaded = await api<{ id: string }>("uploads", { method: "POST", body: form });
        inputAssetId = uploaded.id;
      }
      if (audioFile) {
        const audioForm = new FormData();
        audioForm.append("file", audioFile);
        const uploadedAudio = await api<{ id: string }>("uploads", { method: "POST", body: audioForm });
        audioAssetId = uploadedAudio.id;
      }
      const conversationId = await createOrGetConversation(cleanPrompt);
      const previousHistory = messages.slice(-10).filter((item) => item.role === "user" || item.role === "assistant").map(({ role, content }) => ({ role, content }));
      const effectiveTarget: Mode = target === "3d" ? "3d" : (target === "image" || target === "video" || target === "cartoon") ? requestKind : target;
      const userMessage = await saveMessage(conversationId, { role: "user", content: cleanPrompt, mode: effectiveTarget, reference_asset_id: inputAssetId, audio_asset_id: audioAssetId });
      setMessages((current) => [...current, userMessage]);
      if (target === "3d") {
        const assistantMessage = await saveMessage(conversationId, { role: "assistant", content: inputAssetId ? "Reference image attached. The browser 3D scene will use it as a visible reference texture; it is not neural image-to-3D conversion." : "Your prompt-directed browser 3D VFX scene is ready. Review and render the preview below.", mode: "3d" });
        setMessages((current) => [...current, assistantMessage]);
      } else if (["image", "video", "cartoon"].includes(target) || (mode !== "auto" && ["image", "video"].includes(mode))) {
        const dims: Record<AspectRatio, [number, number]> = {
          "16:9": [854, 480], "9:16": [480, 854], "1:1": [768, 768], "4:5": [640, 800], "4:3": [800, 600],
        };
        const [baseWidth, baseHeight] = dims[aspectRatio];
        const scale = quality === "hd" ? 1.5 : quality === "full-hd" ? 2.25 : quality === "hdr-style" ? 1.5 : 1;
        const created = await api<Job>("jobs", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            kind: requestKind, prompt: cleanPrompt, width: Math.min(1920, Math.round(baseWidth * scale)),
            height: Math.min(1920, Math.round(baseHeight * scale)), input_asset_id: needsReference ? inputAssetId : undefined,
            audio_asset_id: audioAssetId, generation_mode: activeGenerationMode, platform, aspect_ratio: aspectRatio,
            quality, duration_seconds: Number(durationSeconds), fps: Number(fps), output_format: "mp4",
          }),
        });
        const mediaLabel = isVideoRequest ? "Video" : "Image";
        const description = created.status === "needs_configuration" ? (created.error || "The generation engine needs configuration.")
          : `${mediaLabel} job queued on ${created.engine || "the selected renderer"}. Mode: ${activeGenerationMode}; format: ${isVideoRequest ? "MP4" : "PNG"}; ${aspectRatio}; ${quality}; ${isVideoRequest ? `${durationSeconds}s at ${fps} FPS` : "still image"}${audioAssetId ? "; uploaded soundtrack attached" : ""}.`;
        const assistantMessage = await saveMessage(conversationId, { role: "assistant", content: description, mode: effectiveTarget, job_id: created.id, status: created.status });
        setMessages((current) => [...current, { ...assistantMessage, job: created }]);
      } else {
        const data = await api<{ reply: string; model?: string }>("agent/chat", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ message: cleanPrompt, mode: target === "code" ? "code" : "chat", history: previousHistory }) });
        const assistantMessage = await saveMessage(conversationId, { role: "assistant", content: data.reply, mode: target, model: data.model });
        setMessages((current) => [...current, assistantMessage]);
      }
      await refreshConversations(); setReferenceFile(null); setAudioFile(null);
      setGenerationMode(isVideoRequest ? "text-to-video" : "text-to-image");
      if (fileInputRef.current) fileInputRef.current.value = "";
      if (audioInputRef.current) audioInputRef.current.value = "";
    } catch (e) { setError(e instanceof Error ? e.message : "Could not complete your request."); }
    finally { setBusy(false); }
  }

  async function saveThreeDVideo(conversationId: string, messageId: string, uploadId: string) {
    const content = `Your 3D VFX video is ready. Preview it here or download the WebM file.\n\n[MEDIA_UPLOAD:${uploadId}]`;
    const updated = await api<Message>(`conversations/${encodeURIComponent(conversationId)}/messages/${encodeURIComponent(messageId)}`, {
      method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ content, status: "completed" }),
    });
    setMessages((current) => current.map((item) => item.id === messageId ? { ...item, ...updated } : item));
  }

  async function deleteConversation(id: string) {
    if (!window.confirm("Delete this conversation and its chat history? Generated media files remain on your server.")) return;
    try {
      await api(`conversations/${encodeURIComponent(id)}`, { method: "DELETE" });
      setConversations((current) => current.filter((item) => item.id !== id));
      if (activeConversationId === id) startNewChat();
    } catch (e) { setError(e instanceof Error ? e.message : "Could not delete conversation."); }
  }

  const agentReady = agentStatus?.configured === true && agentStatus.reachable === true;
  const detectedPromptMode = mode === "auto" ? detectMode(prompt) : mode;
  const requiresLanguageModel = mode === "chat" || mode === "code"
    || (mode === "auto" && !referenceFile && (detectedPromptMode === "chat" || detectedPromptMode === "code"));
  const agentCanSend = !!agentStatus && (!requiresLanguageModel || agentReady);
  const rendererReady = !!capabilities?.reachable;
  const mediaStatusLabel = !agentStatus ? "Backend not connected" : capabilities?.engine_mode === "cpu" ? "Procedural preview only" : rendererReady ? "Media engine ready" : "AI media setup needed";
  const mediaStatusReady = rendererReady && capabilities?.engine_mode !== "cpu";
  const mediaStatusDetail = !agentStatus
    ? LOCAL_DEV_AUTH_ENABLED
      ? "Start the local FastAPI service with scripts\\start-local.ps1."
      : "Chat, history and media need a public FastAPI backend configured with AGENT_API_URL in Vercel."
    : capabilities?.engine_mode === "cpu"
    ? "CPU output is a low-fidelity motion preview."
    : capabilities?.providers?.openai_images || capabilities?.providers?.gemini_video
      ? "Hosted AI media is connected."
      : "Set backend provider keys for AI image/video.";
  const placeholder = !agentStatus
    ? LOCAL_DEV_AUTH_ENABLED
      ? "Local backend not connected. Start it with scripts\\start-local.ps1."
      : "Backend not connected. Connect AGENT_API_URL in Vercel to send prompts."
    : requiresLanguageModel && !agentReady
      ? agentStatus.message || "The language model is not ready. Check the API deployment configuration."
    : mode === "code" ? "Ask me to build a website, debug code, write a Python script..." : mode === "image" ? "Describe the image you want to create or edit..." : mode === "video" ? "Describe the video, scene and motion..." : mode === "3d" ? "Describe a 3D scene, character, camera move and VFX..." : "Describe an image or video to create, or ask a question...";

  function chooseVideoStarter(starter: (typeof VIDEO_STARTERS)[number]) {
    setMode("video");
    setGenerationMode("text-to-video");
    setPlatform(starter.platform);
    setAspectRatio(starter.aspectRatio);
    setDurationSeconds(starter.duration);
    setPrompt(starter.prompt);
  }

  async function signOut() {
    try {
      const response = await fetch("/api/auth/logout", { method: "POST" });
      if (!response.ok) throw new Error("Sign-out request failed.");
      setUser(null);
      setMessages([]);
      setConversations([]);
      setActiveConversationId(null);
    } catch {
      setError("Could not sign out. Please try again.");
    }
  }

  async function signInLocally() {
    try {
      const { user: localUser } = await readResponse<{ user: UserSession }>(
        await fetch("/api/auth/local", { method: "POST" }),
      );
      setUser(localUser);
    } catch (e) {
      setAuthError(e instanceof Error ? e.message : "Could not start a local session.");
    }
  }

  if (authChecking) return <main className="authGate"><section className="authCard"><span className="brandIcon">✦</span><h1>AI Creator Studio</h1><p>Checking your account…</p></section></main>;
  if (!user) return <main className="authGate">
    <section className="authCard">
      <span className="brandIcon">✦</span>
      <span className="studioEyebrow">AI CREATOR STUDIO</span>
      <h1>Your ideas, your private workspace.</h1>
      <p>{LOCAL_DEV_AUTH_ENABLED
        ? "Local development session. Your conversations and model stay on this computer."
        : "Sign in with Google to keep your conversations and creations private to your account."}</p>
      {authError && <p className="authError">{authError}</p>}
      {LOCAL_DEV_AUTH_ENABLED
        ? <button className="googleSignIn" type="button" onClick={() => void signInLocally()}>Continue locally</button>
        : <a className="googleSignIn" href="/api/auth/google/start"><span aria-hidden="true">G</span> Continue with Google</a>}
    </section>
  </main>;

  return <main className="appShell">
    <aside className={`sidebar ${historyOpen ? "sidebarOpen" : ""}`}>
      <div className="sideBrand"><span className="brandIcon">✦</span><div><b>AI CREATOR STUDIO</b><small>CREATE · EDIT · CODE</small></div></div>
      <button className="newChatButton" onClick={startNewChat}>＋ New chat</button>
      <div className="historyLabel">YOUR HISTORY</div>
      <div className="historyList">
        {conversations.length === 0 && <p className="emptyHistory">Your conversations will appear here.</p>}
        {conversations.map((conversation) => <div className={`historyItem ${activeConversationId === conversation.id ? "selected" : ""}`} key={conversation.id}>
          <button className="historySelect" onClick={() => void loadConversation(conversation.id)} title={conversation.title}><span>◷</span><span>{conversation.title}</span></button>
          <button className="deleteHistory" onClick={() => void deleteConversation(conversation.id)} title="Delete conversation" aria-label={`Delete ${conversation.title}`}>×</button>
        </div>)}
      </div>
      <div className="sidebarBottom"><div className={agentReady ? "miniStatus" : "miniStatus offline"}><i/> {agentReady ? "Local AI online" : agentStatus ? "Model setup needed" : "Backend offline"}</div><div className={mediaStatusReady ? "miniStatus" : "miniStatus offline"}><i/> {mediaStatusLabel}</div><small>{mediaStatusDetail}</small></div>
    </aside>

    <section className="mainPanel">
      <header className="chatTopbar"><button className="mobileHistoryButton" onClick={() => setHistoryOpen((value) => !value)}>☰</button><div className="topTitle"><b>{activeConversationId ? conversations.find((item) => item.id === activeConversationId)?.title || "Conversation" : "Creator studio"}</b><small>Chat · Image · Video · 3D + VFX · Coding</small></div><div className="topbarRight"><span className={agentReady ? "onlineDot" : "offlineDot"}/><span>{agentStatus?.configured_model || (agentReady ? "Local AI" : "Model setup needed")}</span><span className="usageIndicator">Unlimited chat</span><span className="accountEmail">{user.email}</span><button className="signOutButton" type="button" onClick={() => void signOut()}>Sign out</button></div></header>

      <div className="conversationScroll">
        {messages.length === 0 ? <div className="welcome">
          <section className="welcomeHero">
            <div className="welcomeCopy">
              <span className="studioEyebrow">AI CREATOR STUDIO <i/></span>
              <h1>Turn a prompt into a whole scene.</h1>
              <p>Create original images or videos from your idea. Add a still image only when you want to edit or animate it.</p>
              <div className="welcomePills"><span>Image generation</span><span>AI video</span><span>Voice prompts</span></div>
            </div>
            <div className="welcomeVisual" aria-hidden="true">
              <div className="visualHalo"/>
              <div className="visualCard visualCardBack"><span>SCENE DESIGN</span><b>01</b></div>
              <div className="visualCard visualCardFront"><span className="visualSpark">✦</span><b>IDEA <i>→</i> IMAGE <i>→</i> MOTION</b><small>Make it yours</small></div>
            </div>
          </section>
          <div className="suggestionHeading"><b>Start creating</b><small>Choose a workspace—or describe what you want below.</small></div>
          <div className="suggestions">
            <button onClick={() => { setMode("image"); setGenerationMode("text-to-image"); setPrompt("Create a vibrant YouTube thumbnail with a clear subject, bold colors, cinematic lighting, and room for a short title."); }}>▧ <b>Create an image</b><small>Artwork, thumbnails and more</small></button>
            <button onClick={() => chooseVideoStarter(VIDEO_STARTERS[0])}>▷ <b>Create a video</b><small>Stories, Shorts and explainers</small></button>
            <button onClick={() => { setMode("code"); setPrompt("Build a responsive Next.js app with a clean dashboard."); }}>{"{ }"} <b>Write code</b><small>Build, debug and explain</small></button>
            <button onClick={() => { setMode("3d"); setPrompt("Create a stylized 3D scene with a dramatic camera move, glowing particles, atmospheric light beams, and cinematic VFX."); }}>✧ <b>3D + VFX</b><small>Build and record a scene</small></button>
          </div>
          <section className="starterSection"><div className="starterHeading"><b>Video starters</b><small>Pick an idea, then change the prompt, format or duration.</small></div><div className="videoStarters">{VIDEO_STARTERS.map((starter) => <button key={starter.title} type="button" className="videoStarter" onClick={() => chooseVideoStarter(starter)}><span className="starterIcon">▷</span><span><b>{starter.title}</b><small>{starter.description}</small></span><span className="starterArrow">↗</span></button>)}</div></section>
          <p className="studioDisclaimer">High-quality media generation needs OpenAI image and Gemini video providers configured on the backend. The optional CPU preview is procedural artwork and camera motion, not full character animation.</p>
        </div> : messages.map((message, index) => <MessageView key={message.id} message={message} scenePrompt={message.mode === "3d" && message.role === "assistant" ? (messages[index - 1]?.role === "user" ? messages[index - 1].content : message.content) : message.content} referenceImageUrl={message.mode === "3d" && message.role === "assistant" && messages[index - 1]?.reference_asset_id ? `/api/backend/uploads/${encodeURIComponent(messages[index - 1].reference_asset_id!)}` : undefined} onRefreshJob={refreshJob} onSaveThreeD={(uploadId) => saveThreeDVideo(message.conversation_id, message.id, uploadId)} durationSeconds={Number(durationSeconds)} fps={Number(fps)} aspectRatio={aspectRatio} quality={quality}/>)}
        {busy && <div className="typingRow"><div className="avatar assistantAvatar">✦</div><div><b>AI Universe</b><p><span/> <span/> <span/></p></div></div>}
        {error && <div className="inlineError"><b>Something went wrong</b><p>{error}</p><button onClick={() => setError("")}>Dismiss</button></div>}
        <div ref={bottomRef}/>
      </div>

      <div className="composerWrap">
        {agentStatus && !agentReady && <p className="rendererNote" role="status">Chat and coding are unavailable until a language model is configured. {agentStatus.message || "Check the API deployment configuration."}</p>}
        <form className="composer" onSubmit={send}>
          <div className="composerModes">{MODES.map((item) => <button key={item.id} type="button" className={mode === item.id ? "composerMode active" : "composerMode"} onClick={() => { setMode(item.id); if (item.id === "image") setGenerationMode("text-to-image"); if (item.id === "video" || item.id === "cartoon") setGenerationMode("text-to-video"); }}><span>{item.glyph}</span>{item.label}</button>)}</div>
          {(mode === "image" || mode === "video" || mode === "cartoon" || mode === "3d" || (mode === "auto" && (referenceFile || audioFile))) && <div className="mediaSettings">
            {mode !== "3d" && <label>Creation type<select value={generationMode} onChange={(event) => { const value = event.target.value as GenerationMode; setGenerationMode(value); setMode(["text-to-image", "image-to-image"].includes(value) ? "image" : "video"); }}>
              <option value="text-to-image">Text to Image</option><option value="image-to-image">Edit uploaded image (optional)</option>
              <option value="text-to-video">Text to Video</option><option value="image-to-video">Animate uploaded image (optional)</option>
              <option value="text-and-image-to-video">Text + Image to Video (optional image)</option>
              <option value="text-to-image-and-video">Text to Image + Video</option>
            </select></label>}
            <label>Platform<select value={platform} onChange={(event) => { const value = event.target.value as PlatformPreset; setPlatform(value); const ratios: Partial<Record<PlatformPreset, AspectRatio>> = {youtube: "16:9", "youtube-shorts": "9:16", "instagram-reels": "9:16", "instagram-post": "4:5", facebook: "1:1", "all-screens": "1:1"}; if (ratios[value]) setAspectRatio(ratios[value]!); }}>
              <option value="general">General / custom</option><option value="youtube">YouTube video</option><option value="youtube-shorts">YouTube Shorts</option><option value="instagram-reels">Instagram Reels</option><option value="instagram-post">Instagram Post</option><option value="facebook">Facebook</option><option value="all-screens">All-screen safe layout</option>
            </select></label>
            <label>Aspect ratio<select value={aspectRatio} onChange={(event) => setAspectRatio(event.target.value as AspectRatio)}><option>16:9</option><option>9:16</option><option>1:1</option><option>4:5</option><option>4:3</option></select></label>
            <label>Quality<select value={quality} onChange={(event) => { qualityChosenByUser.current = true; setQuality(event.target.value as QualityPreset); }}><option value="sd">{capabilities?.providers?.gemini_video ? "Standard · model 720p" : capabilities?.providers?.openai_images ? "Standard · AI image detail" : capabilities?.engine_mode === "cpu" ? "Standard · CPU preview" : "Standard"}</option><option value="hd">HD 720p</option><option value="full-hd">Full HD 1080p · higher usage</option><option value="hdr-style">HDR-style · SDR file</option></select></label>
            {(mode === "3d" || !["text-to-image", "image-to-image"].includes(generationMode)) && <>
              <label>Duration<select value={durationSeconds} onChange={(event) => setDurationSeconds(event.target.value)}>{mode === "3d" ? <><option value="5">5 seconds</option><option value="15">15 seconds</option><option value="30">30 seconds</option><option value="60">60 seconds</option></> : capabilities?.providers?.gemini_video ? <><option value="3">3 seconds</option><option value="5">5 seconds</option><option value="8">8 seconds</option><option value="10">10 seconds</option><option value="12">12 seconds</option><option value="15">15 seconds</option><option value="30">30 seconds · 2 AI clips</option><option value="60">1 minute · 4 AI clips</option><option value="300">5 minutes · 20 AI clips</option></> : <><option value="5">5 seconds</option><option value="15">15 seconds</option><option value="30">30 seconds</option><option value="60">60 seconds</option><option value="300">5 minutes</option><option value="600">10 minutes</option></>}</select></label>
              {(mode === "3d" || !capabilities?.providers?.gemini_video) && <label>Frame rate<select value={fps} onChange={(event) => setFps(event.target.value)}><option value="5">5 FPS · fastest</option><option value="8">8 FPS · recommended</option><option value="12">12 FPS</option><option value="24">24 FPS · slow</option></select></label>}
            </>}
          </div>}
          {referenceFile && referencePreviewUrl && <div className="composerReferencePreview"><img src={referencePreviewUrl} alt="Selected reference preview"/><div><b>{referenceFile.name}</b><small>Used only for this request when editing or animating an image. Previous chat attachments are not reused.</small></div><button type="button" onClick={() => { setReferenceFile(null); if (fileInputRef.current) fileInputRef.current.value = ""; }} aria-label="Remove reference image">×</button></div>}
          {audioFile && audioPreviewUrl && <div className="composerReferencePreview audioAttachment"><span className="audioBadge">♫</span><div><b>{audioFile.name}</b><small>Audio will be added as the MP4 soundtrack.</small><audio controls src={audioPreviewUrl} className="audioPreview"/></div><button type="button" onClick={() => { setAudioFile(null); if (audioInputRef.current) audioInputRef.current.value = ""; }} aria-label="Remove audio">×</button></div>}
          <textarea value={prompt} onChange={(event) => setPrompt(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); void send(); } }} placeholder={placeholder} rows={2} aria-label="Message AI Universe" disabled={!agentStatus}/>
          <div className="composerBottom"><div className="attachGroup"><label className="attachButton" htmlFor="reference-image" title="Attach an optional reference image">＋ <span>Image</span></label><input ref={fileInputRef} id="reference-image" type="file" accept="image/*,.png,.jpg,.jpeg,.jpe,.jfif,.webp,.bmp,.gif,.tif,.tiff,.ico,.avif,.heic,.heif" onChange={(event) => { const file = event.target.files?.[0] || null; if (file && file.size > 3.8 * 1024 * 1024) { setError("Images are limited to 3.8 MB through this deployment proxy. Supported: PNG, JPG/JPEG, WEBP, BMP, GIF, TIFF and ICO. HEIC/AVIF need optional server decoders."); event.target.value = ""; setReferenceFile(null); return; } setError(""); setReferenceFile(file); if (file && (mode === "auto" || mode === "chat")) { setMode("auto"); setGenerationMode("image-to-image"); } else if (file && mode === "image") setGenerationMode("image-to-image"); else if (file && (mode === "video" || mode === "cartoon")) setGenerationMode("image-to-video"); }}/><label className="attachButton" htmlFor="reference-audio" title="Attach an audio soundtrack">♫ <span>Audio</span></label><input ref={audioInputRef} id="reference-audio" type="file" accept="audio/mpeg,audio/wav,audio/mp4,audio/ogg,audio/flac,.mp3,.wav,.m4a,.ogg,.flac" onChange={(event) => { const file = event.target.files?.[0] || null; if (file && file.size > 3.8 * 1024 * 1024) { setError("Audio attachments are limited to 3.8 MB through this deployment proxy."); event.target.value = ""; setAudioFile(null); return; } setError(""); setAudioFile(file); if (file && mode === "auto") { setMode("video"); setGenerationMode("text-to-video"); } }}/><button type="button" className={`attachButton voiceButton ${isListening ? "listening" : ""}`} onClick={toggleSpeechInput} disabled={busy} aria-label={isListening ? "Stop voice input" : "Start voice input"} aria-pressed={isListening} title={isListening ? "Stop voice input" : "Speak your prompt"}>{isListening ? "■" : "🎙"} <span>{isListening ? "Listening" : "Mic"}</span></button>{referenceFile && <small className="selectedFile">{referenceFile.name}</small>}{audioFile && <small className="selectedFile">{audioFile.name}</small>}</div><button className="sendButton" type="submit" disabled={busy || !prompt.trim() || !agentCanSend} aria-label="Send message">{busy ? "…" : "↑"}</button></div>
        </form>
        {capabilities?.note && <p className="rendererNote">{capabilities.note}</p>}
        <p className="composerNote">Choose a platform and aspect ratio for your output. Standard video exports MP4; browser 3D exports WebM. Long HD renders can take a long time; HDR-style is an SDR color grade, not true 10-bit HDR.</p>
      </div>
    </section>
    {historyOpen && <button className="sidebarScrim" aria-label="Close history" onClick={() => setHistoryOpen(false)}/>}
  </main>;
}
