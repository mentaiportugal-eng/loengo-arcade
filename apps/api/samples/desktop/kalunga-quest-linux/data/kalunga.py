"""Kalunga Quest — jogo de exemplo para o launcher Loengo (Linux, Python 3 + GTK 4 do sistema).

Explora a savana, apanha as pedras de kalunga e foge dos espíritos do rio.
Setas/WASD para mover · Enter para recomeçar · Esc para sair.

Desenha com Gtk.Snapshot (GSK): não precisa de pycairo nem de python3-gi-cairo.
"""

import math
import random
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Graphene", "1.0")
gi.require_version("Gsk", "4.0")
gi.require_version("Pango", "1.0")
from gi.repository import Gdk, Gio, GLib, Graphene, Gsk, Gtk, Pango  # noqa: E402

W, H = 960, 600
HORIZON = H * 0.48
SPEED = 260.0  # px/s
ROUND_S = 60


def log(msg: str) -> None:
    print(msg, flush=True)  # vai para o log da sessão no launcher


def rgba(r: float, g: float, b: float, a: float = 1.0) -> Gdk.RGBA:
    color = Gdk.RGBA()
    color.red, color.green, color.blue, color.alpha = r, g, b, a
    return color


SKY_TOP, SKY_BOTTOM = (0.15, 0.08, 0.30), (0.88, 0.40, 0.18)
GROUND = rgba(0.42, 0.27, 0.13)
SUN = rgba(0.98, 0.80, 0.30)
TREE = rgba(0.10, 0.07, 0.05)
PLAYER = rgba(0.98, 0.75, 0.14)
GEM = rgba(0.13, 0.83, 0.93)
SPIRIT = rgba(0.58, 0.20, 0.92, 0.9)
EYE = rgba(1, 1, 1)
TEXT = rgba(1, 1, 1)
SHADE = rgba(0, 0, 0, 0.65)


class Game:
    def __init__(self) -> None:
        self.keys: set[str] = set()
        self.trees = [(90 + i * 195 + random.uniform(-30, 30), HORIZON) for i in range(5)]
        self.reset()

    def reset(self) -> None:
        self.x, self.y = W / 2, H * 0.75
        self.score = 0
        self.lives = 3
        self.time_left = float(ROUND_S)
        self.over = False
        self.invulnerable = 0.0
        self.gems = [self.random_point() for _ in range(5)]
        self.spirits = [[*self.random_point(), *self.random_velocity()] for _ in range(3)]
        log("nova ronda")

    @staticmethod
    def random_point() -> tuple[float, float]:
        return random.uniform(40, W - 40), random.uniform(HORIZON + 30, H - 30)

    @staticmethod
    def random_velocity() -> tuple[float, float]:
        angle = random.uniform(0, 2 * math.pi)
        return math.cos(angle) * 140, math.sin(angle) * 140

    def step(self, dt: float) -> None:
        if self.over:
            return
        dx = ("right" in self.keys) - ("left" in self.keys)
        dy = ("down" in self.keys) - ("up" in self.keys)
        self.x = min(max(self.x + dx * SPEED * dt, 20), W - 20)
        self.y = min(max(self.y + dy * SPEED * dt, HORIZON + 15), H - 20)

        for i, (gx, gy) in enumerate(self.gems):
            if math.hypot(gx - self.x, gy - self.y) < 26:
                self.score += 10
                self.gems[i] = self.random_point()
                if self.score % 50 == 0:  # cada 5 pedras, mais um espírito
                    self.spirits.append([*self.random_point(), *self.random_velocity()])

        self.invulnerable = max(0.0, self.invulnerable - dt)
        for s in self.spirits:
            s[0] += s[2] * dt
            s[1] += s[3] * dt
            if not 20 < s[0] < W - 20:
                s[2] *= -1
                s[0] = min(max(s[0], 20), W - 20)
            if not HORIZON + 15 < s[1] < H - 20:
                s[3] *= -1
                s[1] = min(max(s[1], HORIZON + 15), H - 20)
            if self.invulnerable == 0 and math.hypot(s[0] - self.x, s[1] - self.y) < 28:
                self.lives -= 1
                self.invulnerable = 1.5
                log(f"apanhado por um espírito, vidas: {self.lives}")

        self.time_left -= dt
        if self.lives <= 0 or self.time_left <= 0:
            self.over = True
            log(f"fim da ronda: {self.score} pontos")


