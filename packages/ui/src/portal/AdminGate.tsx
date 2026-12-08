import type { ReactNode } from "react";

import { AppLink } from "../runtime";
import { Loading } from "../Shell";
import { usePortal } from "./env";

/** Só administradores; com os separadores da área de admin por cima. */
export function AdminGate({ children }: { children: ReactNode }) {
  const { user, ready, pathname, LoginRequired } = usePortal();
  if (!ready) return <Loading />;
  if (!user) return <LoginRequired />;
  if (user.role !== "admin") {
    return (
      <div className="baga-empty login-required">
        <h1>Administração</h1>
        <p>Esta área é só para administradores do Loengo. A tua conta não tem acesso.</p>
        <AppLink to="/" className="btn">
          Voltar ao Hub
        </AppLink>
      </div>
    );
  }
  const tab = (to: string, text: string) => (
    <AppLink to={to} className={pathname === to ? "baga-tab is-current" : "baga-tab"}>
      {text}
    </AppLink>
  );
  return (
    <>
      <nav className="baga-tabs admin-tabs" aria-label="Administração">
        {tab("/admin/review", "Revisão")}
        {tab("/admin/login", "Entrar com Loengo")}
      </nav>
      {children}
    </>
  );
}
