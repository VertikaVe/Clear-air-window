/** Backend calls. Errors always carry a message that is safe to show. */
export async function request(path, params = {}, options = {}) {
  const query = new URLSearchParams(params).toString();
  let response;
  try {
    response = await fetch(`/api/${path}${query ? `?${query}` : ""}`, {
      ...options,
      signal: AbortSignal.timeout ? AbortSignal.timeout(60000) : undefined,
    });
  } catch {
    throw new Error("Cannot reach the Clear Air Window server. Check that it is running and try again.");
  }
  if (response.status === 204) return null;
  const body = await response.json().catch(() => null);
  if (!response.ok || !body) {
    const error = new Error(body?.error?.message || `Request failed (HTTP ${response.status}).`);
    error.code = body?.error?.code;
    throw error;
  }
  return body;
}

export function postJson(path, data) {
  return request(path, {}, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
}
