const encoder = new TextEncoder();

function privateResponse(response) {
  const headers = new Headers(response.headers);
  headers.set("Cache-Control", "private, no-store");
  return new Response(response.body, { status: response.status, headers });
}

export default {
  async fetch(request, env) {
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

    if (!env.STATION_AGENT_USERNAME || !env.STATION_AGENT_PASSWORD || !env.MODAL_ORIGIN) {
      return privateResponse(Response.json({ detail: "The trainer backend is being configured." }, { status: 503 }));
    }

    const credentials = encoder.encode(`${env.STATION_AGENT_USERNAME}:${env.STATION_AGENT_PASSWORD}`);
    const expected = btoa(String.fromCharCode(...credentials));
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
      if (response.status === 401 || response.status === 403) {
        return privateResponse(Response.json({ detail: "The trainer backend is unavailable. Please try again." }, { status: 502 }));
      }
      return privateResponse(response);
    } catch {
      return privateResponse(Response.json({ detail: "The trainer backend is unavailable. Please try again." }, { status: 502 }));
    }
  },
};
