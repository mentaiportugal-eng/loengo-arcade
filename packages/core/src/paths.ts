/**
 * Validação de caminhos relativos vindos de manifestos de builds.
 *
 * Um manifesto é assinado pela plataforma, mas o seu conteúdo vem de um
 * upload de um criador. Qualquer caminho tem de ficar SEMPRE dentro do
 * diretório da build, em qualquer SO. Esta é a primeira linha de defesa;
 * o launcher volta a confirmar com path.resolve/realpath antes de escrever
 * ou executar.
 */

const MAX_PATH_LENGTH = 512;
const MAX_SEGMENT_LENGTH = 255;

// Nomes de dispositivo reservados no Windows (com ou sem extensão).
const WINDOWS_RESERVED = /^(con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³])(\..*)?$/i;
// Caracteres inválidos em nomes de ficheiro no Windows + caracteres de controlo.
// eslint-disable-next-line no-control-regex
const FORBIDDEN_CHARS = /[<>:"|?*\u0000-\u001f\\]/;

export function isSafeRelativePath(path: string): boolean {
  if (path.length === 0 || path.length > MAX_PATH_LENGTH) return false;
  if (path.startsWith("/")) return false;

  for (const segment of path.split("/")) {
    if (segment === "" || segment === "." || segment === "..") return false;
    if (segment.length > MAX_SEGMENT_LENGTH) return false;
    if (FORBIDDEN_CHARS.test(segment)) return false;
    if (WINDOWS_RESERVED.test(segment)) return false;
    // O Windows remove pontos/espaços finais, o que permitiria colisões.
    if (segment.endsWith(".") || segment.endsWith(" ")) return false;
  }
  return true;
}