class Canvas(Gtk.Widget):
    def __init__(self, game: Game) -> None:
        super().__init__()
        self.game = game
        self.set_size_request(W, H)
        self.set_focusable(True)

    # --- primitivas ---
    @staticmethod
    def rect(snap: Gtk.Snapshot, color: Gdk.RGBA, x: float, y: float, w: float, h: float) -> None:
        snap.append_color(color, Graphene.Rect().init(x, y, w, h))

    def circle(self, snap: Gtk.Snapshot, color: Gdk.RGBA, cx: float, cy: float, r: float) -> None:
        bounds = Graphene.Rect().init(cx - r, cy - r, 2 * r, 2 * r)
        clip = Gsk.RoundedRect()
        clip.init_from_rect(bounds, r)
        snap.push_rounded_clip(clip)
        snap.append_color(color, bounds)
        snap.pop()

    def diamond(
        self, snap: Gtk.Snapshot, color: Gdk.RGBA, cx: float, cy: float, size: float
    ) -> None:
        snap.save()
        snap.translate(Graphene.Point().init(cx, cy))
        snap.rotate(45)
        self.rect(snap, color, -size / 2, -size / 2, size, size)
        snap.restore()

    def text(
        self, snap: Gtk.Snapshot, msg: str, x: float, y: float, size: int, center: bool = False
    ) -> None:
        layout = self.create_pango_layout(msg)
        layout.set_font_description(Pango.FontDescription.from_string(f"Sans Bold {size}"))
        if center:
            width, _ = layout.get_pixel_size()
            x -= width / 2
        snap.save()
        snap.translate(Graphene.Point().init(x, y))
        snap.append_layout(layout, TEXT)
        snap.restore()

    # --- cena ---
    def do_snapshot(self, snap: Gtk.Snapshot) -> None:
        g = self.game
        bands = 24  # gradiente do céu em faixas (sem dependências extra)
        for i in range(bands):
            t = i / (bands - 1)
            color = rgba(*(a + (b - a) * t for a, b in zip(SKY_TOP, SKY_BOTTOM, strict=True)))
            self.rect(snap, color, 0, HORIZON * i / bands, W, HORIZON / bands + 1)
        self.circle(snap, SUN, W * 0.78, HORIZON - 30, 46)
        self.rect(snap, GROUND, 0, HORIZON, W, H - HORIZON)

        for tx, ty in g.trees:  # imbondeiros
            self.rect(snap, TREE, tx - 10, ty - 70, 20, 75)
            for ox, oy, r in ((-28, -80, 22), (0, -95, 26), (28, -80, 22)):
                self.circle(snap, TREE, tx + ox, ty + oy, r)

        for gx, gy in g.gems:
            self.diamond(snap, GEM, gx, gy, 15)

        for sx, sy, *_ in g.spirits:
            self.circle(snap, SPIRIT, sx, sy, 16)
            self.circle(snap, EYE, sx - 5, sy - 3, 3)
            self.circle(snap, EYE, sx + 5, sy - 3, 3)

        if not (g.invulnerable and int(g.invulnerable * 10) % 2):
            self.circle(snap, PLAYER, g.x, g.y, 15)

        hearts = "♥" * max(g.lives, 0)
        self.text(
            snap,
            f"Pontos: {g.score}    Vidas: {hearts}    Tempo: {max(0, int(g.time_left))}s",
            20,
            14,
            16,
        )
        self.text(snap, "Setas/WASD para mover · Esc para sair", 20, 44, 10)

        if g.over:
            self.rect(snap, SHADE, 0, 0, W, H)
            self.text(snap, "Fim da ronda!", W / 2, H / 2 - 60, 36, center=True)
            self.text(
                snap,
                f"{g.score} pontos · Enter para jogar outra vez",
                W / 2,
                H / 2 + 6,
                18,
                center=True,
            )


KEYMAP = {
    "Left": "left",
    "a": "left",
    "A": "left",
    "Right": "right",
    "d": "right",
    "D": "right",
    "Up": "up",
    "w": "up",
    "W": "up",
    "Down": "down",
    "s": "down",
    "S": "down",
}


def main() -> int:
    game = Game()
    app = Gtk.Application(
        application_id="ao.loengo.KalungaQuest", flags=Gio.ApplicationFlags.NON_UNIQUE
    )

    def activate(application: Gtk.Application) -> None:
        win = Gtk.ApplicationWindow(application=application, title="Kalunga Quest")
        win.set_default_size(W, H)
        win.set_resizable(False)
        canvas = Canvas(game)
        win.set_child(canvas)

        keys = Gtk.EventControllerKey()

        def pressed(_c, keyval, _code, _state) -> bool:  # type: ignore[no-untyped-def]
            name = Gdk.keyval_name(keyval) or ""
            if name == "Escape":
                win.close()
            elif name in ("Return", "KP_Enter") and game.over:
                game.reset()
            elif name in KEYMAP:
                game.keys.add(KEYMAP[name])
            return True

        def released(_c, keyval, _code, _state) -> None:  # type: ignore[no-untyped-def]
            game.keys.discard(KEYMAP.get(Gdk.keyval_name(keyval) or "", ""))

        keys.connect("key-pressed", pressed)
        keys.connect("key-released", released)
        win.add_controller(keys)

        last = [GLib.get_monotonic_time()]

        def tick() -> bool:
            now = GLib.get_monotonic_time()
            game.step(min((now - last[0]) / 1e6, 0.05))
            last[0] = now
            canvas.queue_draw()
            return True

        GLib.timeout_add(16, tick)
        win.present()
        canvas.grab_focus()
        log("janela aberta")

    app.connect("activate", activate)
    status = app.run([sys.argv[0]])
    log(f"janela fechada ({game.score} pontos)")
    return status


if __name__ == "__main__":
    sys.exit(main())
