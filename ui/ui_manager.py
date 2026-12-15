"""UIManager: owns the screens, the HUD and the assistance panel, and routes input.

It renders state and forwards player choices. It contains no game logic: when a
button is pressed it calls the callback the game manager gave it (README 12.7).
"""
from __future__ import annotations

from typing import Callable, List, Optional

from .hud import AIRISPanel, HUD, ResultsPanel
from .widgets import Notification, UIKit


class UIManager:
    def __init__(self, base, ctx):
        self.base = base
        self.ctx = ctx
        self.ui = UIKit(base)
        self.stack: List[object] = []
        self.hud = HUD(self.ui)
        self.hud.set_visible(False)
        self.airis = AIRISPanel(self.ui, on_option=ctx.airis_option,
                                on_close=ctx.close_airis,
                                on_execute_next=ctx.airis_execute_next,
                                on_execute_stop=ctx.airis_execute_stop)
        self.results = ResultsPanel(self.ui, on_close=ctx.close_results)
        self.notifications: List[Notification] = []
        self.mouse = (0.0, 0.0)
        self.hovered: Optional[object] = None

    # ------------------------------------------------------------------ proxies
    # Screens and widgets are built against the UIKit; the manager forwards the
    # few things they need so a screen can be handed either object.
    @property
    def screen_w(self) -> float:
        return self.ui.screen_w

    @property
    def screen_h(self) -> float:
        return self.ui.screen_h

    @property
    def fonts(self):
        return self.ui.fonts

    @property
    def root(self):
        return self.ui.root

    def tex(self, image):
        return self.ui.tex(image)

    def register(self, widget):
        return self.ui.register(widget)

    def next_sort(self):
        return self.ui.next_sort()

    @property
    def widgets(self):
        return self.ui.widgets

    # ------------------------------------------------------------------ screens
    def set_screen(self, screen) -> None:
        while self.stack:
            old = self.stack.pop()
            try:
                old.destroy()
            except Exception:
                pass
        if screen is not None:
            screen.build()
            self.stack.append(screen)
            if getattr(screen, "hides_hud", False):
                self.hud.set_visible(False)
                # a screen that covers the world owns the screen: no stale toast
                self.clear_notifications()
        self.sweep_widgets()

    def _owned_widgets(self):
        owned = set()
        collections = [getattr(self.hud, "widgets", []), getattr(self.airis, "widgets", []),
                       getattr(self.results, "widgets", []), getattr(self, "notifications", [])]
        for screen in self.stack:
            collections.append(getattr(screen, "widgets", []))
        for coll in collections:
            for widget in coll:
                owned.add(id(widget))
                for child in getattr(widget, "children", []):
                    owned.add(id(child))
        return owned

    def sweep_widgets(self) -> None:
        """Destroy every registered widget no live screen, HUD or panel owns.

        A widget whose owner forgot to destroy it used to keep painting over
        whatever came next, which put a finished screen's table on the ending.
        """
        owned = self._owned_widgets()
        for widget in list(self.ui.widgets):
            if id(widget) in owned:
                continue
            try:
                widget.destroy()
            except Exception:
                pass
            try:
                self.ui.widgets.remove(widget)
            except ValueError:
                pass

    def push(self, screen) -> None:
        if screen is not None:
            screen.build()
            self.stack.append(screen)
            if getattr(screen, "hides_hud", False):
                self.hud.set_visible(False)
                # a screen that covers the world owns the screen: no stale toast
                self.clear_notifications()
        self.sweep_widgets()

    def pop(self) -> None:
        if self.stack:
            screen = self.stack.pop()
            try:
                screen.destroy()
            except Exception:
                pass
            if not any(getattr(s, "hides_hud", False) for s in self.stack):
                self.hud.set_visible(True)

    @property
    def screen(self):
        return self.stack[-1] if self.stack else None

    def modal_open(self) -> bool:
        return bool(self.stack)

    # ------------------------------------------------------------------ hud
    def show_hud(self, visible: bool) -> None:
        self.hud.set_visible(visible)

    def show_airis(self, visible: bool) -> None:
        self.airis.set_visible(visible)
        if hasattr(self.hud, "set_status_plate_visible"):
            self.hud.set_status_plate_visible(not visible)

    def purge_stray_overlays(self) -> None:
        self.sweep_widgets()
        """Destroy full-screen panels left over from a screen that has closed."""
        owned = set(id(w) for w in getattr(self.hud, "widgets", []))
        for widget in list(self.ui.widgets):
            if id(widget) in owned or type(widget).__name__ != "Panel":
                continue
            if getattr(widget, "w", 0) < self.ui.screen_w * 0.9:
                continue
            if getattr(widget, "h", 0) < self.ui.screen_h * 0.9:
                continue
            try:
                widget.destroy()
                self.ui.widgets.remove(widget)
            except Exception:
                pass

    def clear_notifications(self) -> None:
        for note in list(getattr(self, "notifications", [])):
            try:
                note.destroy()
            except Exception:
                pass
        if hasattr(self, "notifications"):
            self.notifications = []

    def notify(self, text: str, colour: str = "text_ivory") -> None:
        # the toast lives on the hud; with the hud hidden there is nowhere for it to
        # belong, and it used to reappear on top of the splash screen
        if not getattr(self.hud, "visible", True):
            return
        note = Notification(self.ui, text, colour)
        self.notifications.append(note)
        if len(self.notifications) > 3:
            old = self.notifications.pop(0)
            old.destroy()

    # ------------------------------------------------------------------ input
    def key(self, name: str) -> bool:
        if self.results.visible:
            if name in ("escape", "enter", "return"):
                self.results.close()
                return True
            return True
        if self.screen is not None:
            return bool(self.screen.key(name))
        if self.airis.open:
            if name in ("f", "escape"):
                self.ctx.close_airis()
                return True
            if name in ("arrow_down",):
                self.airis.set_selected(self.airis.selected + 1)
                return True
            if name in ("arrow_up",):
                self.airis.set_selected(self.airis.selected - 1)
                return True
            if name in ("page_up", "page_down"):
                self.airis.scroll_steps(self.airis.steps_max * (-1 if name == "page_up" else 1))
                return True
            if name in ("enter", "return"):
                self.airis.activate_selected()
                return True
        return False

    def click(self, px: float, py: float) -> bool:
        if self.results.visible:
            self.results.close()
            return True
        if self.screen is not None:
            return bool(self.screen.click(px, py))
        if self.airis.open and self.airis.contains(px, py):
            return bool(self.airis.click(px, py))
        return False

    def hover(self, px: float, py: float) -> None:
        self.mouse = (px, py)
        if self.screen is not None:
            self.screen.hover(px, py)
        elif self.airis.open:
            self.airis.hover(px, py)

    # ------------------------------------------------------------------ frame
    def tick(self, dt: float) -> None:
        if self.screen is not None:
            self.screen.tick(dt)
        self.hud.tick(dt)
        alive = []
        for note in self.notifications:
            if note.tick(dt):
                alive.append(note)
        self.notifications = alive

    def destroy(self) -> None:
        while self.stack:
            self.pop()
        self.hud.destroy()
        self.airis.destroy()
        self.results.clear()
        self.ui.destroy_all()
