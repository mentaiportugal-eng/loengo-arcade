export const STATUS_LABEL: Record<string, string> = {
  draft: "Rascunho",
  in_review: "Em revisão",
  published: "Publicado",
  unlisted: "Não listado",
  removed: "Removido",
  pending: "Pendente",
  approved: "Aprovada",
  rejected: "Rejeitada",
  clean: "Limpo",
  infected: "Infetado",
  error: "Erro",
  pending_upload: "A enviar",
  uploaded: "Na fila",
  processing: "A processar",
  ready: "Pronta",
  failed: "Falhou",
  expired: "Expirado",
  active: "Ativa",
  disabled: "Desativada",
  stable: "Estável",
  beta: "Beta",
  denied: "Recusado",
  owner: "Dono",
  member: "Membro",
};

export const ERROR_LABEL: Record<string, string> = {
  login_suspended: "O login deste jogo está suspenso.",
  slug_taken: "Esse identificador já está em uso.",
  game_not_editable: "Só é possível editar jogos em rascunho.",
  no_releases: "Adiciona pelo menos uma plataforma antes de submeter.",
  release_exists: "Essa plataforma/SO já existe neste jogo.",
  version_exists: "Essa versão já existe nesta plataforma.",
  upload_too_large: "Ficheiro demasiado grande (máx. 2 GB).",
  executable_required: "Indica o caminho do executável dentro do zip.",
  no_builds_for_mobile: "Jogos mobile não têm builds: usam links de loja.",
  external_download: "Esta plataforma usa um link de download: o instalador não é enviado para o Loengo.",
  not_a_link_release: "Esta plataforma recebe builds para o launcher, não um link.",
  malware_detected: "O antivírus detetou malware. A build foi rejeitada.",
  invalid_build: "Build inválida.",
  size_mismatch: "O ficheiro recebido não corresponde ao declarado.",
  internal_error: "Erro interno ao processar. Tenta novamente.",
  build_not_approved: "A build ainda não foi aprovada.",
  cancelled: "Envio cancelado.",
  network_error: "A ligação falhou. Envia o mesmo ficheiro outra vez: o envio continua de onde parou.",
  beta_desktop_only: "O canal beta só existe para builds Desktop.",
  not_beta: "Só builds beta podem ser promovidas.",
  studio_not_found: "Não existe nenhum estúdio com esse identificador.",
  already_member: "Já fazes parte desse estúdio.",
  already_requested: "O pedido já foi enviado.",
  not_pending: "Esse pedido já foi aceite. Para tirar o membro, usa Remover.",
  member_not_found: "Esse pedido já não existe.",
  images_required: "Adiciona a capa e o banner antes de submeter.",
  image_too_large: "Imagem demasiado grande, mesmo depois de reduzida.",
  unsupported_image: "Formato não suportado. Usa JPEG, PNG ou WebP.",
  rate_limited: "Demasiados pedidos. Aguarda um pouco e tenta novamente.",
};

export const label = (key: string | null | undefined) => (key ? (STATUS_LABEL[key] ?? key) : "—");
export const errorText = (code: string | null | undefined) =>
  code ? (ERROR_LABEL[code] ?? `Erro: ${code}`) : "Erro inesperado.";

export function apiDetail(error: unknown): string | null {
  return error && typeof error === "object" && "detail" in error && typeof error.detail === "string"
    ? error.detail
    : null;
}
