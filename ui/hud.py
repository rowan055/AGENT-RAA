"""In-game interfaces: the HUD, the interaction prompt and the A.I.R.I.S. panel.

These three live on top of gameplay and never replace the 3D view (INTERFACE 4).
Every value they show is read from the puzzle system or from a real search result.
"""
from __future__ import annotations

from typing import Callable, Dict, List, Optional, Sequence

from direct.gui.OnscreenText import OnscreenText
from panda3d.core import TextNode

from . import theme
from .widgets import Button, Image, Label, Notification, Panel, PipRow, Table, Widget, UIKit

ROMAN = {1: "I", 2: "II", 3: "III"}


class HUD:
    """Top band, objective plate, interaction region and A.I.R.I.S. plate."""

    def __init__(self, ui: UIKit):
        self.ui = ui
        self.visible = True
        self.widgets: List[Widget] = []
        self._build()

    def _build(self) -> None:
        ui = self.ui
        w, h = ui.screen_w, ui.screen_h
        self.era_plate = Panel(ui, 64, 64, 320, 56, "sunken", alpha=255)
        self.era_label = Label(ui, "ERA I", 80, 78, theme.TYPE_SCALE["label"], "accent_gold")
        self.era_name = Label(ui, "Awakening of the Agent", 80, 96, theme.TYPE_SCALE["hud_value"], "text_ivory")
        self.room_plate = Panel(ui, 64, 128, 320, 34, "sunken", alpha=255)
        self.room_name = Label(ui, "", 80, 138, theme.TYPE_SCALE["body_s"], "text_sandstone")

        # light shards: the running total the reward engine pays every turn
        self.shard_plate = Panel(ui, 64, 172, 320, 52, "sunken", alpha=255)
        self.shard_title = Label(ui, "LIGHT", 80, 180, theme.TYPE_SCALE["label"], "text_sandstone")
        self.shard_value = Label(ui, "0", 80, 196, theme.TYPE_SCALE["metric"], "accent_gold", font="mono")
        self.shard_streak = Label(ui, "streak 0", 368, 186, theme.TYPE_SCALE["micro"],
                                  "text_sandstone", align="right")
        self.gain_label = Label(ui, "", 236, 198, theme.TYPE_SCALE["body_s"], "state_green")
        self.gain_life = 0.0
        self.gain_label.set_visible(False)

        # the ontology, shown as it is read from the model, never as decoration
        onto_h = 176
        onto_top = h - 152 - onto_h
        self.onto_plate = Panel(ui, w - 324, onto_top, 260, onto_h, "sunken", alpha=255)
        self.onto_title = Label(ui, "ONTOLOGY", w - 308, onto_top + 12,
                                theme.TYPE_SCALE["label"], "accent_gold")
        self.onto_lines = []
        for i in range(4):
            self.onto_lines.append(Label(ui, "", w - 308, onto_top + 34 + i * 20,
                                         theme.TYPE_SCALE["micro"], "text_sandstone",
                                         wrap=244, lines=1))
        self.onto_footer = Label(ui, "", w - 308, onto_top + 120, theme.TYPE_SCALE["micro"],
                                 "accent_teal", wrap=244, lines=2)

        # A.I.R.I.S. speaking on the play surface: one line, replaced as the room changes
        self.voice_plate = Panel(ui, w / 2 - 386, 42, 772, 62, "sunken", alpha=232)
        self.airis_line = Label(ui, "", w / 2.0, 60, theme.TYPE_SCALE["body_m"],
                                "accent_teal", align="center", wrap=740, lines=2)
        self.airis_line.set_visible(False)

        from PIL import Image as Bitmap
        self.caption = Image(ui, Bitmap.new("RGBA", (4, 4)), w/2-365, 50, 730, 46)
        self.has_caption = self.in_room = False
        self.view_button = Button(ui, "Map   [Tab]", 64, 238, 320, 46, on_activate=None)
        self.angle_button = Button(ui, "Close view   [C]", 64, 294, 320, 44, on_activate=None)
        self.ask_button = Button(ui, "Ask about room   [Q]", w-324, 397, 260, 46, on_activate=None)
        self.read_plan = Button(ui, "Hear solution   [V]", w-324, 452, 260, 46, on_activate=None)
        self.ranking = [Panel(ui, w-324, 146, 260, 220, "sunken", alpha=246),
                        Label(ui, "CAT'S PICK", w-306, 163, 15, "accent_gold"),
                        Label(ui, "Moves   Nodes", w-80, 163, 15, "text_sandstone", align="right")]
        self.rows = []
        for i in range(4):
            y = 196 + i*32
            labels = [Label(ui, "", w-offset, y, 17, "text_ivory", align=align)
                      for offset, align in ((306, "left"), (154, "right"), (84, "right"))]
            self.rows.append(labels)
            self.ranking.extend(labels)
        self.detail = Label(ui, "", w-306, 330, 14, "accent_gold")
        self.ranking.extend([self.detail, self.read_plan, self.ask_button])
        self.progress_plate = Panel(ui, w - 384, 64, 320, 56, "sunken", alpha=255)
        self.pips = PipRow(ui, w - 224, 84, 5, 0, 0)
        self.progress_text = Label(ui, "0 of 5", w - 80, 78, theme.TYPE_SCALE["micro"],
                                   "text_sandstone", align="right")
        self.progress_title = Label(ui, "ROOMS", w - 368, 78, theme.TYPE_SCALE["label"], "text_sandstone")

        self.objective_plate = Panel(ui, 64, h - 201, 360, 141, "sunken", alpha=245)
        self.objective = Label(ui, "", 80, h - 183, theme.TYPE_SCALE["hud_value"], "text_ivory",
                               wrap=328, lines=4)
        self.objective_h = 72
        self.symbols = Label(ui, "", 80, h - 104, theme.TYPE_SCALE["hud_value"], "state_amber")
        self.status_line = Label(ui, "", 80, h - 78, theme.TYPE_SCALE["micro"], "text_sandstone")

        self.prompt_plate = Panel(ui, w / 2.0 - 220, h - 146, 440, 62, "sunken", alpha=245)
        self.prompt = Label(ui, "", w / 2.0, h - 132, theme.TYPE_SCALE["hud_value"], "text_ivory",
                            align="center")
        self.prompt_target = Label(ui, "", w / 2.0, h - 110, theme.TYPE_SCALE["body_s"],
                                   "text_sandstone", align="center")
        self._prompt_state = ("", "")
        self.prompt_plate.set_visible(False)
        self.prompt.set_visible(False)
        self.prompt_target.set_visible(False)

        self.airis_plate = Panel(ui, w - 324, h - 132, 260, 68, "sunken", alpha=255)
        self.airis_icon = Image(ui, theme.icon_image("cat", 24, "accent_teal"), w - 312, h - 108, 24, 24)
        self.airis_label = Label(ui, "A.I.R.I.S.", w - 278, h - 104, theme.TYPE_SCALE["label"], "text_sandstone")
        self.airis_hint = Label(ui, "[F] Assist   [H] Hint", w - 278, h - 86, theme.TYPE_SCALE["micro"], "text_sandstone")
        self.airis_status = Label(ui, "Idle", w - 80, h - 104, theme.TYPE_SCALE["micro"],
                                  "accent_teal", align="right")
        self.cat_step = Button(ui, "Cat move   [Space]", w - 324, h - 390, 260, 46,
                               on_activate=None, kind="primary")
        self.cat_caption = Label(ui, "", w * .154, h * .62, theme.TYPE_SCALE["body_m"],
                                 "accent_gold", align="center")

        self.controls_plate = Panel(ui, w / 2 - 390, h - 58, 780, 40, "sunken", alpha=245)
        self.control_strip = Label(ui, "", w / 2, h - 46, theme.TYPE_SCALE["body_s"],
                                   "text_ivory", align="center")

        self.widgets = [self.era_plate, self.era_label, self.era_name, self.room_plate, self.room_name,
                        self.progress_plate, self.pips, self.progress_text, self.progress_title,
                        self.objective_plate, self.objective, self.symbols, self.status_line,
                        self.prompt_plate, self.prompt, self.prompt_target,
                        self.airis_plate, self.airis_icon, self.airis_label, self.airis_hint,
                        self.airis_status, self.control_strip,
                        self.shard_plate, self.shard_title, self.shard_value, self.shard_streak,
                        self.gain_label, self.onto_plate, self.onto_title, self.onto_footer,
                        self.voice_plate, self.airis_line, self.controls_plate, self.cat_step,
                        self.cat_caption, self.caption, self.view_button, self.angle_button] + self.onto_lines + self.ranking

    def set_ranking(self, results, chosen):
        ranked = sorted(results.values(), key=lambda r: (not r.found, len(r.actions),
                                                         r.nodes_explored, r.algorithm != chosen))
        for row, r in zip(self.rows, ranked):
            selected = r.algorithm == chosen
            for label, value in zip(row, [("> " if selected else "") + r.algorithm,
                                          str(len(r.actions)) if r.found else "-", str(r.nodes_explored)]):
                label.set_text(value)
                label.set_colour("accent_teal" if selected else "text_sandstone")
        self.detail.set_text({"BFS":"Search by depth", "A*":"Cost + estimated moves",
                              "Greedy":"Estimated moves only", "DFS":"One branch at a time"}[chosen])

    def set_caption(self, path):
        from PIL import Image as Bitmap
        with Bitmap.open(path) as img:
            self.caption.set_image(img)
        self.has_caption = True
        self.airis_line.set_visible(False)
        self.caption.set_visible(self.visible)

    def set_controls(self, mode, overhead):
        self.view_button.set_label("Back to 3D   [Tab]" if overhead else "Map   [Tab]")
        self.in_room = mode == "room"
        for item in self.ranking:
            item.set_visible(self.visible and self.in_room)
        caption = "Click me to enter!" if mode == "hall" else "Click me to play one move!"
        self.cat_caption.set_text(caption if overhead else "")
        self.cat_step.set_label("Next room   [Space]" if mode == "hall" else "Cat move   [Space]")
        self.airis_hint.set_text("[F] Map   [H] Next door" if mode == "hall" else "[F] Assist   [H] Hint")
        if mode == "hall":
            text = ("WASD  Move     E  Enter     Click a door     ENTER  Next room     TAB  Back" if overhead else
                    "WASD  Move     E  Enter door     ENTER  Next room     TAB  Map     ESC  Pause")
        elif overhead:
            text = "WASD  Move     E  Use     Click a mirror or symbol     Space  Cat move     TAB  Back"
        else:
            text = "WASD  Move    C  Camera    E  Use    Q  Room    H  Hint map    Space  Cat    F  Assist"
        self.control_strip.set_text(text)

    # ------------------------------------------------------------------ updates
    def set_room(self, era: int, era_name: str, room_name: str) -> None:
        self.era_label.set_text("ERA %s" % ROMAN.get(era, era))
        self.era_name.set_text(era_name)
        self.room_name.set_text(room_name)

    def set_progress(self, completed: int, total: int = 5, current: int = -1) -> None:
        self.pips.set(completed, current, total)
        self.progress_text.set_text("%d of %d" % (completed, total))

    def set_status(self, status: Dict[str, object]) -> None:
        self.objective.set_text_budget(str(status.get("objective") or ""), self.objective_h)
        active = status.get("symbols_active", 0)
        required = status.get("symbols_required", 0)
        self.symbols.set_text("Symbols %d of %d" % (active, required) if required else "Choose a door")
        self.symbols.set_colour("state_green" if active >= required and required else "state_amber")
        path = "Path connected" if status.get("path_connected") else "Path incomplete"
        self.status_line.set_text("%s  -  %s" % (status.get("status_text", ""), path)
                                  if required else "Press ENTER for the next room")

    def set_prompt(self, action: str, target: str = "") -> None:
        self._prompt_state = (action, target)
        if not self.visible:
            return
        if not action:
            for w in (self.prompt_plate, self.prompt, self.prompt_target):
                w.set_visible(False)
            return
        self.prompt_plate.set_visible(True)
        self.prompt.set_visible(True)
        self.prompt.set_text(action)
        if target:
            self.prompt_target.set_visible(True)
            self.prompt_target.set_text(target)
        else:
            self.prompt_target.set_visible(False)

    def set_status_plate_visible(self, visible: bool) -> None:
        for item in self.ranking:
            item.set_visible(visible and self.visible and self.in_room)
        for widget in (self.airis_plate, self.airis_icon, self.airis_label,
                       self.airis_hint, self.airis_status, self.onto_plate,
                       self.onto_title, self.onto_footer, self.cat_step, *self.onto_lines):
            widget.set_visible(visible and self.visible)

    def set_airis_state(self, state: str) -> None:
        self.airis_status.set_text(state)

    # ------------------------------------------------------------------ rewards
    def set_shards(self, total: int, streak: int = 0) -> None:
        self.shard_value.set_text("{:,}".format(int(total)))
        self.shard_streak.set_text("streak %d" % int(streak))

    def flash_gain(self, amount: int) -> None:
        """A short '+N' beside the counter, so a paid move is visible as it happens."""
        self.gain_label.set_text("+%d" % int(amount))
        self.gain_label.set_colour("state_green" if amount >= 5 else "accent_gold")
        self.gain_label.set_visible(True)
        self.gain_life = 1.3

    # ------------------------------------------------------------------ ontology + voice
    def set_ontology(self, lines: Sequence[str], footer: str = "") -> None:
        for i, label in enumerate(self.onto_lines):
            label.set_text(lines[i] if i < len(lines) else "")
        self.onto_footer.set_text(footer)

    def set_airis_line(self, text: str) -> None:
        self.has_caption = False
        self.caption.set_visible(False)
        self.airis_line.set_text(text or "")
        self.airis_line.set_visible(bool(text) and self.visible)

    def set_visible(self, visible: bool) -> None:
        self.visible = visible
        for w in self.widgets:
            w.set_visible(visible)
        if visible:
            self.caption.set_visible(self.has_caption)
            self.airis_line.set_visible(not self.has_caption)
            for item in self.ranking:
                item.set_visible(self.in_room)
            action, target = self._prompt_state
            self.set_prompt(action, target)

    def tick(self, dt: float) -> None:
        if self.gain_life > 0:
            self.gain_life -= dt
            if self.gain_life <= 0:
                self.gain_label.set_visible(False)

    def destroy(self) -> None:
        for w in self.widgets:
            w.destroy()
        self.widgets = []


