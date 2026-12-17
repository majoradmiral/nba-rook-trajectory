"""Player headshot / avatar helpers for the Streamlit UI.

Real NBA players are served from the NBA's official headshot CDN.
Synthetic / draft-class players (no NBA.com id) get a deterministic
initials-based avatar encoded as a data URI, so the UI never shows a
broken image and everything works fully offline.
"""

from __future__ import annotations

import hashlib
import urllib.parse

# NBA.com player ids fall in this inclusive range. The 2026 draft class
# uses synthetic ids starting at 10000 (see src/features/draft_2026.py), and
# ESPN ids in the season database are in the millions, so both are excluded
# here and receive a drawn initials avatar instead.
_NBA_ID_MIN = 1
_NBA_ID_MAX = 1_700_000
_SYNTHETIC_ID_MIN = 10_000
_SYNTHETIC_ID_MAX = 10_099

_HEADSHOT_TPL = (
    "https://ak-static.cms.nba.com/wp-content/uploads/headshots/nba/"
    "latest/260x190/{player_id}.png"
)

# Small CSS so avatar images render as neat circles in markdown cards.
AVATAR_CSS = """
<style>
  .nba-avatar {
    width: 36px;
    height: 36px;
    border-radius: 50%;
    object-fit: cover;
    border: 1px solid #e2e8f0;
    box-shadow: 0 1px 2px rgba(0,0,0,0.06);
    vertical-align: middle;
    display: inline-block;
  }
  .nba-avatar-sm {
    width: 26px;
    height: 26px;
  }
</style>
"""


def _name_color(player_name: str) -> str:
    """Deterministic pastel hex colour derived from the player name."""
    digest = hashlib.md5(str(player_name).encode()).hexdigest()
    r = 110 + int(digest[0:2], 16) % 145
    g = 110 + int(digest[2:4], 16) % 145
    b = 110 + int(digest[4:6], 16) % 145
    return f"#{r:02x}{g:02x}{b:02x}"


def _initials(player_name: str) -> str:
    parts = [p for p in str(player_name).split() if p]
    if not parts:
        return "?"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[-1][0]).upper()


def initials_avatar_data_uri(player_name: str, size: int = 36) -> str:
    """SVG initials avatar as a data URI (no network, no broken images)."""
    initials = _initials(player_name)
    color = _name_color(player_name)
    text_y = size / 2 + size * 0.10
    font_size = size * 0.44
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{size}" height="{size}" viewBox="0 0 {size} {size}">'
        f'<circle cx="{size/2}" cy="{size/2}" r="{size/2}" fill="{color}"/>'
        f'<text x="{size/2}" y="{text_y:.2f}" '
        f'font-family="Arial,Helvetica,sans-serif" font-size="{font_size:.2f}" '
        f'font-weight="800" fill="#ffffff" text-anchor="middle" '
        f'dominant-baseline="central">{initials}</text>'
        f"</svg>"
    )
    return "data:image/svg+xml;utf8," + urllib.parse.quote(svg)


def is_nba_id(player_id) -> bool:
    """True if the id looks like a real NBA.com player id."""
    try:
        pid = int(player_id)
    except (TypeError, ValueError):
        return False
    if _SYNTHETIC_ID_MIN <= pid <= _SYNTHETIC_ID_MAX:
        return False
    return _NBA_ID_MIN <= pid <= _NBA_ID_MAX


def nba_headshot_url(player_id) -> str | None:
    """Official NBA headshot CDN url for real NBA player ids, else None."""
    if not is_nba_id(player_id):
        return None
    return _HEADSHOT_TPL.format(player_id=int(player_id))


def player_photo_url(player_id, player_name: str) -> str:
    """Best available photo url: NBA headshot when possible, else initials avatar."""
    url = nba_headshot_url(player_id)
    return url if url else initials_avatar_data_uri(player_name)


def player_avatar_tag(player_id, player_name: str, size: int = 36) -> str:
    """HTML ```` tag: NBA headshot with an initials-avatar fallback.

    If the CDN image fails to load it swaps to the SVG initials avatar, so
    broken headshots never surface in the UI.
    """
    cls = "nba-avatar" if size >= 32 else "nba-avatar-sm"
    url = nba_headshot_url(player_id)
    fallback = initials_avatar_data_uri(player_name, size=size)
    if url:
        return (
            f'<img src="{url}" class="{cls}" style="width:{size}px;height:{size}px" '
            f'alt="{player_name}" title="{player_name}" '
            f'onerror="this.src=\'{fallback}\';" '
            f'>'
        )
    return f'<img src="{fallback}" class="{cls}" style="width:{size}px;height:{size}px" alt="{player_name}" title="{player_name}">'
