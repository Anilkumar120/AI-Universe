import { NextRequest, NextResponse } from "next/server";
import {
  createSessionToken,
  SESSION_COOKIE,
  SESSION_MAX_AGE_SECONDS,
} from "@/lib/auth";

export const runtime = "nodejs";

const LOCAL_USER = {
  id: "local-development-user",
  email: "local@localhost",
  name: "Local user",
};

export async function POST(request: NextRequest) {
  if (process.env.NODE_ENV !== "development" || process.env.LOCAL_DEV_AUTH !== "true") {
    return NextResponse.json({ detail: "Not found." }, { status: 404 });
  }
  if (request.headers.get("origin") !== request.nextUrl.origin) {
    return NextResponse.json({ detail: "Same-origin request required." }, { status: 403 });
  }

  const token = await createSessionToken(LOCAL_USER);
  const response = NextResponse.json({ user: LOCAL_USER });
  response.cookies.set(SESSION_COOKIE, token, {
    httpOnly: true,
    secure: request.nextUrl.protocol === "https:",
    sameSite: "lax",
    path: "/",
    maxAge: SESSION_MAX_AGE_SECONDS,
  });
  return response;
}
