const encoder = new TextEncoder();

function authenticated(header, expected) {
  const [scheme, token] = header.split(" ", 2);
  if (scheme.toLowerCase() !== "basic" || !token) return false;

  const first = encoder.encode(token);
  const second = encoder.encode(expected);
  if (first.byteLength !== second.byteLength) {
    return !crypto.subtle.timingSafeEqual(first, first);
  }
  return crypto.subtle.timingSafeEqual(first, second);
}

function privateResponse(response) {
  const headers = new Headers(response.headers);
  headers.set("Cache-Control", "private, no-store");
  return new Response(response.body, { status: response.status, headers });
}

export default {
  async fetch(request, env) {
    if (!env.STATION_AGENT_USERNAME || !env.STATION_AGENT_PASSWORD || !env.MODAL_ORIGIN) {
      return privateResponse(new Response("The trainer is being configured.", { status: 503 }));
    }

    const credentials = encoder.encode(`${env.STATION_AGENT_USERNAME}:${env.STATION_AGENT_PASSWORD}`);
    const expected = btoa(String.fromCharCode(...credentials));
    if (!authenticated(request.headers.get("Authorization") ?? "", expected)) {
      return privateResponse(new Response("Sign in to open the trainer.", {
        status: 401,
        headers: { "WWW-Authenticate": 'Basic realm="Station Agent Trainer", charset="UTF-8"' },
      }));
    }

    const url = new URL(request.url);
    if (!url.pathname.startsWith("/api/")) {
      const assetRequest = new Request(request);
      assetRequest.headers.delete("Authorization");
      return privateResponse(await env.ASSETS.fetch(assetRequest));
    }

    const origin = request.headers.get("Origin");
    if (origin && origin !== url.origin) {
      return privateResponse(new Response("Cross-origin requests are unavailable.", { status: 403 }));
    }

    const upstream = new URL(env.MODAL_ORIGIN);
    upstream.pathname = url.pathname;
    upstream.search = url.search;
    const headers = new Headers({ Authorization: `Basic ${expected}` });
    for (const name of ["Accept", "Content-Type", "Range"]) {
      const value = request.headers.get(name);
      if (value) headers.set(name, value);
    }

    try {
      const response = await fetch(upstream, {
        method: request.method,
        headers,
        body: request.body,
        cache: "no-store",
        redirect: "manual",
      });
      return privateResponse(response);
    } catch {
      return privateResponse(Response.json({ detail: "The trainer backend is unavailable. Please try again." }, { status: 502 }));
    }
  },
};
