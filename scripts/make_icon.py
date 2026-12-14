"""Package the official KAASHIFY mark at Windows icon sizes."""

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
DESTINATION = ROOT / "aircontrol" / "assets"
DESTINATION.mkdir(parents=True, exist_ok=True)

with Image.open(DESTINATION / "icon.png") as image:
    image.save(DESTINATION / "icon.ico", sizes=[(s, s) for s in (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)])
    # Center the unmodified mark in the installer's 164:314 side panel.
    (ROOT / "build").mkdir(exist_ok=True)
    panel = Image.new("RGBA", (328, 628), "#f5f8ff")
    panel.alpha_composite(image, (36, 186))
    panel.save(ROOT / "build" / "wizard.png")
chevron = Image.new("RGBA", (20, 12))
ImageDraw.Draw(chevron).line([(2, 2), (10, 9), (18, 2)], fill="#7889b2", width=3)
chevron.save(DESTINATION / "chevron.png")
