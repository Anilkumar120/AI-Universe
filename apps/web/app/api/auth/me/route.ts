import { NextRequest, NextResponse } from "next/server";
import { sessionFromRequest } from "@/lib/auth";

export async function GET(request: NextRequest) {
  const user = await sessionFromRequest(request);
  if (!user) return NextResponse.json({ user: null }, { status: 401, headers: { "cache-control": "no-store" } });
  return NextResponse.json({ user }, { headers: { "cache-control": "no-store" } });
}
