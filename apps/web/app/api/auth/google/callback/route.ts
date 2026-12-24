import { NextRequest, NextResponse } from "next/server";
import {
  appOrigin,
  createSessionToken,
  safeEqual,
  SESSION_COOKIE,
  SESSION_MAX_AGE_SECONDS,
  verifyGoogleIdentityToken,
} from "@/lib/auth";

const STATE_COOKIE = "ai_universe_oauth_state";
const NONCE_COOKIE = "ai_universe_oauth_nonce";

function failure(request: NextRequest, code: string) {
  const response = NextResponse.redirect(new URL(`/?authError=${encodeURIComponent(code)}`, appOrigin(request)));
  response.cookies.delete({ name: STATE_COOKIE, path: "/api/auth/google" });
  response.cookies.delete({ name: NONCE_COOKIE, path: "/api/auth/google" });
  return response;
}

export async function GET(request: NextRequest) {
  const code = request.nextUrl.searchParams.get("code");
  const returnedState = request.nextUrl.searchParams.get("state");
  const state = request.cookies.get(STATE_COOKIE)?.value;
  const nonce = request.cookies.get(NONCE_COOKIE)?.value;
  const clientId = process.env.GOOGLE_CLIENT_ID?.trim();
  const clientSecret = process.env.GOOGLE_CLIENT_SECRET?.trim();
  if (!clientId || !clientSecret) return failure(request, "google-not-configured");
  if (!process.env.AUTH_SESSION_SECRET?.trim()) return failure(request, "auth-not-configured");
  if (!code || !returnedState || !state || !nonce || !safeEqual(state, returnedState)) {
    return failure(request, "invalid-state");
  }

  const origin = appOrigin(request);
  const callbackUrl = new URL("/api/auth/google/callback", origin).toString();
  let tokenResponse: Response;
  try {
    tokenResponse = await fetch("https://oauth2.googleapis.com/token", {
      method: "POST",
      headers: { "content-type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({
        code,
        client_id: clientId,
        client_secret: clientSecret,
        redirect_uri: callbackUrl,
        grant_type: "authorization_code",
      }),
      signal: AbortSignal.timeout(10_000),
      cache: "no-store",
    });
  } catch {
    return failure(request, "provider-unavailable");
  }
  if (!tokenResponse.ok) return failure(request, "sign-in-failed");
  let tokenPayload: unknown;
  try {
    tokenPayload = await tokenResponse.json();
  } catch {
    return failure(request, "sign-in-failed");
  }
  if (
    typeof tokenPayload !== "object"
    || tokenPayload === null
    || !("id_token" in tokenPayload)
    || typeof tokenPayload.id_token !== "string"
  ) {
    return failure(request, "sign-in-failed");
  }

  try {
    const user = await verifyGoogleIdentityToken(tokenPayload.id_token, nonce);
    const sessionToken = await createSessionToken(user);
    const response = NextResponse.redirect(new URL("/", origin));
    response.cookies.set(SESSION_COOKIE, sessionToken, {
      httpOnly: true,
      secure: process.env.NODE_ENV === "production",
      sameSite: "lax",
      path: "/",
      maxAge: SESSION_MAX_AGE_SECONDS,
    });
    response.cookies.delete({ name: STATE_COOKIE, path: "/api/auth/google" });
    response.cookies.delete({ name: NONCE_COOKIE, path: "/api/auth/google" });
    return response;
  } catch {
    return failure(request, "sign-in-failed");
  }
}
