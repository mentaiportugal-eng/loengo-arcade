import { createApiClient, type Middleware } from "@loengo/api-client";

import { clearSession, getValidAccessToken } from "./auth/session";
import { API_URL } from "./config";

/** Cliente sem middleware, usado para os próprios pedidos de auth (evita recursão). */
export const authApi = createApiClient(API_URL);

/** Cliente da app: junta o Bearer token e limpa a sessão se a API responder 401. */
export const api = createApiClient(API_URL);

const bearer: Middleware = {
  async onRequest({ request }) {
    const token = await getValidAccessToken(authApi);
    if (token) request.headers.set("Authorization", `Bearer ${token}`);
    return request;
  },
  onResponse({ request, response }) {
    if (response.status === 401 && request.headers.has("Authorization")) clearSession();
    return response;
  },
};

api.use(bearer);
