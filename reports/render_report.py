"""Render reports/report.md to a self-contained HTML page and an A4 PDF.

Run from the repository root:
    uv run --with markdown --with pillow python reports/render_report.py           # English
    uv run --with markdown --with pillow python reports/render_report.py rapport   # French

Figures are embedded as JPEG (at most 1,600 px wide) so that the PDF stays under the
1,000 KB limit of scripts/check_repo.py. The PDF is printed by headless Google Chrome;
set CHROME to its path if it is not in the default macOS location. Both outputs are
committed; re-run this script after any change to report.md.
"""

import base64
import io
import os
import pathlib
import re
import subprocess
import sys

import markdown
from PIL import Image

HERE = pathlib.Path(__file__).resolve().parent
# Optional argument: the file stem, "report" (English, default) or "rapport" (French).
STEM = sys.argv[1] if len(sys.argv) > 1 else "report"
LANG = "fr" if STEM == "rapport" else "en"
SRC = HERE / f"{STEM}.md"
HTML = HERE / f"{STEM}.html"
PDF = HERE / f"{STEM}.pdf"
CHROME = os.environ.get(
    "CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
)
MAX_WIDTH_PX = 1600
# Wide figures get more height on the page; the others stay compact.
MAX_HEIGHT = {"deserts_map.png": "104mm", "walk_access.png": "82mm"}

CSS = """
@page { size: A4; margin: 16mm 17mm 16mm 17mm; }
:root { --ink:#1a1a1a; --muted:#555; --rule:#ccc; --head:#f2f2f2; }
body { font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif; font-size: 9.3pt;
       line-height: 1.34; color: var(--ink); background: #fff; max-width: 180mm; margin: 0 auto; }
h1 { font-size: 19pt; margin: 0 0 4pt; }
h2 { font-size: 13pt; margin: 14pt 0 5pt; border-bottom: 1px solid var(--rule);
     padding-bottom: 2pt; page-break-after: avoid; }
h3 { font-size: 10.8pt; margin: 10pt 0 4pt; page-break-after: avoid; }
p { margin: 0 0 6pt; }
ul, ol { margin: 0 0 6pt; padding-left: 16pt; }
li { margin-bottom: 2pt; }
table { border-collapse: collapse; width: 100%; margin: 4pt 0; font-size: 8.8pt; }
tr { page-break-inside: avoid; }
th, td { border: 1px solid var(--rule); padding: 2.5pt 5pt; text-align: left; vertical-align: top; }
th { background: var(--head); }
td:nth-child(n+2) { font-variant-numeric: tabular-nums; }
img { display: block; max-width: 100%; margin: 6pt auto 2pt; }
p:has(img) { page-break-inside: avoid; }
em { color: var(--muted); }
code { font-family: Menlo, Consolas, monospace; font-size: 8.4pt; }
pre { background: #f6f6f6; padding: 5pt 7pt; font-size: 8.2pt; page-break-inside: avoid; }
"""


def embed(match: re.Match) -> str:
    path = HERE / match.group(1)
    image = Image.open(path).convert("RGB")
    if image.width > MAX_WIDTH_PX:
        height = round(image.height * MAX_WIDTH_PX / image.width)
        image = image.resize((MAX_WIDTH_PX, height), Image.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=80, optimize=True)
    data = base64.b64encode(buffer.getvalue()).decode()
    max_height = MAX_HEIGHT.get(path.name, "64mm")
    return f'style="max-height:{max_height}" src="data:image/jpeg;base64,{data}"'


def main() -> None:
    body = markdown.markdown(SRC.read_text(encoding="utf-8"), extensions=["tables", "fenced_code"])
    body = re.sub(r'src="(figures/[^"]+\.png)"', embed, body)
    HTML.write_text(
        f'<!doctype html><html lang="{LANG}"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>After the Final Whistle</title><style>{CSS}</style></head>"
        f"<body>{body}</body></html>",
        encoding="utf-8",
    )
    subprocess.run(
        [CHROME, "--headless", "--disable-gpu", "--no-pdf-header-footer",
         f"--print-to-pdf={PDF}", str(HTML)],
        check=True, capture_output=True,
    )
    print(f"Wrote {HTML.name} ({HTML.stat().st_size / 1000:,.0f} KB) "
          f"and {PDF.name} ({PDF.stat().st_size / 1000:,.0f} KB)")


if __name__ == "__main__":
    main()
