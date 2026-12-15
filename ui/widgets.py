"""Interface widgets: panels, labels, buttons, sliders, pip rows and tables.

Widgets are built on Panda3D's DirectGui in pixel coordinates (base.pixel2d), so
every layout number in the game is a reference-resolution pixel value from
INTERFACE.md's 1920x1080 grid, measured from the top-left corner. A widget renders
state and forwards a callback; it holds no game logic (README 12.7).
"""
from __future__ import annotations

import os
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from direct.gui.DirectGui import DGG
from direct.gui.DirectGui import DirectFrame
from direct.gui.DirectGui import DirectLabel
from direct.gui.OnscreenImage import OnscreenImage
from panda3d.core import Filename, PNMImage, TextNode, Texture

from . import theme

_ALIGN = {"left": TextNode.ALeft, "center": TextNode.ACenter, "right": TextNode.ARight}


class UIKit:
    """Owns the pixel-space root, the fonts and the texture cache."""

    def __init__(self, base):
        self.base = base
        # A layout root in reference pixels with the origin at the top-left and y
        # growing downward, which is the space INTERFACE.md's grid is written in.
        self.screen_w = base.win.getXSize()
        self.screen_h = base.win.getYSize()
        self.root = base.render2d.attachNewNode("ui_root")
        self.root.setScale(2.0 / float(self.screen_w), 1, 2.0 / float(self.screen_h))
        self.root.setPos(-1, 0, 1)
        self.fonts: Dict[str, object] = {}
        for kind in ("display", "body", "body_bold", "mono"):
            font = base.loader.loadFont(Filename.fromOsSpecific(theme.font_path(kind)).getFullpath())
            if font is not None:
                font.setPixelsPerUnit(96)
            self.fonts[kind] = font
        self._tex_cache: Dict[int, Texture] = {}
        self._tmp_dir = None
        self.widgets: List["Widget"] = []
        self._sort = 0

    # ------------------------------------------------------------------ textures
    def tex(self, image) -> Texture:
        # Keyed by content, not by id(): Python reuses object ids, which handed
        # one widget's texture to another and drew opaque black button fills.
        import hashlib
        rgba = image.convert("RGBA")
        key = hashlib.sha1(rgba.tobytes()).hexdigest()[:16]
        if key in self._tex_cache:
            return self._tex_cache[key]
        import tempfile
        if self._tmp_dir is None:
            self._tmp_dir = tempfile.mkdtemp(prefix="agentraa_ui_")
        path = os.path.join(self._tmp_dir, "ui_%s.png" % key)
        rgba.save(path)
        pnm = PNMImage()
        pnm.read(Filename.fromOsSpecific(path))
        tex = Texture("ui_%s" % key)
        tex.load(pnm)
        tex.setMagfilter(Texture.FTLinear)
        tex.setMinfilter(Texture.FTLinear)
        self._tex_cache[key] = tex
        return tex

    def next_sort(self) -> int:
        self._sort += 1
        return self._sort

    def register(self, widget: "Widget") -> "Widget":
        self.widgets.append(widget)
        return widget

    def destroy_all(self) -> None:
        for w in list(self.widgets):
            w.destroy()
        self.widgets = []


class Widget:
    def __init__(self, ui: UIKit):
        self.ui = ui
        self.nodes: List[object] = []
        self.children: List["Widget"] = []
        self._bins: Dict[int, int] = {}
        self.visible = True
        ui.register(self)

    def adopt(self, *children: "Widget") -> None:
        """Take ownership of child widgets so show/hide/destroy reach them."""
        for child in children:
            self.children.append(child)
            registry = getattr(self.ui, "widgets", None)
            if registry is not None and child in registry:
                registry.remove(child)

    def _add(self, node):
        # Explicit draw order for every UI node: creation order decides what sits
        # on top, so a panel can never cover a caption built after it.
        sort = self.ui.next_sort()
        node.setBin("fixed", sort)
        self._bins[id(node)] = sort
        self.nodes.append(node)
        return node

    def _restack(self, node) -> None:
        """Re-apply a node's draw order.

        OnscreenImage.setImage drops the node's bin, which silently sent a button
        fill behind the panel it sits on and left the caption floating on its own.
        """
        sort = self._bins.get(id(node))
        if sort is not None:
            node.setBin("fixed", sort)

    def destroy(self) -> None:
        for child in self.children:
            child.destroy()
        self.children = []
        for n in self.nodes:
            try:
                n.destroy()
            except Exception:
                try:
                    n.removeNode()
                except Exception:
                    pass
        self.nodes = []

    def set_visible(self, visible: bool) -> None:
        self.visible = visible
        for child in self.children:
            child.set_visible(visible)
        for n in self.nodes:
            if visible:
                n.show()
            else:
                n.hide()


