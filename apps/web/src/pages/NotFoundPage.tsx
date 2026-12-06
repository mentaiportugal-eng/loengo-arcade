import { usePrivatePage } from "../seo";

export function NotFoundPage() {
  usePrivatePage("Página não encontrada");
  return <p className="baga-empty">Página não encontrada.</p>;
}
