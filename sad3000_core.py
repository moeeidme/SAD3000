
from __future__ import annotations

import csv
import io
import re
import shutil
import tempfile
import zipfile
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from pypdf import PdfReader, PdfWriter, PdfMerger


BL_PATTERNS = [
    re.compile(r"\bBL\s*#?\s*[:\-]?\s*([A-Z0-9][A-Z0-9\-\/]{4,})", re.IGNORECASE),
    re.compile(r"\bB\/L\s*#?\s*[:\-]?\s*([A-Z0-9][A-Z0-9\-\/]{4,})", re.IGNORECASE),
    re.compile(r"\bBILL\s+OF\s+LADING\s*#?\s*[:\-]?\s*([A-Z0-9][A-Z0-9\-\/]{4,})", re.IGNORECASE),
    re.compile(r"\bBAYAN\s*#?\s*[:\-]?\s*([A-Z0-9][A-Z0-9\-\/]{4,})", re.IGNORECASE),
    re.compile(r"رقم\s*البوليصة\s*[:\-]?\s*([A-Z0-9][A-Z0-9\-\/]{4,})", re.IGNORECASE),
]

CE_PATTERN = re.compile(r"\bCE[-\s]?\d{5,}\b", re.IGNORECASE)


@dataclass
class SourcePdf:
    path: Path
    bl: Optional[str]
    text: str
    kind: str
    invoice_ref: Optional[str]


@dataclass
class FolderReport:
    main_file: str
    output_folder: str
    bl: str
    status: str
    mawani_count: int
    dpw_count: int
    duplicate_dpw_refs: str
    merged_pdf: str
    notes: str


def safe_name(name: str) -> str:
    name = str(name).strip()
    name = re.sub(r"[\\/:*?\"<>|]+", "_", name)
    name = re.sub(r"\s+", " ", name).strip()
    return name or "Unnamed"


def normalize_bl(bl: Optional[str]) -> Optional[str]:
    if not bl:
        return None
    bl = bl.upper().strip()
    bl = bl.replace(" ", "")
    bl = bl.replace("/", "")
    bl = bl.replace("-", "")
    return bl


def extract_text_first_pages(pdf_path: Path, max_pages: int = 2) -> str:
    try:
        reader = PdfReader(str(pdf_path))
        texts = []
        for i, page in enumerate(reader.pages[:max_pages]):
            try:
                texts.append(page.extract_text() or "")
            except Exception:
                pass
        return "\n".join(texts)
    except Exception:
        return ""


def extract_bl_from_text(text: str) -> Optional[str]:
    if not text:
        return None
    for pattern in BL_PATTERNS:
        match = pattern.search(text)
        if match:
            candidate = match.group(1)
            candidate = re.sub(r"[^A-Z0-9\-\/]", "", candidate.upper())
            if len(candidate) >= 5:
                return normalize_bl(candidate)

    # Fallback: sometimes the BL appears as a standalone container-like/reference code.
    # Keep conservative to avoid grabbing invoice numbers.
    candidates = re.findall(r"\b[A-Z]?\d{8,12}\b|\b[A-Z]{3,5}\d{5,10}\b|\b[A-Z0-9]{9,16}\b", text.upper())
    bad_prefixes = ("CE", "INV", "VAT", "SAR")
    for c in candidates:
        if not c.startswith(bad_prefixes) and len(c) >= 8:
            return normalize_bl(c)
    return None


def extract_invoice_ref(text: str, path: Path) -> Optional[str]:
    match = CE_PATTERN.search(text or "")
    if match:
        return match.group(0).upper().replace(" ", "-")
    match = CE_PATTERN.search(path.name)
    if match:
        return match.group(0).upper().replace(" ", "-")
    return None


def classify_pdf(path: Path, text: str) -> str:
    hay = f"{path.as_posix()} {text}".lower()
    if "mawani" in hay or "mawani" in path.name.lower() or "موانئ" in hay:
        return "Mawani"
    if "dpw" in hay or "dp world" in hay or "ce-" in hay or CE_PATTERN.search(path.name) or CE_PATTERN.search(text or ""):
        return "DPW"
    return "Other"


def list_pdfs(root: Path) -> List[Path]:
    return sorted([p for p in root.rglob("*") if p.is_file() and p.suffix.lower() == ".pdf"])


def unzip_to_temp(zip_file_bytes: bytes, target: Path) -> Path:
    with zipfile.ZipFile(io.BytesIO(zip_file_bytes)) as z:
        z.extractall(target)
    return target


def index_source_pdfs(source_root: Path) -> Tuple[Dict[str, List[SourcePdf]], List[SourcePdf]]:
    by_bl: Dict[str, List[SourcePdf]] = {}
    all_items: List[SourcePdf] = []
    for path in list_pdfs(source_root):
        text = extract_text_first_pages(path, max_pages=2)
        bl = extract_bl_from_text(text)
        kind = classify_pdf(path, text)
        invoice_ref = extract_invoice_ref(text, path)
        item = SourcePdf(path=path, bl=bl, text=text, kind=kind, invoice_ref=invoice_ref)
        all_items.append(item)
        if bl:
            by_bl.setdefault(bl, []).append(item)
    return by_bl, all_items


