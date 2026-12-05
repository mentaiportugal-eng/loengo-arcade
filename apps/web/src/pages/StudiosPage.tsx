import { useSearchParams } from "react-router";

import { StudiosPage as SharedStudiosPage } from "@loengo/ui";

import { api } from "../api";

export function StudiosPage() {
  const [params] = useSearchParams();
  return <SharedStudiosPage client={api} selected={params.get("studio")} />;
}
