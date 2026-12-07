import { createApiClient, type Middleware } from "@loengo/api-client";
import { PAYMENT_ERROR_LABEL } from "@loengo/core";

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

/** O renderer não tem cookies nem refresh token: pede ao main um access token válido. */
export const api = createApiClient(API_URL, { credentials: "omit" });

const bearer: Middleware = {
  async onRequest({ request }) {
    const token = await window.loengo.auth.getAccessToken();
    if (token) request.headers.set("Authorization", `Bearer ${token}`);
    return request;
  },
};
api.use(bearer);

const ERRORS: Record<string, string> = {
  ...PAYMENT_ERROR_LABEL,
  invalid_credentials: "Email ou palavra-passe incorretos.",
  email_taken: "Já existe uma conta com este email.",
  invalid_input: "Dados inválidos (a palavra-passe precisa de pelo menos 10 caracteres).",
  network_error: "Sem ligação ao servidor.",
  not_authenticated: "Entra na tua conta para continuar.",
  not_available_for_platform: "Este jogo não está disponível para o teu sistema.",
  no_installable_build: "Ainda não há uma versão instalável.",
  signature_invalid: "A assinatura do jogo é inválida. Instalação bloqueada por segurança.",
  unknown_key: "O jogo foi assinado por uma chave desconhecida. Instalação bloqueada.",
  manifest_invalid: "O manifesto do jogo é inválido.",
  manifest_mismatch: "O manifesto não corresponde a este jogo.",
  no_trusted_keys: "Este launcher não tem chaves de assinatura configuradas.",
  launcher_outdated: "Atualiza o launcher para instalar este jogo.",
  download_failed: "O download falhou. Tenta novamente (retoma de onde parou).",
  files_corrupted: "Ficheiros do jogo danificados. Usa \"Verificar ficheiros\".",
  repair_failed: "Não foi possível reparar os ficheiros.",
  game_running: "Fecha o jogo primeiro.",
  already_running: "O jogo já está a correr.",
  busy: "Já existe uma operação em curso para este jogo.",
  not_playable: "Este jogo não tem versão web disponível.",
  no_saved_password: "Não há palavra-passe guardada. Entra com o email e a palavra-passe.",
  os_auth_cancelled: "Confirmação cancelada.",
  os_auth_unavailable: "A confirmação do sistema não está disponível neste computador.",
  saved_password_invalid: "A palavra-passe guardada já não é válida. Entra de novo para a atualizar.",
  browser_login_timeout: "O login no browser demorou demasiado. Tenta outra vez.",
  invalid_code: "Não foi possível concluir o login no browser. Tenta outra vez.",
};

export function describeError(code: string): string {
  return ERRORS[code] ?? `Ocorreu um erro (${code}).`;
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  const units = ["KB", "MB", "GB"];
  let value = bytes / 1024;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit++;
  }
  return `${value.toFixed(value < 10 ? 1 : 0)} ${units[unit]}`;
}
