/** Capa e banner no portal: pré-visualização, envio (recortado no browser) e remoção. */
import { useState } from "react";

import { errorText } from "./labels";
import { IMAGE_SPECS, uploadGameImage, type ImageKind } from "./images";

interface Props {
  gameId: string;
  coverUrl: string | null | undefined;
  bannerUrl: string | null | undefined;
  editable: boolean;
  onChange: () => void;
}

export function GameImages({ gameId, coverUrl, bannerUrl, editable, onChange }: Props) {
  return (
    <section className="game-images">
      <h2>Imagens</h2>
      <p className="muted">
        As duas são obrigatórias para submeter. Escolhe imagens com o título do jogo; o recorte é feito ao centro.
      </p>
      <div className="game-images-grid">
        <ImageSlot gameId={gameId} kind="cover" url={coverUrl} editable={editable} onChange={onChange} />
        <ImageSlot gameId={gameId} kind="banner" url={bannerUrl} editable={editable} onChange={onChange} />
      </div>
    </section>
  );
}

function ImageSlot({
  gameId,
  kind,
  url,
  editable,
  onChange,
}: {
  gameId: string;
  kind: ImageKind;
  url: string | null | undefined;
  editable: boolean;
  onChange: () => void;
}) {
  const spec = IMAGE_SPECS[kind];
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function pick(file: File | undefined) {
    if (!file) return;
    setBusy(true);
    const err = await uploadGameImage(gameId, kind, file);
    setBusy(false);
    setError(err ? errorText(err) : null);
    if (!err) onChange();
  }

  return (
    <div className={`image-slot image-slot--${kind}`} aria-busy={busy}>
      <div className="image-slot-frame" style={{ aspectRatio: `${spec.width} / ${spec.height}` }}>
        {url ? <img src={url} alt={`${spec.label} do jogo`} /> : <span className="muted">Sem {spec.label.toLowerCase()}</span>}
      </div>
      <strong>{spec.label}</strong>
      <span className="subtle">{spec.hint}</span>
      {editable && (
        <label className="btn btn-sm image-slot-pick">
          {busy ? "A enviar…" : url ? "Trocar imagem" : "Escolher imagem"}
          <input
            type="file"
            accept="image/jpeg,image/png,image/webp"
            disabled={busy}
            onChange={(e) => {
              void pick(e.currentTarget.files?.[0]);
              e.currentTarget.value = "";
            }}
          />
        </label>
      )}
      {error && <p role="alert">{error}</p>}
    </div>
  );
}
