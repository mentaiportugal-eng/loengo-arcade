import { useState } from "react";

/**
 * Pedir um motivo (rejeitar, suspender) na própria página. Substitui window.prompt, que o
 * launcher (Electron) não suporta.
 */
export function ReasonForm({
  label,
  confirmLabel,
  onSubmit,
  onCancel,
}: {
  label: string;
  confirmLabel: string;
  onSubmit: (reason: string) => void | Promise<void>;
  onCancel: () => void;
}) {
  const [reason, setReason] = useState("");
  const valid = reason.trim().length >= 3;
  return (
    <form
      className="reason-form"
      onSubmit={(e) => {
        e.preventDefault();
        if (valid) void onSubmit(reason.trim());
      }}
    >
      <label>
        {label}
        <textarea
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          rows={2}
          maxLength={500}
          required
          minLength={3}
          autoFocus
        />
      </label>
      <div className="reason-form-actions">
        <button type="submit" className="btn-danger" disabled={!valid}>
          {confirmLabel}
        </button>
        <button type="button" className="btn-ghost" onClick={onCancel}>
          Cancelar
        </button>
      </div>
    </form>
  );
}
