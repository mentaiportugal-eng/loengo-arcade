import type { ReactNode } from "react";
import { Loading } from "@loengo/ui";
import { Link, NavLink } from "react-router";

import { useAuth } from "../auth/AuthProvider";
import { LoginRequired } from "../pages/AuthPages";

/** Só administradores; com os separadores da área de admin por cima. */
export function AdminGate({ children }: { children: ReactNode }) {
  const { user, ready } = useAuth();
  if (!ready) return <Loading />;
  if (!user) return <LoginRequired />;
  if (user.role !== "admin") {
    return (
      <div className="baga-empty login-required">
        <h1>Administração</h1>
        <p>Esta área é só para administradores do Loengo. A tua conta não tem acesso.</p>
        <Link to="/" className="btn">
          Voltar ao Hub
        </Link>
      </div>
    );
  }
  return (
    <>
      <nav className="baga-tabs admin-tabs" aria-label="Administração">
        <NavLink to="/admin/review" className="baga-tab">
          Revisão
        </NavLink>
        <NavLink to="/admin/login" className="baga-tab">
          Entrar com Loengo
        </NavLink>
      </nav>
      {children}
    </>
  );
}
