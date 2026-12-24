import { createHmac, randomBytes, timingSafeEqual } from "node:crypto";
import { createRemoteJWKSet, jwtVerify, SignJWT } from "jose";
import type { NextRequest } from "next/server";

export const SESSION_COOKIE = "ai_universe_session";
export const SESSION_ISSUER = "ai-universe";
export const SESSION_AUDIENCE = "ai-universe-web";
export const SESSION_MAX_AGE_SECONDS = 8 * 60 * 60;

const GOOGLE_KEYS = createRemoteJWKSet(new URL("https://www.googleapis.com/oauth2/v3/certs"));

export function appOrigin(request: NextRequest): string {
  return process.env.APP_URL?.trim().replace(/\/+$/, "") || request.nextUrl.origin;
}

export function newOAuthToken(): string {
  return randomBytes(32).toString("base64url");
}

export function safeEqual(left: string, right: string): boolean {
  const leftBuffer = Buffer.from(left);
  const rightBuffer = Buffer.from(right);
  return leftBuffer.length === rightBuffer.length && timingSafeEqual(leftBuffer, rightBuffer);
}

function sessionSecret(): Uint8Array {
  const secret = process.env.AUTH_SESSION_SECRET?.trim();
  if (!secret || Buffer.byteLength(secret) < 32) {
    throw new Error("AUTH_SESSION_SECRET must contain at least 32 bytes.");
  }
  return new TextEncoder().encode(secret);
}

export async function verifyGoogleIdentityToken(token: string, expectedNonce: string) {
  const clientId = process.env.GOOGLE_CLIENT_ID?.trim();
  if (!clientId) throw new Error("Google OAuth is not configured.");
  const { payload } = await jwtVerify(token, GOOGLE_KEYS, {
    issuer: ["https://accounts.google.com", "accounts.google.com"],
    audience: clientId,
    clockTolerance: 5,
  });
  if (
    typeof payload.sub !== "string"
    || typeof payload.email !== "string"
    || payload.email_verified !== true
    || typeof payload.nonce !== "string"
    || !safeEqual(payload.nonce, expectedNonce)
  ) {
    throw new Error("Google identity token is missing verified account claims.");
  }
  return {
    id: payload.sub,
    email: payload.email,
    name: typeof payload.name === "string" ? payload.name : "",
  };
}

export async function createSessionToken(user: { id: string; email: string; name: string }) {
  return new SignJWT({ email: user.email, name: user.name })
    .setProtectedHeader({ alg: "HS256" })
    .setSubject(user.id)
    .setIssuer(SESSION_ISSUER)
    .setAudience(SESSION_AUDIENCE)
    .setIssuedAt()
    .setExpirationTime(`${SESSION_MAX_AGE_SECONDS}s`)
    .sign(sessionSecret());
}

export async function sessionFromRequest(request: NextRequest) {
  const token = request.cookies.get(SESSION_COOKIE)?.value;
  if (!token) return null;
  try {
    const { payload } = await jwtVerify(token, sessionSecret(), {
      issuer: SESSION_ISSUER,
      audience: SESSION_AUDIENCE,
    });
    if (typeof payload.sub !== "string" || typeof payload.email !== "string") return null;
    return {
      id: payload.sub,
      email: payload.email,
      name: typeof payload.name === "string" ? payload.name : "",
    };
  } catch {
    return null;
  }
}

export function signProxyIdentity(userId: string, timestamp: string): string {
  const secret = process.env.AUTH_SHARED_SECRET?.trim();
  if (!secret) throw new Error("AUTH_SHARED_SECRET is not configured.");
  return createHmac("sha256", secret).update(`${userId}:${timestamp}`).digest("hex");
}