class Panel(Widget):
    """A filled rectangle with an inlaid border, drawn from a generated texture."""

    def __init__(self, ui: UIKit, x: float, y: float, w: float, h: float, style: str = "raised",
                 accent: str = "border_bronze", corner_marks: bool = False, alpha: Optional[int] = None):
        Widget.__init__(self, ui)
        img = theme.panel_image(int(w), int(h), style, accent, corner_marks)
        if alpha is not None:
            img = img.copy()
            channel = img.getchannel("A")
            if alpha >= 250:
                # full opacity means the plate is solid: stretch its own alpha to the
                # top so nothing behind it can read through, corners included
                # the border is already fully opaque, so stretching by the peak would
                # be a no-op: force every covered pixel solid and leave the cut corners clear
                img.putalpha(channel.point(lambda a: 255 if a > 0 else 0))
            else:
                img.putalpha(channel.point(lambda a: int(a * alpha / 255.0)))
        self.w, self.h = w, h
        self.x, self.y = x, y
        self.node = self._add(OnscreenImage(
            image=ui.tex(img), parent=ui.root,
            pos=(x + w / 2.0, 0, -(y + h / 2.0)), scale=(w / 2.0, 1, h / 2.0)))
        self.node.setTransparency(True)


def wrap_text(text: str, size: float, width: float, font: str = "body") -> str:
    """Not used for layout any more: Panda wraps in text units, see Label."""
    return text


class Label(Widget):
    def __init__(self, ui: UIKit, text: str, x: float, y: float, size: int = 17,
                 colour: str = "text_ivory", align: str = "left", font: str = "body",
                 shadow: bool = True, wrap: Optional[float] = None, lines: int = 0,
                 fit: bool = False):
        Widget.__init__(self, ui)
        self.x, self.y, self.size = x, y, size
        self.font_kind = font
        self.wrap = wrap
        self.max_lines = lines
        self.fit = fit
        self.raw_text = text
        self.node = self._add(DirectLabel(
            text=self._fit(text), parent=ui.root, text_font=ui.fonts.get(font),
            text_fg=theme.pcol(colour), text_align=_ALIGN.get(align, TextNode.ALeft),
            text_shadow=theme.pcol("bg_obsidian", 0.82) if shadow else None,
            text_scale=size, relief=None, pos=(x, 0, -y)))
        if fit:
            self._shrink()
        else:
            self._apply_wrap()
        self._align_top()

    def _fit(self, text: str) -> str:
        """Trim to the line budget with an ellipsis. Panda does the wrapping."""
        text = str(text)
        if self.max_lines:
            rows = text.split("\n")
            if len(rows) > self.max_lines:
                rows = rows[:self.max_lines]
                rows[-1] = rows[-1].rstrip(" .") + " ..."
                text = "\n".join(rows)
        return text

    def _align_top(self) -> None:
        """Treat y as the top of the ink. Panda puts the label origin on the text
        baseline, which drew every caption a line higher than the layout asked."""
        b = self.node.getBounds()
        self.node.setZ(-self.y - b[3])

    def _apply_wrap(self) -> None:
        # Panda measures wordwrap in text units, so a pixel width is divided by the
        # text scale. Without this the wrap value is read as a huge pixel width.
        self.node["text_wordwrap"] = (self.wrap / float(self.size)) if self.wrap else 0

    def _shrink(self) -> None:
        """Fit a one-line heading: measure it unwrapped and step the size down."""
        if not self.wrap:
            return
        self.node["text_wordwrap"] = 0
        size = self.size
        while size > 9:
            self.node["text_scale"] = size
            if self.width() <= self.wrap:
                break
            size -= 1
        self.size = size

    def width(self) -> float:
        b = self.node.getBounds()
        return max(0.0, b[1] - b[0])

    def line_height(self) -> float:
        return self.size * 1.42

    def height(self) -> float:
        b = self.node.getBounds()
        return max(self.line_height(), -(b[2]) + b[3])

    def set_text_budget(self, text: str, max_height: float) -> None:
        """Set text, trimming whole words until it fits the height the layout allows."""
        self.raw_text = text
        self.node["text"] = str(text)
        self._apply_wrap()
        if self.height() <= max_height:
            self._align_top()
            return
        words = str(text).split()
        lo, hi = 0, len(words)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            self.node["text"] = " ".join(words[:mid]).rstrip(",.;") + " ..."
            # assigning text clears the node's wordwrap, so put it back before the
            # height is measured or every line measures as one long line
            self._apply_wrap()
            if self.height() <= max_height:
                lo = mid
            else:
                hi = mid - 1
        self.node["text"] = (" ".join(words[:lo]).rstrip(",.;") + " ...") if lo else ""
        self._align_top()

    def set_text(self, text: str) -> None:
        # the HUD re-states its prompt every frame; re-laying out identical text
        # costs a tight-bounds pass and a geometry rebuild, so skip it
        if text == getattr(self, "_shown_text", None):
            return
        self._shown_text = text
        self.raw_text = text
        self.node["text"] = self._fit(text)
        self._apply_wrap()
        self._align_top()

    def set_colour(self, colour: str) -> None:
        self.node["text_fg"] = theme.pcol(colour)


