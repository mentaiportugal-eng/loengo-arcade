import { useEffect, useState } from "react";

import type { Schemas } from "@loengo/api-client";
import { formatPrice, normalizeAngolanMobile, paymentErrorText } from "@loengo/core";
import { IconCheck } from "@loengo/ui";

import { api } from "./api";

type Order = Schemas["OrderOut"];

const POLL_MS = 3000;

function detail(error: unknown): string | null {
  return error && typeof error === "object" && "detail" in error && typeof error.detail === "string"
    ? error.detail
    : null;
}

/**
 * Compra por Multicaixa Express (mesmo fluxo da web): pedido → confirmação na app do telemóvel →
 * a vista consulta a encomenda; o backend confirma sempre o estado junto do gateway.
 */
export function BuyPanel({ game, onPaid }: { game: Schemas["GameDetail"]; onPaid: () => void }) {
  const [mobile, setMobile] = useState("");
  const [order, setOrder] = useState<Order | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!order || order.status !== "pending") return;
    const timer = window.setTimeout(async () => {
      const { data } = await api
        .GET("/v1/orders/{order_id}", { params: { path: { order_id: order.id } } })
        .catch(() => ({ data: undefined }));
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
    if (!normalized) return setError(paymentErrorText("invalid_mobile"));
    setSubmitting(true);
    setError(null);
    try {
      const { data, error: apiError, response } = await api.POST("/v1/games/{game_id}/orders", {
        params: { path: { game_id: game.id } },
        body: { mobile: normalized },
      });
      if (data) setOrder(data);
      else if (detail(apiError) === "already_owned") onPaid();
      else setError(paymentErrorText(detail(apiError) ?? (response.status === 429 ? "rate_limited" : null)));
    } catch {
      setError(paymentErrorText("provider_unavailable"));
    } finally {
      setSubmitting(false);
    }
  }

  if (order?.status === "paid") {
    return (
      <p role="status" className="confirm">
        <IconCheck width={16} height={16} /> Pagamento confirmado
      </p>
    );
  }

  return (
    <section className="buy">
      <h2>Comprar — {formatPrice(game.price_minor, game.currency)}</h2>
      {order?.status === "pending" ? (
        <p role="status">
          Pedido enviado para {order.mobile_masked}. Confirma o pagamento na app <strong>Multicaixa Express</strong>.
          A aguardar…
        </p>
      ) : (
        <form onSubmit={submit} className="actions">
          <input
            type="tel"
            placeholder="9XX XXX XXX"
            aria-label="Número Multicaixa Express"
            value={mobile}
            onChange={(e) => setMobile(e.target.value)}
            required
          />
          <button type="submit" disabled={submitting}>
            {submitting ? "A enviar…" : `Pagar com Multicaixa Express`}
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