class AIRISPanel:
    """The assistance interface: a readout of a real search, not a chat window."""

    OPTIONS = ("Request Hint", "Suggest Next Move", "Show Full Solution",
               "Execute Step by Step", "Automatic Execution")

    def __init__(self, ui: UIKit, on_option: Callable[[int], None], on_close: Callable[[], None],
                 on_execute_next: Callable[[], None], on_execute_stop: Callable[[], None]):
        self.ui = ui
        self.on_option = on_option
        self.on_close = on_close
        self.on_execute_next = on_execute_next
        self.on_execute_stop = on_execute_stop
        self.widgets: List[Widget] = []
        self.buttons: List[Button] = []
        self.open = False
        self.selected = 0
        self.steps: List[Label] = []
        self.step_lines: Sequence[str] = ()
        self.step_current = -1
        self.step_offset = 0
        self._build()

    def _build(self) -> None:
        ui = self.ui
        w, h = ui.screen_w, ui.screen_h
        panel_w = 420
        x = w - panel_w - 64
        y = 136
        panel_h = h - 192
        self.panel = Panel(ui, x, y, panel_w, panel_h, "raised", accent="accent_teal_dim", corner_marks=True)
        self.panel_x, self.panel_y, self.panel_w, self.panel_h = x, y, panel_w, panel_h
        self.header_icon = Image(ui, theme.airis_form(1, 40), x + 24, y + 18, 44, 44)
        self.header = Label(ui, "A.I.R.I.S.", x + 76, y + 28, theme.TYPE_SCALE["heading_s"], "text_ivory",
                            font="display")
        self.status = Label(ui, "Idle", x + 76, y + 54, theme.TYPE_SCALE["body_s"], "text_sandstone")

        # The panel stacks its blocks downward, so a longer analysis pushes the
        # metrics, the options and the solution down instead of landing on them.
        self.analysis_title = Label(ui, "PUZZLE ANALYSIS", x + 24, y + 96, theme.TYPE_SCALE["label"],
                                    "accent_gold")
        self.analysis = Label(ui, "", x + 24, y + 112, theme.TYPE_SCALE["body_s"], "text_ivory",
                              wrap=panel_w - 48)
        self.analysis_y = y + 112
        self.analysis_h = 88
        metrics_y = self.analysis_y + self.analysis_h + 6
        self.metrics = Label(ui, "", x + 24, metrics_y, theme.TYPE_SCALE["metric"], "text_ivory", font="mono")

        options_y = metrics_y + 48
        self.options_title = Label(ui, "ASSISTANCE", x + 24, options_y, theme.TYPE_SCALE["label"],
                                   "accent_gold")
        for i, name in enumerate(self.OPTIONS):
            btn = Button(ui, name, x + 24, options_y + 24 + i * 40, panel_w - 48, 36,
                         on_activate=(lambda idx=i: self.on_option(idx)), kind="secondary")
            self.buttons.append(btn)
        solution_y = options_y + 24 + len(self.OPTIONS) * 40 + 4
        self.solution_title = Label(ui, "SOLUTION", x + 24, solution_y, theme.TYPE_SCALE["label"],
                                    "accent_gold")
        self.solution = Label(ui, "", x + 24, solution_y + 22, theme.TYPE_SCALE["body_s"], "text_ivory",
                              wrap=panel_w - 48, lines=2)
        self.steps_y = solution_y + 60
        self.steps_max = max(1, int((panel_h - (self.steps_y - y) - 44) / 20))

        self.footer = Label(ui, "F  Close      ESC  Close", x + 24, y + panel_h - 26,
                            theme.TYPE_SCALE["micro"], "text_sandstone")
        self.widgets = [self.panel, self.header_icon, self.header, self.status, self.analysis_title,
                        self.analysis, self.metrics, self.options_title, self.solution_title,
                        self.solution, self.footer] + self.buttons
        self.set_visible(False)

    # ------------------------------------------------------------------ content
    def set_era(self, era: int) -> None:
        """Swap the intelligence's face for the era being played."""
        self.header_icon.set_image(theme.airis_form(int(era), 40))

    def set_visible(self, visible: bool) -> None:
        self.open = visible
        for wdg in self.widgets:
            wdg.set_visible(visible)
        for lab in self.steps:
            lab.set_visible(visible)

    def show_report(self, report, objective: str, state_summary: str) -> None:
        self.analysis.set_text_budget("%s Objective: %s" % (state_summary, objective),
                                      self.analysis_h)
        if report is None:
            self.status.set_text("No search yet")
            self.metrics.set_text("")
            self.solution.set_text("")
            return
        result = report.result
        if result.found:
            self.status.set_text("Solution found")
            self.metrics.set_text("%s   %d states   %d actions" % (result.algorithm,
                                                                 result.nodes_explored, result.cost))
        else:
            self.status.set_text("Search ended without a plan")
            self.metrics.set_text("%s   %d states" % (result.algorithm, result.nodes_explored))

    def set_solution_text(self, text: str) -> None:
        self.solution.set_text(text)

    def set_status_text(self, text: str) -> None:
        self.status.set_text(text)

    def set_steps(self, lines: Sequence[str], current: int = -1) -> None:
        self.step_lines = tuple(lines)
        self.step_current = current
        self.step_offset = max(0, current - self.steps_max + 1)
        self.scroll_steps(0)

    def scroll_steps(self, direction: int) -> None:
        last_offset = max(0, len(self.step_lines) - self.steps_max)
        offset = min(last_offset, max(0, self.step_offset + direction))
        if direction and offset == self.step_offset:
            return
        self.step_offset = offset
        for lab in self.steps:
            lab.destroy()
        self.steps = []
        shown = self.step_lines[offset:offset + self.steps_max]
        for i, line in enumerate(shown):
            index = offset + i
            colour = ("state_green" if index < self.step_current else
                      "accent_gold" if index == self.step_current else "text_sandstone")
            lab = Label(self.ui, line, self.panel_x + 24, self.steps_y + i * 20,
                        theme.TYPE_SCALE["micro"], colour, wrap=self.panel_w - 48, lines=1)
            lab.set_visible(self.open)
            self.steps.append(lab)
        footer = "F / ESC  Close"
        if last_offset:
            footer += "    Scroll steps    %d-%d / %d" % (offset + 1, offset + len(shown), len(self.step_lines))
        self.footer.set_text(footer)

    def set_selected(self, index: int) -> None:
        self.selected = index % len(self.buttons)
        for i, btn in enumerate(self.buttons):
            btn.set_selected(i == self.selected)

    def activate_selected(self) -> None:
        self.buttons[self.selected].release()

    def set_options_enabled(self, enabled: bool, reason: str = "") -> None:
        for btn in self.buttons:
            btn.set_enabled(enabled, reason)

    def contains(self, px: float, py: float) -> bool:
        return self.panel.x <= px <= self.panel.x + self.panel.w and self.panel.y <= py <= self.panel.y + self.panel.h

    def click(self, px: float, py: float) -> bool:
        for index, btn in enumerate(self.buttons):
            if btn.contains(px, py):
                self.set_selected(index)
                btn.release()
                return True
        return False

    def hover(self, px: float, py: float) -> None:
        for btn in self.buttons:
            btn.hover(btn.contains(px, py))

    def destroy(self) -> None:
        for wdg in self.widgets:
            wdg.destroy()
        for lab in self.steps:
            lab.destroy()


