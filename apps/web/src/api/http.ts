export const DEMO_MODE = import.meta.env.VITE_DEMO_MODE !== "false";
export const LOCAL_MODE =
  !DEMO_MODE && import.meta.env.VITE_LOCAL_INTEGRATION === "true";
export const API_BASE = (import.meta.env.VITE_API_BASE || "/api/v1").replace(
  /\/$/,
  "",
);
const messages: Record<string, string> = {
  MATERIAL_PARSE_FAILED: "资料解析失败，请检查文件后重试。",
  UNAUTHORIZED: "登录已过期，请重新登录。",
  FORBIDDEN: "当前账号没有访问权限。",
  RATE_LIMITED: "请求较多，请稍后重试。",
};
let pendingRefresh: Promise<string> | undefined;
async function refreshToken() {
  const refresh_token = sessionStorage.getItem("xuezhi-refresh");
  if (!refresh_token) throw new Error("登录已过期");
  const next = await request<{ access_token: string; refresh_token: string }>(
    "/auth/refresh",
    {
      method: "POST",
      body: json({ refresh_token }),
    },
  );
  if (sessionStorage.getItem("xuezhi-refresh") !== refresh_token)
    throw new Error("登录状态已变更");
  sessionStorage.setItem("xuezhi-token", next.access_token);
  sessionStorage.setItem("xuezhi-refresh", next.refresh_token);
  return next.access_token;
}
export async function fetchApi(
  path: string,
  options: RequestInit = {},
  retry = true,
): Promise<Response> {
  const headers = new Headers(options.headers);
  const token = sessionStorage.getItem("xuezhi-token");
  const account = sessionStorage.getItem("xuezhi-user");
  const authenticated =
    !["/auth/login", "/auth/register", "/auth/refresh"].includes(path) &&
    !headers.has("Authorization");
  if (token && authenticated) headers.set("Authorization", `Bearer ${token}`);
  if (options.body && !(options.body instanceof FormData))
    headers.set("Content-Type", "application/json");
  let response: Response;
  try {
    response = await fetch(API_BASE + path, {
      ...options,
      headers,
      signal: options.signal || AbortSignal.timeout(30000),
    });
  } catch (error) {
    if (options.signal?.aborted) throw error;
    throw new Error("暂时无法连接服务，请确认后端已启动后重试。");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    if (response.status === 401 && authenticated && token) {
      if (retry && account && sessionStorage.getItem("xuezhi-user")===account) {
        if (token === sessionStorage.getItem("xuezhi-token")) {
          pendingRefresh ??= refreshToken().finally(() => {
            pendingRefresh = undefined;
          });
          await pendingRefresh.catch(() => null);
        }
        if (
          sessionStorage.getItem("xuezhi-user")===account &&
          sessionStorage.getItem("xuezhi-token") &&
          token !== sessionStorage.getItem("xuezhi-token")
        )
          return fetchApi(path, options, false);
      }
      if (token === sessionStorage.getItem("xuezhi-token"))
        window.dispatchEvent(new Event("xuezhi-unauthorized"));
    }
    throw new Error(
      messages[body.error?.code] ||
        body.error?.message ||
        `请求失败（${response.status}）`,
    );
  }
  return response;
}
export async function request<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const response = await fetchApi(path, options);
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}
export const json = (value: unknown) => JSON.stringify(value);
