/**
 * Ícone na bandeja do sistema (área de notificação no Windows, barra de menus no macOS,
 * AppIndicator no Linux). Fechar a janela esconde o launcher para a bandeja, como noutros
 * launchers: os downloads continuam e o launcher reabre num clique. "Sair" fecha mesmo.
 */
import { app, Menu, nativeImage, Tray, type BrowserWindow } from "electron";

import { appIconPath } from "./env";

/** Tamanho do ícone na bandeja: 16 px no Windows/macOS, 22 px nos painéis Linux. */
const TRAY_SIZE = process.platform === "linux" ? 22 : 16;

let tray: Tray | null = null;
let quitting = false;

/** Mostra (e traz para a frente) a janela principal, mesmo se estiver escondida na bandeja. */
export function showWindow(win: BrowserWindow | null): void {
  if (!win || win.isDestroyed()) return;
  if (win.isMinimized()) win.restore();
  win.show();
  win.focus();
}

export function createTray(getWindow: () => BrowserWindow | null, openWindow: () => BrowserWindow): Tray {
  const icon = nativeImage.createFromPath(appIconPath()).resize({ width: TRAY_SIZE, height: TRAY_SIZE, quality: "best" });
  tray = new Tray(icon);
  tray.setToolTip("Loengo");

  const show = () => {
    const win = getWindow();
    showWindow(win && !win.isDestroyed() ? win : openWindow());
  };
  tray.setContextMenu(
    Menu.buildFromTemplate([
      { label: "Abrir o Loengo", click: show },
      { type: "separator" },
      {
        label: "Sair do Loengo",
        click: () => {
          quitting = true;
          app.quit();
        },
      },
    ]),
  );
  // Windows: um clique no ícone abre a janela (no Linux e no macOS o clique abre o menu).
  tray.on("click", show);
  app.on("before-quit", () => {
    quitting = true;
  });
  return tray;
}

/** Fechar a janela (botão ×, Alt+F4) esconde-a na bandeja em vez de sair. */
export function hideOnClose(win: BrowserWindow): void {
  win.on("close", (event) => {
    if (quitting || !tray) return;
    event.preventDefault();
    win.hide();
  });
}

export function destroyTray(): void {
  tray?.destroy();
  tray = null;
}
