import { useState } from "react";
import { useLocation, useNavigate } from "react-router";

import { useAuth } from "../auth/AuthProvider";
import { setFollowing, useFollowing } from "../social";
import { authHref } from "./AuthPages";

/** Seguir um estúdio: avisa quando o estúdio publica um jogo novo. Sem sessão, pede login. */
export function FollowButton({ slug, name }: { slug: string; name: string }) {
  const { user } = useAuth();
  const following = useFollowing().has(slug);
  const [busy, setBusy] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();

  async function toggle() {
    if (!user) {
      navigate(authHref(location, "login"));
      return;
    }
    setBusy(true);
    await setFollowing(slug, !following);
    setBusy(false);
  }

  return (
    <button
      type="button"
      className={`btn-sm follow-button${following ? " following" : " btn-primary"}`}
      aria-pressed={following}
      disabled={busy}
      onClick={toggle}
      title={following ? `Deixar de seguir ${name}` : `Seguir ${name}: avisamos quando publicar um jogo novo`}
    >
      {following ? "A seguir" : "Seguir"}
    </button>
  );
}