class Image(Widget):
    def __init__(self, ui: UIKit, image, x: float, y: float, w: float, h: float):
        Widget.__init__(self, ui)
        self.node = self._add(OnscreenImage(
            image=ui.tex(image), parent=ui.root,
            pos=(x + w / 2.0, 0, -(y + h / 2.0)), scale=(w / 2.0, 1, h / 2.0)))
        self.node.setTransparency(True)
        self.x, self.y, self.w, self.h = x, y, w, h

    def set_image(self, image) -> None:
        self.node.setImage(self.ui.tex(image))
        self.node.setTransparency(True)
        self._restack(self.node)
        self.set_visible(self.visible)


class Button(Widget):
    HEIGHT = 44

    def __init__(self, ui: UIKit, label: str, x: float, y: float, w: float, h: float = 44,
                 on_activate: Optional[Callable[[], None]] = None, kind: str = "secondary",
                 enabled: bool = True, reason: str = "", font: str = "body", size: int = 17):
        Widget.__init__(self, ui)
        self.label = label
        self.x, self.y, self.w, self.h = x, y, w, h
        self.on_activate = on_activate
        self.kind = kind
        self.enabled = enabled
        self.reason = reason
        self.state = "normal" if enabled else "disabled"
        self.selected = False
        self.size = size
        self._frame = self._add(OnscreenImage(
            image=ui.tex(theme.button_image(int(w), int(h), self.state, kind, size)),
            parent=ui.root, pos=(x + w / 2.0, 0, -(y + h / 2.0)), scale=(w / 2.0, 1, h / 2.0)))
        self._frame.setTransparency(True)
        # setImage reorders the frame above the caption, so both get explicit
        # draw order: card first, text on top of it.
        label_colour = "bg_obsidian" if kind == "primary" else ("text_ivory" if enabled else "text_sandstone")
        self._label = self._add(DirectLabel(
            text=label, parent=ui.root, text_font=ui.fonts.get(font), text_fg=theme.pcol(label_colour),
            text_align=TextNode.ACenter, text_scale=size, relief=None,
            pos=(x + w / 2.0, 0, -y - h * 0.64)))
        self._reason = None
        if reason and not enabled:
            self._reason = self._add(DirectLabel(
                text=reason, parent=ui.root, text_font=ui.fonts.get("body"),
                text_fg=theme.pcol("text_sandstone"), text_align=TextNode.ALeft,
                text_scale=theme.TYPE_SCALE["micro"], relief=None,
                pos=(x + w + 20, 0, -y - h * 0.55)))

    # ------------------------------------------------------------------ state
    def _refresh(self) -> None:
        state = self.state
        if self.selected and self.enabled and state in ("normal", "hover"):
            state = "selected"
        self._frame.setImage(self.ui.tex(
            theme.button_image(int(self.w), int(self.h), state, self.kind, self.size)))
        self._frame.setTransparency(True)
        self._restack(self._frame)

    def set_selected(self, selected: bool) -> None:
        self.selected = selected
        self._refresh()

    def set_enabled(self, enabled: bool, reason: str = "") -> None:
        self.enabled = enabled
        self.reason = reason
        if not enabled:
            self.state = "disabled"
        elif self.state == "disabled":
            self.state = "normal"
        self._refresh()
        if self._reason is not None:
            self._reason["text"] = reason
            if reason:
                self._reason.show()
            else:
                self._reason.hide()

    def set_label(self, text: str) -> None:
        self.label = text
        self._label["text"] = text

    def contains(self, px: float, py: float) -> bool:
        return self.x <= px <= self.x + self.w and self.y <= py <= self.y + self.h

    def hover(self, inside: bool) -> None:
        if not self.enabled:
            return
        self.state = "hover" if inside else "normal"
        self._refresh()

    def press(self) -> None:
        if not self.enabled:
            return
        self.state = "pressed"
        self._refresh()

    def release(self) -> bool:
        if not self.enabled:
            return False
        self.state = "normal"
        self._refresh()
        if self.on_activate is not None:
            self.on_activate()
        return True


