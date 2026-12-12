"""Put a photographed signature in the header: python3 sign.py photo.jpg
Dark pen on pale paper. Cuts the paper away, saves img/signature.png, swaps the font name for it."""
import re, sys
from pathlib import Path
from PIL import Image, ImageChops, ImageFilter, ImageOps

def ink(photo):
    g = ImageOps.exif_transpose(Image.open(photo)).convert("L")
    g.thumbnail((1600, 1600))
    paper = g.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(40))
    a = ImageChops.subtract(paper, g).point(lambda v: 0 if v < 45 else min(255, (v - 45) * 4))
    box = a.getbbox()
    if not box:
        sys.exit("No dark ink found in that photo; nothing changed.")
    out = Image.new("RGBA", a.size, (36, 25, 46, 0))
    out.putalpha(a)
    return out.crop(box)

def main(photo, root=Path(__file__).parent):
    page = root / "index.html"
    html = page.read_text()
    new, n = re.subn(r"<h1>.*?</h1>",
        '<h1><img src="img/signature.png" alt="Steven O\'Riley" style="height:64px;width:auto;display:block"></h1>', html, count=1)
    if n != 1:
        sys.exit("Header not found; nothing changed.")
    ink(photo).save(root / "img/signature.png")
    page.write_text(new)
    print("Header now uses img/signature.png")

if __name__ == "__main__":
    main(sys.argv[1])
