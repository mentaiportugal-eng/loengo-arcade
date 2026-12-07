import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, RouterProvider } from "react-router";

import { AuthProvider } from "./auth/AuthProvider";
import { AdminGameLoginPage } from "./dev/AdminGameLoginPage";
import { AdminReviewPage } from "./dev/AdminReviewPage";
import { DevGamePage } from "./dev/DevGamePage";
import { DevHomePage } from "./dev/DevHomePage";
import { DocsPage } from "./dev/DocsPage";
import "@loengo/ui/baga.css";
import "./index.css";
import { AccountPage } from "./pages/AccountPage";
import { NotificationsPage } from "./pages/NotificationsPage";
import { AuthRedirect } from "./pages/AuthPages";
import { AuthorizePage } from "./pages/AuthorizePage";
import { LauncherLoginPage } from "./pages/LauncherLoginPage";
import { CatalogPage } from "./pages/CatalogPage";
import { CommunityPage } from "./pages/CommunityPage";
import { GamePage } from "./pages/GamePage";
import { Layout } from "./pages/Layout";
import { initObservability } from "./observability";
import { DownloadPage } from "./pages/DownloadPage";
import { LauncherPage } from "./pages/LauncherPage";
import { LibraryPage } from "./pages/LibraryPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { PlayPage } from "./pages/PlayPage";
import { PlaytimePage } from "./pages/PlaytimePage";
import { StudiosPage } from "./pages/StudiosPage";

initObservability();

const router = createBrowserRouter([
  {
    element: <Layout />,
    children: [
      { path: "/", element: <CatalogPage /> },
      { path: "/games/:slug", element: <GamePage /> },
      { path: "/play/:slug", element: <PlayPage /> },
      { path: "/library", element: <LibraryPage /> },
      { path: "/playtime", element: <PlaytimePage /> },
      { path: "/studios", element: <StudiosPage /> },
      { path: "/community", element: <CommunityPage /> },
      { path: "/launcher", element: <LauncherPage /> },
      { path: "/download", element: <DownloadPage /> },
      { path: "/account", element: <AccountPage /> },
      { path: "/notifications", element: <NotificationsPage /> },
      // Entrar/Criar conta são um modal (?auth=login|register); estas rotas ficam para links antigos.
      { path: "/login", element: <AuthRedirect mode="login" /> },
      { path: "/register", element: <AuthRedirect mode="register" /> },
      { path: "/oauth/authorize", element: <AuthorizePage /> },
      { path: "/launcher-login", element: <LauncherLoginPage /> },
      { path: "/dev", element: <DevHomePage /> },
      { path: "/dev/games/:id", element: <DevGamePage /> },
      { path: "/dev/docs", element: <DocsPage /> },
      { path: "/dev/docs/:page", element: <DocsPage /> },
      { path: "/admin/review", element: <AdminReviewPage /> },
      { path: "/admin/login", element: <AdminGameLoginPage /> },
      { path: "*", element: <NotFoundPage /> },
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
