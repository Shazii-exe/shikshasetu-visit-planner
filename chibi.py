"""Chibi characters and small icons, drawn as inline SVG.

Pure drawing code: no data, no maths. Templates call chibi("coordinator") or icon("school").
"""

from markupsafe import Markup

BLUE, YELLOW, GREEN = "#2F80ED", "#FFC83D", "#22B07D"
SKIN, CHEEK, INK = "#FCDCC6", "#F7A38A", "#1B2B48"
HAIR = ["#3B2414", "#1B2B48", "#7A3E1D", "#2A1A0E"]

# What each character wears and holds.
KINDS = {
    "coordinator": {"shirt": BLUE, "hair": HAIR[0], "prop": "clipboard"},
    "field": {"shirt": GREEN, "hair": HAIR[1], "prop": "bag"},
    "kid": {"shirt": YELLOW, "hair": HAIR[2], "prop": "backpack"},
    "kid2": {"shirt": BLUE, "hair": HAIR[3], "prop": "backpack", "bun": True},
    "kid3": {"shirt": GREEN, "hair": HAIR[0], "prop": "book", "bun": True},
}

PROPS = {
    "clipboard": f'<rect x="4" y="37" width="12" height="15" rx="2" fill="#fff" stroke="{BLUE}" stroke-width="1.5"/>'
                 f'<rect x="7" y="35.5" width="6" height="3" rx="1" fill="{BLUE}"/>'
                 f'<path d="M7 43h6M7 46h6M7 49h4" stroke="{BLUE}" stroke-width="1.2" stroke-linecap="round"/>',
    "bag": f'<path d="M8 40 L22 36" stroke="#0E7A55" stroke-width="2"/>'
           f'<rect x="3" y="40" width="12" height="11" rx="3" fill="{YELLOW}" stroke="#B88700" stroke-width="1"/>',
    "backpack": f'<rect x="40" y="38" width="9" height="13" rx="3" fill="{BLUE}"/>'
                f'<rect x="42" y="44" width="5" height="4" rx="1" fill="#fff" opacity=".7"/>',
    "book": f'<rect x="4" y="40" width="12" height="10" rx="1.5" fill="{BLUE}"/>'
            f'<path d="M10 40v10" stroke="#fff" stroke-width="1"/>',
}

MOODS = {
    "happy": f'<path d="M26.5 33 Q30 36.5 33.5 33" stroke="{INK}" stroke-width="1.6" fill="none" stroke-linecap="round"/>',
    "wow": f'<ellipse cx="30" cy="34" rx="2.2" ry="2.6" fill="{INK}"/>',
    "calm": f'<path d="M27 33.5 h6" stroke="{INK}" stroke-width="1.6" stroke-linecap="round"/>',
}


def chibi(kind="kid", size=56, mood="happy", wave=True, label=None):
    """A small bouncing character. Decorative unless a label is given."""
    k = KINDS.get(kind, KINDS["kid"])
    bun = f'<circle cx="30" cy="6" r="5" fill="{k["hair"]}"/>' if k.get("bun") else ""
    arm = (f'<g class="chibi-wave"><rect x="38" y="37" width="6" height="12" rx="3" fill="{SKIN}"/></g>'
           if wave and k["prop"] != "backpack" else "")
    a11y = f'role="img" aria-label="{label}"' if label else 'aria-hidden="true" focusable="false"'
    return Markup(
        f'<svg class="chibi chibi-{kind}" width="{size}" height="{size}" viewBox="0 0 60 60" {a11y}>'
        f'<ellipse class="chibi-shadow" cx="30" cy="57.5" rx="14" ry="2.4" fill="{INK}" opacity=".12"/>'
        f'<g class="chibi-body">'
        f'<rect x="18" y="38" width="24" height="17" rx="9" fill="{k["shirt"]}"/>'
        f'{arm}{bun}'
        f'<circle cx="30" cy="24" r="16.5" fill="{SKIN}"/>'
        f'<path d="M13.5 23 Q15 5.5 30 6.5 Q45 5.5 46.5 23 Q41 13.5 30 14.5 Q19 13.5 13.5 23Z" fill="{k["hair"]}"/>'
        f'<g class="chibi-eyes"><circle cx="23.5" cy="26" r="2.7" fill="{INK}"/><circle cx="36.5" cy="26" r="2.7" fill="{INK}"/>'
        f'<circle cx="24.4" cy="25.1" r="1" fill="#fff"/><circle cx="37.4" cy="25.1" r="1" fill="#fff"/></g>'
        f'<ellipse cx="19.5" cy="31" rx="3" ry="1.8" fill="{CHEEK}" opacity=".7"/>'
        f'<ellipse cx="40.5" cy="31" rx="3" ry="1.8" fill="{CHEEK}" opacity=".7"/>'
        f'{MOODS.get(mood, MOODS["happy"])}{PROPS[k["prop"]]}'
        f'</g></svg>'
    )


def kid_for(child_id):
    """The same child always gets the same look."""
    n = sum(ord(c) for c in str(child_id))
    return ["kid", "kid2", "kid3"][n % 3]


# Simple 24px line icons for the sidebar.
_ICON_PATHS = {
    "home": "M3 11l9-7 9 7M5 10v10h5v-6h4v6h5V10",
    "school": "M3 9l9-5 9 5-9 5-9-5zM7 11v5c0 1.5 2.5 3 5 3s5-1.5 5-3v-5",
    "list": "M9 6h11M9 12h11M9 18h11M4 6h.01M4 12h.01M4 18h.01",
    "check": "M4 12l5 5L20 6",
    "pin": "M12 21s-7-6.5-7-12a7 7 0 0114 0c0 5.5-7 12-7 12zM12 11.5a2.5 2.5 0 100-5 2.5 2.5 0 000 5z",
    "pencil": "M4 20h4L19 9l-4-4L4 16v4zM14 6l4 4",
    "book": "M4 5a2 2 0 012-2h13v16H6a2 2 0 00-2 2V5zM4 19a2 2 0 012-2h13",
    "chart": "M4 20V10M10 20V4M16 20v-7M22 20H2",
    "refresh": "M20 11a8 8 0 10-2.3 5.7M20 4v7h-7",
    "sliders": "M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0M14 4v4M8 10v4M16 16v4",
    "help": "M12 21a9 9 0 100-18 9 9 0 000 18zM9.5 9a2.5 2.5 0 114 2c-1 .7-1.5 1.2-1.5 2.5M12 17h.01",
}


def icon(name, size=20):
    d = _ICON_PATHS[name]
    return Markup(f'<svg class="ico" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
                  f'stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
                  f'aria-hidden="true" focusable="false"><path d="{d}"/></svg>')