class ResultsPanel:
    """Search metrics, shown as a table with a factual comparison line."""

    def __init__(self, ui: UIKit, on_close: Callable[[], None]):
        self.ui = ui
        self.on_close = on_close
        self.widgets: List[Widget] = []
        self.rows: List[Table] = []
        self.visible = False

    def show(self, result, comparison: str = "", extra_rows: Optional[Sequence[tuple]] = None) -> None:
        self.clear()
        ui = self.ui
        w, h = ui.screen_w, ui.screen_h
        panel_w, panel_h = 640, 490
        x, y = (w - panel_w) / 2.0, (h - panel_h) / 2.0
        self.widgets.append(Panel(ui, x, y, panel_w, panel_h, "raised", accent="accent_teal_dim",
                                  corner_marks=True))
        self.widgets.append(Label(ui, "Search Results", x + 24, y + 28, theme.TYPE_SCALE["heading_s"],
                                  "accent_gold", font="display"))
        rows = list(result.metric_rows()) if result is not None else []
        if extra_rows:
            rows.extend(extra_rows)
        self.rows.append(Table(ui, rows, x + 24, y + 80, panel_w - 48, 34))
        note = comparison or (result.summary_line() if result is not None else "")
        self.widgets.append(Label(ui, note, x + 24, y + 312, theme.TYPE_SCALE["body_s"],
                                  "text_sandstone", wrap=panel_w - 48, lines=3))
        self.widgets.append(Label(
            ui, "Solution cost counts actions. Nodes explored counts states expanded. "
                "A fast search can read as 0.0 ms at this display's precision.",
            x + 24, y + 404, theme.TYPE_SCALE["micro"], "text_sandstone", wrap=panel_w - 48, lines=2))
        close = Button(ui, "Close", x + panel_w - 168, y + panel_h - 64, 144, 44,
                       on_activate=self.close, kind="primary")
        self.widgets.append(close)
        for wdg in self.widgets:
            wdg.set_visible(True)
        self.visible = True

    def close(self) -> None:
        self.clear()
        self.visible = False
        if self.on_close:
            self.on_close()

    def clear(self) -> None:
        for wdg in self.widgets:
            wdg.destroy()
        for row in self.rows:
            row.destroy()
        self.widgets = []
        self.rows = []
