import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, RouterProvider } from "react-router";

import { AuthProvider } from "./auth/AuthProvider";
import { AdminReviewPage } from "./dev/AdminReviewPage";
import { DevGamePage } from "./dev/DevGamePage";
import { DevHomePage } from "./dev/DevHomePage";
import "./index.css";
import { LoginPage, RegisterPage } from "./pages/AuthPages";
import { CatalogPage } from "./pages/CatalogPage";
import { GamePage } from "./pages/GamePage";
import { Layout } from "./pages/Layout";
import { initObservability } from "./observability";
import { LibraryPage } from "./pages/LibraryPage";
import { PlayPage } from "./pages/PlayPage";

initObservability();

const router = createBrowserRouter([
  {
    element: <Layout />,
    children: [
      { path: "/", element: <CatalogPage /> },
      { path: "/games/:slug", element: <GamePage /> },
      { path: "/play/:slug", element: <PlayPage /> },
      { path: "/library", element: <LibraryPage /> },
      { path: "/login", element: <LoginPage /> },
      { path: "/register", element: <RegisterPage /> },
      { path: "/dev", element: <DevHomePage /> },
      { path: "/dev/games/:id", element: <DevGamePage /> },
      { path: "/admin/review", element: <AdminReviewPage /> },
      { path: "*", element: <p>Página não encontrada.</p> },
    ],
  },
]);

const root = document.getElementById("root");
if (!root) throw new Error("#root not found");

createRoot(root).render(
  <StrictMode>
    <AuthProvider>
      <RouterProvider router={router} />
    </AuthProvider>
  </StrictMode>,
);
