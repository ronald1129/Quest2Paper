"""Validate a project-local editable export bundle and independent review evidence."""
import argparse
import json
import math
from pathlib import Path
import struct
import sys
import zlib
import xml.etree.ElementTree as ET
sys.dont_write_bytecode = True
from figure_state import Run, digest, inside, ROLES

def bundle_hash(exports, dimensions_mm=None, parent_raster_sha256=None):
    import hashlib
    packet = {"exports": exports, "dimensions_mm": dimensions_mm, "parent_raster_sha256": parent_raster_sha256}
    return hashlib.sha256(json.dumps(packet, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

def validate(project, manifest_path):
    run = Run(project)
    raster = run.validate()
    path = inside(manifest_path, run.root)
    manifest = json.loads(path.read_text(encoding="utf-8"))
    run.identify(manifest, raster)
    if manifest.get("parent_raster_sha256") != raster["current"]:
        raise ValueError("Editable bundle has stale raster parent")
    exports = manifest["exports"]
    if set(exports) != {"svg", "pdf", "png", "source", "regeneration"}:
        raise ValueError("SVG/PDF/PNG/source/regeneration exports required")
    for item in exports.values():
        p = inside(run.root / item["path"], run.root)
        if digest(p) != item["sha256"]:
            raise ValueError("Export hash mismatch")
    svgbytes = (run.root / exports["svg"]["path"]).read_bytes()
    if b"<!DOCTYPE" in svgbytes.upper() or b"<!ENTITY" in svgbytes.upper():
        raise ValueError("SVG document types/entities prohibited")
    svg = ET.fromstring(svgbytes)
    elements = list(svg.iter())
    allowed_rasters = manifest.get("scientific_raster_assets", [])
    for element in elements:
        tag = element.tag.split("}")[-1].lower()
        if tag in ("script", "foreignobject") or any(key.lower().startswith("on") for key in element.attrib):
            raise ValueError("Executable SVG content prohibited")
        if tag == "style" and element.text and ("@import" in element.text.lower() or "url(" in element.text.lower() and "url(#" not in element.text.lower()):
            raise ValueError("External SVG stylesheet content prohibited")
        if any("javascript:" in value.lower() or "url(" in value.lower() and "url(#" not in value.lower() for value in element.attrib.values()):
            raise ValueError("External SVG CSS reference prohibited")
        for key, value in element.attrib.items():
            if key.split("}")[-1] == "href" and value and not value.startswith("#"):
                if tag != "image":
                    raise ValueError("External SVG references prohibited")
                asset = next((a for a in allowed_rasters if a.get("href") == value), None)
                if not asset or asset.get("classification") != "source_data" or not asset.get("provenance"):
                    raise ValueError("Embedded AI raster is not editable reconstruction")
                if asset.get("sha256") == raster["current"] or digest(inside(run.root / asset["path"], run.root)) != asset.get("sha256"):
                    raise ValueError("Scientific raster asset integrity/parent mismatch")
                if value.startswith(("http:", "https:", "file:", "javascript:")):
                    raise ValueError("External raster href prohibited")
                if value.startswith("data:"):
                    import base64
                    if ";base64," not in value:
                        raise ValueError("Raster encoding unsupported")
                    content = base64.b64decode(value.split(",", 1)[1], validate=True)
                    import hashlib
                    if hashlib.sha256(content).hexdigest() != asset["sha256"]:
                        raise ValueError("Embedded scientific raster differs from authenticated input")
                else:
                    linked = inside((run.root / exports["svg"]["path"]).parent / value, run.root)
                    if digest(linked) != asset["sha256"]:
                        raise ValueError("Linked scientific raster differs from authenticated input")
    editable = [e for e in elements if e.tag.split("}")[-1] in ("path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text")]
    if not editable:
        raise ValueError("SVG contains no editable primitives")
    if not any(e.tag.split("}")[-1] == "text" for e in elements) and manifest.get("requires_editable_text", True):
        raise ValueError("Editable SVG text required")
    pdf = (run.root / exports["pdf"]["path"]).read_bytes()
    if not pdf.startswith(b"%PDF-") or b"%%EOF" not in pdf[-2048:] or b"/Type" not in pdf or b"/Page" not in pdf:
        raise ValueError("Invalid PDF signature")
    png = (run.root / exports["png"]["path"]).read_bytes()
    if png[:8] != b"\x89PNG\r\n\x1a\n" or png[12:16] != b"IHDR":
        raise ValueError("Invalid PNG signature")
    width, height = struct.unpack(">II", png[16:24])
    offset = 8
    compressed = bytearray()
    ended = False
    while offset + 12 <= len(png):
        length = struct.unpack(">I", png[offset:offset+4])[0]
        chunk_type = png[offset+4:offset+8]
        data = png[offset+8:offset+8+length]
        end = offset + length + 12
        if end > len(png) or zlib.crc32(chunk_type + data) & 0xffffffff != struct.unpack(">I", png[end-4:end])[0]:
            raise ValueError("PNG chunk integrity failure")
        if chunk_type == b"IDAT": compressed.extend(data)
        if chunk_type == b"IEND":
            ended = True
            if end != len(png): raise ValueError("PNG trailing content")
            break
        offset = end
    if not ended or not compressed:
        raise ValueError("PNG missing image data/end marker")
    bit_depth, color_type, compression, filtering, interlace = png[24:29]
    samples = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(color_type)
    if not samples or compression or filtering or interlace:
        raise ValueError("PNG encoding unsupported for validation")
    expected = height * (1 + (width * samples * bit_depth + 7) // 8)
    if expected > 512 * 1024 * 1024:
        raise ValueError("PNG decoded data exceeds validation resource limit")
    decoded = zlib.decompressobj()
    raw = decoded.decompress(compressed, expected + 1)
    if len(raw) != expected or not decoded.eof:
        raise ValueError("PNG decoded pixel count mismatch")
    dims = manifest["dimensions_mm"]
    if any(not isinstance(dims.get(k), (int, float)) or isinstance(dims[k], bool) or not math.isfinite(dims[k]) or dims[k] <= 0 for k in ("width", "height")):
        raise ValueError("Dimensions must be finite positive numbers")
    for key in ("width", "height"):
        if svg.get(key) != f"{dims[key]}mm" and svg.get(key) != f"{float(dims[key]):g}mm":
            raise ValueError("SVG physical dimensions differ from bundle specification")
    dpi = min(width * 25.4 / dims["width"], height * 25.4 / dims["height"])
    if dpi < 299.5:
        raise ValueError(f"PNG effective resolution {dpi:.1f} dpi is below 300")
    current = bundle_hash(exports, dims, raster["current"])
    if manifest.get("bundle_sha256") != current:
        raise ValueError("Export bundle hash mismatch")
    producer = manifest["producer_id"]
    producer_context = manifest["context_id"]
    if not producer or not producer_context:
        raise ValueError("Export producer identity/context required")
    chosen = {}
    for item in manifest["reviews"]:
        review_path = inside(run.root / item["path"], run.root)
        if digest(review_path) != item["sha256"]:
            raise ValueError("Export review modified")
        report = json.loads(review_path.read_text(encoding="utf-8"))
        run.identify(report, raster)
        if not report.get("reviewer_id") or not report.get("context_id"):
            raise ValueError("Export reviewer identity/context required")
        if report["artifact_sha256"] != current:
            raise ValueError("Stale export review")
        if report["reviewer_id"] == producer or report["context_id"] == producer_context:
            raise ValueError("Export producer reviewed itself")
        if report.get("role") not in ROLES or not report.get("evidence"):
            raise ValueError("Incomplete export review")
        chosen[report["role"]] = report
    if set(chosen) != ROLES or any(r["verdict"] != "PASS" or r["defects"] for r in chosen.values()):
        raise ValueError("Three passing current export reviews required")
    if len({r["reviewer_id"] for r in chosen.values()}) != 3 or len({r["context_id"] for r in chosen.values()}) != 3:
        raise ValueError("Export reviews are not independent")
    certification = manifest["certification"]
    certpath = inside(run.root / certification["path"], run.root)
    if digest(certpath) != certification["sha256"]:
        raise ValueError("Export certification modified")
    cert = json.loads(certpath.read_text(encoding="utf-8"))
    run.identify(cert, raster)
    if not cert.get("reviewer_id") or not cert.get("context_id"):
        raise ValueError("Export certifier identity/context required")
    if cert["artifact_sha256"] != current or cert["verdict"] != "PASS" or cert["defects"] or not cert.get("evidence"):
        raise ValueError("Current export certification required")
    if cert["reviewer_id"] == producer or cert["context_id"] == producer_context or any(cert[k] == r[k] for r in chosen.values() for k in ("reviewer_id", "context_id")):
        raise ValueError("Export certifier is not independent")
    for key in ("visual_inspection", "font_embedding_inspection", "pdf_dimensions_inspection"):
        inspection = manifest.get(key)
        if not isinstance(inspection, dict) or not inspection.get("evidence") or not inspection.get("path") or not inspection.get("sha256"):
            raise ValueError("Hashed visual, font and PDF dimension inspection reports required")
        inspection_path = inside(run.root / inspection["path"], run.root)
        if digest(inspection_path) != inspection["sha256"]:
            raise ValueError("Inspection evidence modified")
        inspected = json.loads(inspection_path.read_text(encoding="utf-8"))
        run.identify(inspected, raster)
        if inspected.get("artifact_sha256") != current or not inspected.get("evidence"):
            raise ValueError("Inspection report belongs to another export bundle")
    return {"status": "EDITABLE_BUNDLE_ACCEPTED", "bundle_sha256": current, "effective_png_dpi": dpi,
            "native_attestations": "Recorded, not independently proven by file validation"}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--manifest", required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(validate(args.project, args.manifest), indent=2))
        return 0
    except (ValueError, OSError, KeyError, json.JSONDecodeError, ET.ParseError) as error:
        print(json.dumps({"error": str(error)}))
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
