"""Plot look: matplotlib's default style (white axes, tab10 colour cycle)."""


def _rgba(hex_color: str, alpha: float = 1.0) -> tuple[float, float, float, float]:
    h = hex_color.lstrip("#")
    return (int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255, alpha)


# matplotlib "tab10"; C0 is the live selection, pins take C1..C9.
CYCLE = [
    _rgba(c)
    for c in (
        "#1f77b4",
        "#ff7f0e",
        "#2ca02c",
        "#d62728",
        "#9467bd",
        "#8c564b",
        "#e377c2",
        "#7f7f7f",
        "#bcbd22",
        "#17becf",
    )
]

BACKGROUND = (1.0, 1.0, 1.0, 1.0)
AXES_FACE = (1.0, 1.0, 1.0, 1.0)
SPINE = (0.0, 0.0, 0.0, 1.0)
TEXT = (0.0, 0.0, 0.0, 1.0)
TEXT_DIM = (0.35, 0.35, 0.35, 1.0)
GRID = (0.69, 0.69, 0.69, 0.6)
MARKER = (0.25, 0.25, 0.25, 1.0)
HOVER = (0.5, 0.5, 0.5, 0.8)
LEGEND_FACE = (1.0, 1.0, 1.0, 0.85)
LEGEND_EDGE = (0.8, 0.8, 0.8, 1.0)

LINE_WIDTH = 1.5
FONT_SIZE = 11.0
TITLE_SIZE = 13.0


def color_slot(slot: int) -> tuple[float, float, float, float]:
    return CYCLE[slot % len(CYCLE)]
