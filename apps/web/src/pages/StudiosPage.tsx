import { useSearchParams } from "react-router";

import { StudiosPage as SharedStudiosPage } from "@loengo/ui";

import { api } from "../api";
import { useSeo } from "../seo";
import { FollowButton } from "./FollowButton";

export function StudiosPage() {
  const [params] = useSearchParams();
  const studio = params.get("studio");
  useSeo({
    title: "Estúdios",
    description: "Os estúdios angolanos que publicam jogos no Loengo.",
    path: studio ? `/studios?studio=${encodeURIComponent(studio)}` : "/studios",
  });
  return (
    <SharedStudiosPage
      client={api}
      selected={params.get("studio")}
      studioAction={(s) => <FollowButton slug={s.slug} name={s.name} />}
    />
  );
}
