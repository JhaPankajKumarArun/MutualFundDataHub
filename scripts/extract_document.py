"""Extract PDF evidence locally; no automatic public redistribution."""
import argparse
import hashlib
import json
from pathlib import Path
import pymupdf

VERSION = "1.0"

def extract(path):
    path = Path(path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    pages = []
    with pymupdf.open(path) as pdf:
        for number, page in enumerate(pdf, 1):
            words = [{"bbox": list(w[:4]), "text": w[4], "block": w[5],
                      "line": w[6], "word": w[7]} for w in page.get_text("words")]
            blocks = [{"bbox": list(b[:4]), "text": b[4], "block": b[5]}
                      for b in page.get_text("blocks") if b[6] == 0]
            tables = []
            errors = []
            try:
                for table in page.find_tables().tables:
                    tables.append({"bbox": list(table.bbox), "cells": table.extract(),
                                   "cellBoxes": [list(c) if c else None for c in table.cells]})
            except Exception as exc:
                errors.append({"stage": "tables", "error": str(exc)})
            images = [{"bbox": list(i["bbox"]), "width": i["width"], "height": i["height"]}
                      for i in page.get_image_info()]
            drawings = [{"bbox": list(d["rect"]), "type": d["type"]}
                        for d in page.get_drawings()]
            pages.append({"page": number, "width": page.rect.width, "height": page.rect.height,
                          "text": page.get_text(sort=True), "words": words, "blocks": blocks,
                          "tables": tables, "images": images, "drawingRegions": drawings,
                          "errors": errors, "requiresVisualReview": bool(images or drawings or not words)})
        return {"schema": 1, "parserVersion": VERSION, "sha256": digest,
                "pageCount": len(pdf), "metadata": pdf.metadata, "pages": pages,
                "coverage": {"pagesProcessed": len(pages),
                             "pagesWithText": sum(bool(p["words"]) for p in pages),
                             "words": sum(len(p["words"]) for p in pages),
                             "tables": sum(len(p["tables"]) for p in pages),
                             "pagesRequiringVisualReview": sum(p["requiresVisualReview"] for p in pages),
                             "tableErrors": sum(len(p["errors"]) for p in pages)}}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = extract(args.pdf)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.output.with_suffix(args.output.suffix + ".tmp")
    tmp.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    tmp.replace(args.output)
    print(json.dumps(result["coverage"], indent=2))

if __name__ == "__main__":
    main()