def copy_pdf(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def move_pdf(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dst))


def merge_pdfs(paths: List[Path], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    merger = PdfMerger()
    try:
        for p in paths:
            if p.exists():
                merger.append(str(p))
        merger.write(str(output_path))
    finally:
        merger.close()


def find_duplicates(items: List[SourcePdf]) -> List[str]:
    seen = {}
    dups = []
    for item in items:
        if item.kind != "DPW":
            continue
        ref = item.invoice_ref
        if not ref:
            continue
        if ref in seen:
            dups.append(ref)
        else:
            seen[ref] = item.path
    return sorted(set(dups))


def process_invoice_batch(
    main_root: Path,
    source_root: Path,
    output_root: Path,
    move_main_invoice: bool = True,
) -> List[FolderReport]:
    """
    Desktop/server filesystem mode.

    - Each main PDF becomes its own output folder.
    - The main PDF is moved into that folder and renamed 1.pdf when move_main_invoice=True.
      If False, it is copied. Web-upload mode usually uses copy because browser uploads are temp files.
    - Matching source PDFs are copied by BL, renamed Mawani.pdf / DPW 1.pdf / DPW 2.pdf, then merged.
    """
    reports: List[FolderReport] = []
    output_root.mkdir(parents=True, exist_ok=True)

    source_by_bl, _ = index_source_pdfs(source_root)

    for main_pdf in list_pdfs(main_root):
        main_text = extract_text_first_pages(main_pdf, max_pages=2)
        bl = extract_bl_from_text(main_text)
        folder_name = safe_name(main_pdf.stem)
        folder = output_root / folder_name
        folder.mkdir(parents=True, exist_ok=True)

        notes = []
        status = "OK"

        main_dest = folder / "1.pdf"
        try:
            if move_main_invoice:
                move_pdf(main_pdf, main_dest)
            else:
                copy_pdf(main_pdf, main_dest)
        except Exception as exc:
            status = "ERROR"
            notes.append(f"Could not place main invoice as 1.pdf: {exc}")

        if not bl:
            reports.append(FolderReport(
                main_file=main_pdf.name,
                output_folder=folder.name,
                bl="",
                status="NO_BL_FOUND",
                mawani_count=0,
                dpw_count=0,
                duplicate_dpw_refs="",
                merged_pdf="",
                notes="Could not extract BL from main invoice."
            ))
            continue

        matches = source_by_bl.get(bl, [])
        mawani_items = [m for m in matches if m.kind == "Mawani"]
        dpw_items = [m for m in matches if m.kind == "DPW"]
        other_items = [m for m in matches if m.kind == "Other"]

        if len(mawani_items) == 0:
            notes.append("No Mawani found.")
        if len(mawani_items) > 1:
            status = "WARNING"
            notes.append("More than one Mawani found.")

        duplicates = find_duplicates(dpw_items)
        if duplicates:
            status = "WARNING"
            notes.append("Duplicate DPW invoice refs found.")

        merge_order: List[Path] = []
        if main_dest.exists():
            merge_order.append(main_dest)

        for i, item in enumerate(mawani_items, start=1):
            name = "Mawani.pdf" if i == 1 else f"Mawani {i}.pdf"
            dest = folder / name
            copy_pdf(item.path, dest)
            merge_order.append(dest)

        for i, item in enumerate(dpw_items, start=1):
            dest = folder / f"DPW {i}.pdf"
            copy_pdf(item.path, dest)
            merge_order.append(dest)

        for i, item in enumerate(other_items, start=1):
            dest = folder / f"Other {i}.pdf"
            copy_pdf(item.path, dest)
            merge_order.append(dest)
            notes.append("Matched source PDF not classified as Mawani/DPW.")

        merged = output_root / "MERGED_OUTPUT" / f"{folder.name}.pdf"
        try:
            if len(merge_order) >= 1:
                merge_pdfs(merge_order, merged)
            else:
                status = "ERROR"
                notes.append("Nothing to merge.")
        except Exception as exc:
            status = "ERROR"
            notes.append(f"Merge failed: {exc}")

        reports.append(FolderReport(
            main_file=main_pdf.name,
            output_folder=folder.name,
            bl=bl,
            status=status,
            mawani_count=len(mawani_items),
            dpw_count=len(dpw_items),
            duplicate_dpw_refs=", ".join(duplicates),
            merged_pdf=str(merged.relative_to(output_root)) if merged.exists() else "",
            notes=" | ".join(notes)
        ))

    write_report_csv(reports, output_root / "sad3000_report.csv")
    return reports


def write_report_csv(reports: List[FolderReport], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(asdict(reports[0]).keys()) if reports else [
        "main_file", "output_folder", "bl", "status", "mawani_count",
        "dpw_count", "duplicate_dpw_refs", "merged_pdf", "notes"
    ]
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in reports:
            writer.writerow(asdict(r))


def zip_folder(folder: Path) -> bytes:
    mem = io.BytesIO()
    with zipfile.ZipFile(mem, "w", zipfile.ZIP_DEFLATED) as z:
        for path in folder.rglob("*"):
            if path.is_file():
                z.write(path, path.relative_to(folder))
    mem.seek(0)
    return mem.read()
