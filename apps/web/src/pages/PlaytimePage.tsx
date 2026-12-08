import { PlaytimePage as SharedPlaytimePage, Loading } from "@loengo/ui";

import { api } from "../api";
import { useAuth } from "../auth/AuthProvider";
import { LoginRequired } from "./AuthPages";
import { usePrivatePage } from "../seo";

export function PlaytimePage() {
  usePrivatePage("Tempo de jogo");
  const { user, ready } = useAuth();
  if (!ready) return <Loading />;
  if (!user) return <LoginRequired message="Entra para veres o teu tempo de jogo." />;
  return <SharedPlaytimePage client={api} />;
}
