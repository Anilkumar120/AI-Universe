import { NextRequest, NextResponse } from "next/server";
import { appOrigin, newOAuthToken } from "@/lib/auth";

const STATE_COOKIE = "ai_universe_oauth_state";
const NONCE_COOKIE = "ai_universe_oauth_nonce";

export async function GET(request: NextRequest) {
  const clientId = process.env.GOOGLE_CLIENT_ID?.trim();
  const clientSecret = process.env.GOOGLE_CLIENT_SECRET?.trim();
  const sessionSecret = process.env.AUTH_SESSION_SECRET?.trim();
  const origin = appOrigin(request);
  if (!clientId || !clientSecret) {
    return NextResponse.redirect(new URL("/?authError=google-not-configured", origin));
  }
  if (
    !process.env.AUTH_SHARED_SECRET?.trim()
    || !sessionSecret
    || Buffer.byteLength(sessionSecret) < 32
  ) {
    return NextResponse.redirect(new URL("/?authError=auth-not-configured", origin));
  }

  const state = newOAuthToken();
  const nonce = newOAuthToken();
  const callbackUrl = new URL("/api/auth/google/callback", origin).toString();
  const googleUrl = new URL("https://accounts.google.com/o/oauth2/v2/auth");
  googleUrl.searchParams.set("client_id", clientId);
  googleUrl.searchParams.set("redirect_uri", callbackUrl);
  googleUrl.searchParams.set("response_type", "code");
  googleUrl.searchParams.set("scope", "openid email profile");
  googleUrl.searchParams.set("state", state);
  googleUrl.searchParams.set("nonce", nonce);

  const response = NextResponse.redirect(googleUrl);
  const options = {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax" as const,
    path: "/api/auth/google",
    maxAge: 600,
  };
  response.cookies.set(STATE_COOKIE, state, options);
  response.cookies.set(NONCE_COOKIE, nonce, options);
  return response;
}