class Slider(Widget):
    def __init__(self, ui: UIKit, label: str, x: float, y: float, w: float, value: float,
                 minimum: float, maximum: float, step: float, on_change: Callable[[float], None],
                 fmt: str = "%.0f", suffix: str = ""):
        Widget.__init__(self, ui)
        self.x, self.y, self.w = x, y, w
        self.value = value
        self.minimum, self.maximum, self.step = minimum, maximum, step
        self.on_change = on_change
        self.fmt = fmt
        self.suffix = suffix
        self.label = Label(ui, label, x, y + 6, theme.TYPE_SCALE["body_s"], "text_sandstone")
        self.readout = Label(ui, self._text(), x + w, y + 6, theme.TYPE_SCALE["body_s"],
                             "text_ivory", align="right", font="mono")
        self.track = Image(ui, theme.panel_image(int(w), 8, "sunken"), x, y + 30, w, 8)
        self.fill = Image(ui, theme.panel_image(max(8, int(w * self._ratio())), 8, "raised",
                                                accent="accent_teal"), x, y + 30,
                          max(8, int(w * self._ratio())), 8)
        self.adopt(self.label, self.readout, self.track, self.fill)

    def _ratio(self) -> float:
        span = self.maximum - self.minimum
        return 0.0 if span <= 0 else (self.value - self.minimum) / span

    def _text(self) -> str:
        return (self.fmt % self.value) + self.suffix

    def set_value(self, value: float) -> None:
        value = max(self.minimum, min(self.maximum, value))
        if self.step:
            value = round(value / self.step) * self.step
        self.value = value
        self.readout.set_text(self._text())
        width = max(8, int(self.w * self._ratio()))
        self.fill.node.setScale(width / 2.0, 1, 4)

    def nudge(self, direction: int) -> None:
        self.set_value(self.value + direction * self.step)
        self.on_change(self.value)

    def contains(self, px: float, py: float) -> bool:
        return self.x <= px <= self.x + self.w and self.y + 24 <= py <= self.y + 44

    def click(self, px: float) -> None:
        ratio = (px - self.x) / max(1.0, self.w)
        self.set_value(self.minimum + ratio * (self.maximum - self.minimum))
        self.on_change(self.value)


class PipRow(Widget):
    def __init__(self, ui: UIKit, x: float, y: float, count: int, filled: int, current: int,
                 size: int = 10, gap: int = 6):
        Widget.__init__(self, ui)
        self.count, self.size, self.gap = count, size, gap
        w = count * size + (count - 1) * gap
        self.image = Image(ui, theme.pips_image(count, filled, current, size, gap), x, y, w, size)
        self.adopt(self.image)

    def set(self, filled: int, current: int, count: int = 5, size: int = 10, gap: int = 6) -> None:
        self.image.set_image(theme.pips_image(count, filled, current, size, gap))


class Table(Widget):
    """A two-column label/value table used by the results panel."""

    def __init__(self, ui: UIKit, rows: Sequence[Tuple[str, str]], x: float, y: float, w: float,
                 row_h: int = 30, value_font: str = "mono"):
        Widget.__init__(self, ui)
        self.labels: List[Label] = []
        for i, (name, value) in enumerate(rows):
            yy = y + i * row_h
            name_label = Label(ui, name, x, yy, theme.TYPE_SCALE["body_s"], "text_sandstone")
            value_label = Label(ui, value, x + w, yy, theme.TYPE_SCALE["metric"], "text_ivory",
                                align="right", font=value_font)
            self.labels.extend([name_label, value_label])
        self.adopt(*self.labels)

    def destroy(self) -> None:
        for lab in self.labels:
            lab.destroy()
        Widget.destroy(self)


class Notification(Widget):
    """A single line that appears above the interaction region and fades itself."""

    def __init__(self, ui: UIKit, text: str, colour: str = "text_ivory", duration: float = 2.4):
        Widget.__init__(self, ui)
        self.life = duration
        w = max(280, min(760, 14 * len(text) + 40))
        self.panel = Panel(ui, (ui.screen_w - w) / 2.0, 300, w, 40, "sunken", accent="border_bronze")
        self.label = Label(ui, text, ui.screen_w / 2.0, 314, theme.TYPE_SCALE["body_s"],
                           colour, align="center")
        self.adopt(self.panel, self.label)

    def tick(self, dt: float) -> bool:
        self.life -= dt
        if self.life <= 0:
            self.destroy()
            return False
        return True
