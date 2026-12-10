import { NextRequest, NextResponse } from "next/server";

export function middleware(request: NextRequest) {
  const { pathname } = request.nextUrl;
  // SRS Section 14.3: Support /en/... and /km/... locale-prefixed routes seamlessly
  const match = pathname.match(/^\/(en|km)(\/.*|$)/);
  if (match) {
    const stripped = match[2] || "/";
    const url = request.nextUrl.clone();
    url.pathname = stripped;
    const response = NextResponse.rewrite(url);
    response.headers.set("x-obrs-locale", match[1]);
    return response;
  }
  return NextResponse.next();
}

export const config = {
  matcher: ["/((?!api|_next/static|_next/image|favicon.ico|health).*)"],
};
