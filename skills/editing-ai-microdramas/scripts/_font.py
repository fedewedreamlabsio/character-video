"""A label font for the contact sheets and strips, on macOS, Linux or Windows.

Set LABEL_FONT to a .ttf/.ttc path to choose one. Otherwise the first common bold sans that exists is used,
then Pillow's built-in font.
"""
import os

from PIL import ImageFont

_CANDIDATES = (
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",       # macOS
    "/System/Library/Fonts/Helvetica.ttc",                     # macOS
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",    # Debian, Ubuntu
    "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf",  # Fedora
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",                # Arch
    "C:/Windows/Fonts/arialbd.ttf",                            # Windows
)


def label_font(size):
    chosen = os.environ.get("LABEL_FONT")
    for path in ((chosen,) if chosen else ()) + _CANDIDATES:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)  # Pillow 10.1+
    except TypeError:
        return ImageFont.load_default()
