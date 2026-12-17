"""Dorinha design tokens — the single source of truth.

Every color, size and duration used by the UI comes from here.
Never hard-code a hex value or a pixel size in a widget: import it from this module.
"""

# ── Colors ──────────────────────────────────────────────────────────────
COLORS = {
    # Brand
    "white": "#FFFFFF",        # Pelagem — the cat's fur
    "eye_green": "#46C17F",    # Olho Verde — iris of the mascot (signature color)
    "eye_green_dark": "#17703F",  # pupil / closed-eye strokes
    "sky": "#4BA3F5",          # Céu — focus rings, selection, sound-wave whiskers
    "sapphire": "#2A6FC4",     # blue text/icons on light backgrounds (AA)
    "paw": "#FF8FB8",          # Patinha — nose, sparkles
    "paw_soft": "#FFB3CC",     # inner ears, blush
    "raspberry": "#C9306B",    # pink text/icons on light backgrounds (AA)
    "lavender": "#B9A6FF",     # borders, dashed outlines, progress track
    "amethyst": "#6B46D9",     # links, ghost buttons, active accents (AA)
    # Dorinha
    "outline": "#443152", "fur_shadow": "#E7E4FA", "mint": "#AFF9B9",
    "pupil": "#173B40", "tongue": "#F55D94", "mouth_shadow": "#91375F",
    "gold": "#FFD578", "nose": "#DC567E", "wave": "#71B9FF",
    # Neutrals (never pure black)
    "ink": "#2D2544",          # primary text, mascot outline
    "ink_2": "#463E60",        # secondary text
    "muted": "#5A5275",        # hints, captions (4.5:1 on glass)
    "muted_2": "#6B6385",      # disabled text
    # Window background (135° gradient) and decorative blobs
    "bg_1": "#F6F0FF",
    "bg_2": "#FFEFF6",
    "bg_3": "#EAF5FF",
    "blob_pink": "#FFC2D9",
    "blob_sky": "#BFE0FF",
    "blob_lilac": "#DCD0FF",
    # Status
    "success": "#2FB37A", "success_bg": "#E2F7EC", "success_fg": "#1C6B44",
    "info_bg": "#E3F0FF", "info_fg": "#1F5CA8",
    "danger": "#C9306B", "danger_bg": "#FFE3EC", "danger_border": "#FFC2D6", "danger_fg": "#A3204F",
    "neutral_bg": "#F0ECF8",
    # Controls
    "disabled_bg": "#E9E4F3",
    "track_off": "#D9D2EA",
    "field_border": "#D6CBFF",   # = lavender at 60% over white
    "divider": "#EEE8F8",
}

# Semi-transparent "glass" fills, as (r, g, b, alpha 0-255)
GLASS = {
    "card": (255, 255, 255, 175),
    "card_border": (255, 255, 255, 230),  # 1px border: white 90%
    "field": (255, 255, 255, 204),       # inputs: white 80%
    "row": (255, 255, 255, 128),         # list rows
    "row_selected": (255, 255, 255, 235),
    "control": (255, 255, 255, 153),     # segmented control track, glass buttons
}

# Primary "Miau" gradient (120°), stops as (position, color)
GRADIENT_PRIMARY = [(0.0, "#A33EB0"), (0.5, "#7540C9"), (1.0, "#5250BF")]
# Toggle ON track
GRADIENT_TOGGLE = [(0.0, "#6B46D9"), (1.0, "#2A6FC4")]
# Progress chunk
GRADIENT_PROGRESS = [(0.0, "#F77DA7"), (0.5, "#A181F7"), (1.0, "#5689EC")]
# App icon background
GRADIENT_ICON = [(0.0, "#FFD6E7"), (0.5, "#E3D9FF"), (1.0, "#CFE6FF")]

# ── Typography ──────────────────────────────────────────────────────────
FONT_DISPLAY = "Fredoka"   # titles, buttons, segmented control
FONT_BODY = "Nunito"       # everything else
# Bundled in assets/fonts (SIL Open Font License). Static weights on purpose:
# Qt does not reliably pick weights from variable fonts, so each weight is its own file.
FONT_FILES = [
    "Fredoka-Medium.ttf", "Fredoka-SemiBold.ttf", "Fredoka-Bold.ttf",       # 500 / 600 / 700
    "Nunito-Regular.ttf", "Nunito-Bold.ttf", "Nunito-ExtraBold.ttf",       # 400 / 700 / 800
]

# name: (family, pixel size, weight)
TYPE = {
    "h1":      (FONT_DISPLAY, 26, 700),
    "h2":      (FONT_DISPLAY, 21, 600),
    "button":  (FONT_DISPLAY, 17, 600),
    "button_s": (FONT_DISPLAY, 15, 500),
    "segment": (FONT_DISPLAY, 14, 600),
    "body":    (FONT_BODY, 15, 400),
    "body_b":  (FONT_BODY, 15, 700),
    "label":   (FONT_BODY, 14, 800),
    "hint":    (FONT_BODY, 13, 400),
    "caption": (FONT_BODY, 12, 800),
}

# ── Shape & spacing ─────────────────────────────────────────────────────
RADIUS = {
    "field": 14,     # inputs, square icon buttons
    "row": 16,       # list rows
    "inner": 20,     # cards inside cards (AI review box)
    "card": 24,      # main glass cards
    "pill": 999,     # buttons, chips, segmented control (use height/2 in paint code)
}
SPACE = {"xs": 4, "s": 8, "m": 12, "l": 16, "xl": 20, "xxl": 24, "xxxl": 28}

SIZE = {
    "control_h": 48,       # inputs and secondary buttons
    "primary_h": 52,       # primary button
    "segment_h": 40,
    "toggle_w": 52, "toggle_h": 30, "toggle_knob": 24,
    "status_dot": 10,
    "titlebar_icon": 24,
    "window_min_w": 960, "window_min_h": 640,
    "window_w": 1180, "window_h": 780,   # reduzido para caber na área útil da tela (ver MainWindow)
    "sidebar_w": 236,
    "page_margin": 16,                   # entre a janela, a barra lateral e o cartão principal
    "card_pad_x": 32, "card_pad_top": 26, "card_pad_bottom": 22,
    "form_gap": 16,                      # entre os blocos do formulário
}

SHADOW = {
    # (blur radius, x offset, y offset, color hex, alpha 0-255)
    "card": (40, 0, 12, "#6B46D9", 30),
    "primary": (24, 0, 8, "#6B46D9", 70),
    "primary_hover": (34, 0, 14, "#6B46D9", 100),
}

# ── Motion ──────────────────────────────────────────────────────────────
MOTION = {
    "fast_ms": 150,         # hover color changes
    "base_ms": 250,         # toggle knob, reveal of the API-key field
    "shimmer_ms": 1400,     # gradient sweep on primary-button hover (ping-pong)
    "frame_ms": 33,
    "expression_ms": 3400,
    "blend_ms": 640,
    "pulse_ms": 1600,       # active step pulse
}
