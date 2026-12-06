/**
 * Capa e banner dos jogos: o browser recorta ao formato certo, reduz e converte para JPEG
 * antes de enviar (a API guarda no máximo ~900 KB por imagem).
 */
import { api } from "../api";

export type ImageKind = "cover" | "banner";

export const IMAGE_SPECS: Record<ImageKind, { width: number; height: number; label: string; hint: string }> = {
  cover: { width: 900, height: 1200, label: "Capa", hint: "Vertical 3:4 (ex.: 900 × 1200). Aparece nos cartões do catálogo." },
  banner: {
    width: 1600,
    height: 640,
    label: "Banner",
    hint:
      "Horizontal 5:2 (ex.: 1600 × 640). Aparece no destaque, no topo da página do jogo e nas partilhas. Põe o título e a arte principal na metade direita: o texto do site fica por cima da esquerda.",
  },
};

const MAX_BYTES = 880_000;

function loadImage(file: File): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      URL.revokeObjectURL(url);
      resolve(img);
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("invalid_image"));
    };
    img.src = url;
  });
}

function toJpeg(canvas: HTMLCanvasElement, quality: number): Promise<Blob | null> {
  return new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", quality));
}

/** Recorta ao centro no formato pedido (sem deformar) e reduz até caber no limite. */
export async function prepareImage(file: File, kind: ImageKind): Promise<Blob> {
  const { width, height } = IMAGE_SPECS[kind];
  const img = await loadImage(file);
  // Maior recorte central com a proporção pedida; sem aumentar imagens pequenas.
  const target = width / height;
  const srcW = img.naturalWidth;
  const srcH = img.naturalHeight;
  const cropW = srcW / srcH > target ? srcH * target : srcW;
  const cropH = cropW / target;
  const outW = Math.round(Math.min(width, cropW));
  const outH = Math.round(outW / target);
  const canvas = document.createElement("canvas");
  canvas.width = outW;
  canvas.height = outH;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("invalid_image");
  ctx.imageSmoothingQuality = "high";
  ctx.drawImage(img, (srcW - cropW) / 2, (srcH - cropH) / 2, cropW, cropH, 0, 0, outW, outH);
  for (const quality of [0.86, 0.78, 0.68, 0.56]) {
    const blob = await toJpeg(canvas, quality);
    if (blob && blob.size <= MAX_BYTES) return blob;
  }
  throw new Error("image_too_large");
}

export async function uploadGameImage(gameId: string, kind: ImageKind, file: File): Promise<string | null> {
  let blob: Blob;
  try {
    blob = await prepareImage(file, kind);
  } catch (err) {
    return err instanceof Error && err.message === "image_too_large" ? "image_too_large" : "unsupported_image";
  }
  const { error } = await api.PUT("/v1/dev/games/{game_id}/images/{kind}", {
    params: { path: { game_id: gameId, kind } },
    body: blob as unknown as string,
    bodySerializer: (body: unknown) => body as Blob,
    headers: { "Content-Type": "image/jpeg" },
  });
  if (!error) return null;
  return error && typeof error === "object" && "detail" in error && typeof error.detail === "string"
    ? error.detail
    : "invalid_input";
}
