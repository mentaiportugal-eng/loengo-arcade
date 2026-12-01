import { describe, expect, it } from "vitest";

import { isSafeRelativePath } from "./paths";

describe("isSafeRelativePath", () => {
  it.each(["bin/Game.exe", "data/pak0.pck", "a", "Game_Data/Managed/Assembly-CSharp.dll", "nested/dir/file.v2.bin"])(
    "aceita %s",
    (path) => {
      expect(isSafeRelativePath(path)).toBe(true);
    },
  );

  it.each([
    ["vazio", ""],
    ["absoluto unix", "/etc/passwd"],
    ["travessia", "../evil.exe"],
    ["travessia no meio", "bin/../../evil.exe"],
    ["segmento ponto", "./bin/game"],
    ["segmento vazio", "bin//game"],
    ["barra final", "bin/"],
    ["backslash", "bin\\game.exe"],
    ["letra de drive", "C:/Windows/system32"],
    ["drive relativo", "C:evil.exe"],
    ["byte nulo", "bin/game\u0000.exe"],
    ["nome reservado", "CON"],
    ["nome reservado com extensão", "bin/nul.txt"],
    ["nome reservado com superscript", "COM¹"],
    ["ponto final", "bin/game."],
    ["espaço final", "bin/game "],
    ["caracteres inválidos", "bin/ga*me"],
    ["demasiado longo", "a/".repeat(300) + "b"],
  ])("rejeita %s", (_label, path) => {
    expect(isSafeRelativePath(path)).toBe(false);
  });
});
