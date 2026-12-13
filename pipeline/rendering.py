"""Project-local SVG derivatives; no model calls or quantitative invention."""
from __future__ import annotations
import json
from pathlib import Path
import xml.etree.ElementTree as ET
import re
from .isolation import contained, runtime_env

def export_svg(project: Path, source: str, *, width_in: float, height_in: float) -> dict:
    if width_in <= 0 or height_in <= 0: raise ValueError("Positive publication dimensions required")
    source_path=contained(project,source,exists=True)
    data=source_path.read_bytes()
    if len(data)>10_000_000 or b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
        raise ValueError("Unsafe or oversized SVG")
    root=ET.fromstring(data)
    for match in re.findall(r"url\(([^)]*)\)", data.decode("utf-8"), flags=re.IGNORECASE):
        if not match.strip(" '\"").startswith("#"):
            raise ValueError("External SVG paint/font resources are forbidden")
    for element in root.iter():
        tag=element.tag.rsplit("}",1)[-1]
        if tag not in {"svg","g","defs","rect","line","path","circle","ellipse","polygon","polyline",
                       "text","tspan","linearGradient","radialGradient","stop","clipPath","title","desc"}:
            raise ValueError("Renderer accepts pure vector SVG only; raster evidence needs separately validated export")
        for key,value in element.attrib.items():
            if key.rsplit("}",1)[-1].startswith("on") or key.rsplit("}",1)[-1] in {"href","src"}:
                raise ValueError("External resources/event handlers are forbidden")
    import os
    os.environ.update(runtime_env(project))
    from matplotlib import font_manager
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.graphics import renderPDF
    from svglib.svglib import svg2rlg
    import pypdfium2
    from contextlib import closing
    font=font_manager.findfont(font_manager.FontProperties(family=["Arial","Liberation Sans","DejaVu Sans"]),fallback_to_default=False)
    for family in ("Arial","Liberation Sans","DejaVu Sans"):
        for suffix,weight,style in (("","normal","normal"),("-Bold","bold","normal"),
                                   ("-Italic","normal","italic"),("-BoldItalic","bold","italic")):
            face=font_manager.findfont(font_manager.FontProperties(family=["Arial","Liberation Sans","DejaVu Sans"],weight=weight,style=style),fallback_to_default=False)
            pdfmetrics.registerFont(TTFont(family+suffix,face))
        pdfmetrics.registerFontFamily(family,normal=family,bold=family+"-Bold",italic=family+"-Italic",boldItalic=family+"-BoldItalic")
    drawing=svg2rlg(str(source_path))
    if drawing is None or not drawing.width or not drawing.height: raise ValueError("SVG did not render")
    drawing.scale(width_in*72/drawing.width,height_in*72/drawing.height)
    drawing.width=width_in*72;drawing.height=height_in*72
    pdf=contained(project,source_path.with_suffix(".pdf"))
    png=contained(project,source_path.with_suffix(".png"))
    renderPDF.drawToFile(drawing,str(pdf))
    with closing(pypdfium2.PdfDocument(str(pdf))) as document:
        with closing(document[0]) as page, closing(page.render(scale=300/72)) as bitmap:
            with bitmap.to_pil() as preview:
                preview.save(png, dpi=(300, 300))
    from .isolation import sha
    return {"pdf":str(pdf),"png":str(png),"dpi":300,"font_file":font,
            "source_sha256":sha(source_path),"pdf_sha256":sha(pdf),"png_sha256":sha(png)}
