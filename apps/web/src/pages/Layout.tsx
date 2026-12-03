import { Link, NavLink, Outlet, useNavigate } from "react-router";

import { ApiStatus } from "@anhara/ui";

import { api } from "../api";
import { useAuth } from "../auth/AuthProvider";

export function Layout() {
  const { user, ready, logout } = useAuth();
  const navigate = useNavigate();

  return (
    <div className="app">
      <header className="topbar">
        <Link to="/" className="brand">
          AnharaArcade
        </Link>
        <nav>
          <NavLink to="/" end>
            Catálogo
          </NavLink>
          {user && <NavLink to="/library">Biblioteca</NavLink>}
          {user && <NavLink to="/dev">Criadores</NavLink>}
          {user?.role === "admin" && <NavLink to="/admin/review">Revisão</NavLink>}
        </nav>
        <div className="account">
          {!ready ? null : user ? (
            <>
              <span>{user.display_name}</span>
              <button
                type="button"
                onClick={async () => {
                  await logout();
                  navigate("/");
                }}
              >
                Sair
              </button>
            </>
          ) : (
            <>
              <NavLink to="/login">Entrar</NavLink>
              <NavLink to="/register">Criar conta</NavLink>
            </>
          )}
        </div>
      </header>
      <main>
        <Outlet />
      </main>
      <footer>
        <ApiStatus client={api} />
      </footer>
    </div>
  );
}
