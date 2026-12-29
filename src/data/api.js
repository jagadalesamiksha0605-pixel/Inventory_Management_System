const TOKEN_KEY = "rios:token";

export const getToken = () => {
  try {
    return localStorage.getItem(TOKEN_KEY) || "";
  } catch {
    return "";
  }
};

export const setToken = (tok) => {
  try {
    if (tok) localStorage.setItem(TOKEN_KEY, tok);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* ignore */
  }
};

async function request(path, opts = {}) {
  const token = getToken();
  const headers = { ...(opts.headers || {}) };
  if (!(opts.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  if (token) headers.Authorization = `Bearer ${token}`;

  const res = await fetch(path, { ...opts, headers });
  const text = await res.text();
  let json = null;
  try {
    json = text ? JSON.parse(text) : null;
  } catch {
    json = { detail: text };
  }
  
  if (!res.ok) {
    // Handle 403 Forbidden with detailed access denied information
    if (res.status === 403 && json?.detail?.type === "access_denied") {
      const error = new Error(json.detail.message);
      error.status = 403;
      error.accessDenied = json.detail;
      // Dispatch custom event for global access denied handling
      window.dispatchEvent(new CustomEvent("access-denied", { detail: json.detail }));
      throw error;
    }
    
    // Handle 401 Unauthorized - token expired or invalid
    if (res.status === 401) {
      const error = new Error(json?.detail || "Authentication required");
      error.status = 401;
      error.unauthorized = true;
      window.dispatchEvent(new CustomEvent("session-expired"));
      throw error;
    }
    
    throw new Error(json?.detail || `Request failed (${res.status})`);
  }
  return json;
}

export const apiGet = (path) => request(path);
export const apiPost = (path, body) =>
  request(path, { method: "POST", body: body instanceof FormData ? body : JSON.stringify(body ?? {}) });
export const apiPut = (path, body) => request(path, { method: "PUT", body: JSON.stringify(body ?? {}) });
export const apiDelete = (path) => request(path, { method: "DELETE" });
