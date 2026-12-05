/**
 * Preços e pagamentos partilhados entre web e launcher.
 * Os valores vêm da API em unidades mínimas (cêntimos de Kwanza).
 */

export type PaymentOutcome = "pending" | "paid" | "failed" | "expired";

const KZ = new Intl.NumberFormat("pt-AO", { maximumFractionDigits: 2, minimumFractionDigits: 0 });

/** 0 → "Grátis"; 150000 → "1 500 Kz". */
export function formatPrice(priceMinor: number, currency = "AOA"): string {
  if (priceMinor <= 0) return "Grátis";
  const value = KZ.format(priceMinor / 100).replace(/\s/g, " ");
  return currency === "AOA" ? `${value} Kz` : `${value} ${currency}`;
}

/** Converte o texto introduzido pelo criador ("1500", "1 500,50") em cêntimos; null se inválido. */
export function parseKwanza(input: string): number | null {
  const cleaned = input.replace(/\s|kz/gi, "").replace(",", ".");
  if (cleaned === "") return 0;
  if (!/^\d+(\.\d{1,2})?$/.test(cleaned)) return null;
  return Math.round(Number(cleaned) * 100);
}

/** Mesma regra que o backend (normalize_mobile): 9 dígitos a começar por 9, aceita +244/00244. */
export function normalizeAngolanMobile(input: string): string | null {
  const match = /^(?:\+?244|00244)?(9\d{8})$/.exec(input.replace(/[\s-]/g, ""));
  return match?.[1] ?? null;
}

export const PAYMENT_ERROR_LABEL: Record<string, string> = {
  payment_required: "Este jogo é pago. Compra-o para jogar ou instalar.",
  invalid_mobile: "Número inválido. Usa o número associado ao Multicaixa Express (9XX XXX XXX).",
  game_is_free: "Este jogo é grátis.",
  already_owned: "Já tens este jogo.",
  payments_unavailable: "Os pagamentos estão temporariamente indisponíveis.",
  provider_unavailable: "O serviço Multicaixa Express não respondeu. Tenta novamente.",
  provider_auth_failed: "Erro de configuração dos pagamentos. Contacta o suporte.",
  payment_request_rejected: "O pedido de pagamento foi recusado. Verifica o número e tenta novamente.",
  refused_by_client: "Recusaste o pagamento na app Multicaixa Express.",
  payment_timeout: "O pagamento não foi confirmado a tempo. Tenta novamente.",
  insufficient_funds: "Saldo insuficiente.",
  daily_limit_exceeded: "Limite diário excedido.",
  refused_by_issuer: "O banco emissor recusou o pagamento.",
  amount_mismatch: "O valor pago não corresponde ao preço. Contacta o suporte.",
  payment_refused: "Pagamento recusado.",
  rate_limited: "Demasiados pedidos. Aguarda um pouco e tenta novamente.",
};

export const paymentErrorText = (code: string | null | undefined): string =>
  code ? (PAYMENT_ERROR_LABEL[code] ?? `Pagamento falhou (${code}).`) : "Pagamento falhou.";
