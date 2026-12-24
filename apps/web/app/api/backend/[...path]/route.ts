import { NextRequest } from "next/server";
import { sessionFromRequest, signProxyIdentity } from "@/lib/auth";

/**
 * Same-origin proxy for the private FastAPI service.
 * The browser calls /api/backend/<backend-path>; this handler forwards it to
 * <AGENT_API_URL>/api/<backend-path> and keeps API credentials server-side.
 * It also streams generated image/video assets and forwards HTTP Range headers.
 */

type RouteContext = {
  params: Promise<{ path: string[] }>;
};

const MAX_REQUEST_BYTES = 4 * 1024 * 1024;
const FORWARDED_RESPONSE_HEADERS = [
  "content-type",
  "content-disposition",
  "content-length",
  "content-range",
  "accept-ranges",
  "cache-control",
  "etag",
  "last-modified",
  "retry-after",
] as const;

function jsonError(message: string, status: number): Response {
  return Response.json({ detail: message }, { status });
}

function getBackendBaseUrl(): string | null {
  const configured = process.env.AGENT_API_URL || process.env.NEXT_PUBLIC_API_BASE_URL;
  if (configured?.trim()) return configured.trim().replace(/\/+$/, "");
  if (process.env.NODE_ENV !== "production") return "http://127.0.0.1:8000";
  return null;
}

async function proxy(request: NextRequest, context: RouteContext): Promise<Response> {
  const baseUrl = getBackendBaseUrl();
  if (!baseUrl) {
    return jsonError(
      "AI backend is not connected. Configure a public FastAPI URL as AGENT_API_URL in Vercel.",
      503,
    );
  }

  let pathSegments: string[];
  try {
    const params = await context.params;
    pathSegments = params.path || [];
  } catch {
    return jsonError("Invalid backend route path.", 400);
  }

  if (pathSegments.length === 0) return jsonError("Backend route path is missing.", 400);

  // Encode individual path components so an ID cannot alter the upstream path.
  const backendPath = pathSegments.map((part) => encodeURIComponent(part)).join("/");
  const incomingUrl = new URL(request.url);
  const upstreamUrl = `${baseUrl}/api/${backendPath}${incomingUrl.search}`;
  const isPublicRead = request.method === "GET"
    && (backendPath === "agent/status" || backendPath === "generation/capabilities");

  const headers = new Headers();
  const contentType = request.headers.get("content-type");
  const accept = request.headers.get("accept");
  const range = request.headers.get("range");
  if (contentType) headers.set("content-type", contentType);
  if (accept) headers.set("accept", accept);
  if (range) headers.set("range", range);

  const apiToken = process.env.AGENT_API_TOKEN?.trim();
  if (apiToken) headers.set("authorization", `Bearer ${apiToken}`);
  if (!isPublicRead) {
    const user = await sessionFromRequest(request);
    if (!user) return jsonError("Sign in with Google to access your account.", 401);
    const timestamp = Math.floor(Date.now() / 1000).toString();
    try {
      headers.set("X-User-Id", user.id);
      headers.set("X-User-Timestamp", timestamp);
      headers.set("X-User-Signature", signProxyIdentity(user.id, timestamp));
    } catch {
      return jsonError("User authentication is not configured on the web service.", 503);
    }
  }

  let body: ArrayBuffer | undefined;
  if (request.method !== "GET" && request.method !== "HEAD") {
    const declaredLength = Number(request.headers.get("content-length") || 0);
    if (declaredLength > MAX_REQUEST_BYTES) {
      return jsonError("Request body exceeds the 4 MB Vercel proxy limit.", 413);
    }
    body = await request.arrayBuffer();
    if (body.byteLength > MAX_REQUEST_BYTES) {
      return jsonError("Request body exceeds the 4 MB Vercel proxy limit.", 413);
    }
  }

  let upstream: Response;
  try {
    upstream = await fetch(upstreamUrl, {
      method: request.method,
      headers,
      body,
      cache: "no-store",
      redirect: "manual",
    });
  } catch (error) {
    const reason = error instanceof Error ? error.message : "Unknown upstream connection error";
    return jsonError(`Could not reach the AI backend at ${baseUrl}: ${reason}`, 502);
  }

  const responseHeaders = new Headers();
  for (const headerName of FORWARDED_RESPONSE_HEADERS) {
    const value = upstream.headers.get(headerName);
    if (value) responseHeaders.set(headerName, value);
  }
  responseHeaders.set("cache-control", "no-store");

  // Preserve streaming for generated media; do not buffer image/video responses.
  return new Response(upstream.body, {
    status: upstream.status,
    statusText: upstream.statusText,
    headers: responseHeaders,
  });
}

export function GET(request: NextRequest, context: RouteContext) {
  return proxy(request, context);
}

export function POST(request: NextRequest, context: RouteContext) {
  return proxy(request, context);
}

export function PATCH(request: NextRequest, context: RouteContext) {
  return proxy(request, context);
}

export function DELETE(request: NextRequest, context: RouteContext) {
  return proxy(request, context);
}
