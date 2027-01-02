"""Who may frame the plug-in's pages: Initiative, and no other site."""

from __future__ import annotations

#: Initiative's phone and desktop apps, which frame a page from these origins
#: whatever the deployment.
_APP_ORIGINS = (
    "https://studio.beyonders.initiative",
    "capacitor://studio.beyonders.initiative",
    "capacitor://localhost",
)


def frame_ancestors(*deployment: str) -> str:
    """The ``Content-Security-Policy`` directive to send with every page, which
    lets Initiative frame it at ``deployment``, its own origins
    (``https://initiative.example.com``), and in its apps."""
    origins = [origin.rstrip("/") for origin in deployment]
    return " ".join(["frame-ancestors", *dict.fromkeys([*origins, *_APP_ORIGINS])])
