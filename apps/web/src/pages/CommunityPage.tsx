import { CommunityPage as Community } from "@loengo/ui";

import { useSeo } from "../seo";

export function CommunityPage() {
  useSeo({
    title: "Comunidade",
    description: "A comunidade do Loengo: jogadores e estúdios de jogos de Angola.",
    path: "/community",
  });
  return <Community />;
}
