import { useCallback, useEffect, useState } from "react";

import type { Schemas } from "@loengo/api-client";
import { formatPrice, normalizeAngolanMobile, paymentErrorText } from "@loengo/core";
import { IconCheck } from "@loengo/ui";

import { api } from "../api";
import { apiDetail } from "../dev/labels";

type Order = Schemas["OrderOut"];

const POLL_MS = 3000;

/** Se o utilizador autenticado já tem o jogo (compra, oferta ou dono do estúdio). */
export function useOwnership(gameId: string, enabled: boolean) {
  const [owned, setOwned] = useState<boolean | null>(null);
  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    void api.GET("/v1/library", { signal: controller.signal }).then(
      ({ data }) => setOwned(data ? data.some((e) => e.game.id === gameId) : false),
      () => undefined,
    );
    return () => controller.abort();
  }, [gameId, enabled]);
  const markOwned = useCallback(() => setOwned(true), []);
  return { owned: enabled ? owned : false, markOwned };
}

/**
 * Compra via Multicaixa Express: o jogador indica o número, confirma na app do telemóvel e esta
 * vista consulta a encomenda até ficar paga, falhada ou expirada. O backend confirma sempre o
 * estado junto do gateway: o cliente nunca decide que algo foi pago.
 */
export function BuyPanel({
  gameId,
  priceMinor,
  currency,
  onPaid,
}: {
  gameId: string;
  priceMinor: number;
  currency: string;
  onPaid: () => void;
}) {
  const [mobile, setMobile] = useState("");
  const [order, setOrder] = useState<Order | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const pending = order?.status === "pending";

  useEffect(() => {
    if (!order || order.status !== "pending") return;
    const timer = window.setTimeout(async () => {
      const { data } = await api.GET("/v1/orders/{order_id}", {
        params: { path: { order_id: order.id } },
      });
      // Falha de rede: volta a tentar no próximo ciclo com a mesma encomenda.
      setOrder(data ? { ...data } : { ...order });
    }, POLL_MS);
    return () => window.clearTimeout(timer);
  }, [order]);

  useEffect(() => {
    if (order?.status === "paid") onPaid();
  }, [order?.status, onPaid]);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const normalized = normalizeAngolanMobile(mobile);
    if (!normalized) {
      setError(paymentErrorText("invalid_mobile"));
      return;
    }
    setSubmitting(true);
    setError(null);
    const { data, error: apiError, response } = await api.POST("/v1/games/{game_id}/orders", {
      params: { path: { game_id: gameId } },
      body: { mobile: normalized },
    });
    setSubmitting(false);
    if (data) setOrder(data);
    else if (response.status === 409 && apiDetail(apiError) === "already_owned") onPaid();
    else setError(paymentErrorText(apiDetail(apiError) ?? (response.status === 429 ? "rate_limited" : null)));
  }

  if (order?.status === "paid") {
    return (
      <p role="status" className="confirm">
        <IconCheck width={16} height={16} /> Pagamento confirmado. O jogo está na tua biblioteca.
      </p>
    );
  }

  return (
    <section className="buy">
      <h2>Comprar — {formatPrice(priceMinor, currency)}</h2>
      {pending ? (
        <p role="status">
          Pedido enviado para {order.mobile_masked}. Abre a app <strong>Multicaixa Express</strong> e confirma o
          pagamento de {formatPrice(order.amount_minor, order.currency)}. A aguardar confirmação…
        </p>
      ) : (
        <form onSubmit={submit} className="buy-form">
          <label>
            Número Multicaixa Express
            <input
              type="tel"
              inputMode="tel"
              autoComplete="tel-national"
              placeholder="9XX XXX XXX"
              value={mobile}
              onChange={(e) => setMobile(e.target.value)}
              required
            />
          </label>
          <button type="submit" disabled={submitting}>
            {submitting ? "A enviar…" : `Pagar ${formatPrice(priceMinor, currency)}`}
          </button>
        </form>
      )}
      {order && (order.status === "failed" || order.status === "expired") && (
        <p role="alert">{paymentErrorText(order.failure_reason ?? order.status)}</p>
      )}
      {error && <p role="alert">{error}</p>}
    </section>
  );
}
