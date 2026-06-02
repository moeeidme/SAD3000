
from __future__ import annotations

import io
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

from sad3000_core import process_invoice_batch, unzip_to_temp, zip_folder


st.set_page_config(
    page_title="SAD 3000 - One Click Invoice Find & Merge",
    page_icon="📄",
    layout="wide",
)

st.title("📄 SAD 3000")
st.caption("One-click invoice finder & merger: main invoice → 1.pdf, auto-find Mawani/DPW by BL, smart merge, and report.")

with st.expander("How to use", expanded=True):
    st.markdown(
        """
        1. Upload a ZIP containing the **main invoices**.
        2. Upload a ZIP containing the **source attachments**: Mawani and DPW PDFs.
        3. Click **Run One-Click Find & Merge**.
        4. Download the output ZIP containing:
           - One folder per invoice.
           - `1.pdf` as the main invoice.
           - `Mawani.pdf`, `DPW 1.pdf`, `DPW 2.pdf`, etc.
           - `MERGED_OUTPUT/` with final merged PDFs.
           - `sad3000_report.csv` with warnings and status.
        """
    )

st.warning(
    "Web app note: browsers do not allow a website to move files directly from your computer. "
    "So the web version uses the uploaded copy and places it as `1.pdf` in the output ZIP. "
    "The desktop version can truly move the original file."
)

main_zip = st.file_uploader("Upload ZIP of main invoices", type=["zip"])
source_zip = st.file_uploader("Upload ZIP of Mawani / DPW source attachments", type=["zip"])

col1, col2 = st.columns([1, 3])
run = col1.button("🚀 Run One-Click Find & Merge", type="primary", use_container_width=True)

if run:
    if not main_zip or not source_zip:
        st.error("Upload both ZIP files first.")
        st.stop()

    with st.spinner("SAD 3000 is hunting BLs, renaming PDFs, merging files, and preparing the report..."):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            main_root = tmp / "main_invoices"
            source_root = tmp / "source_pdfs"
            output_root = tmp / "SAD3000_OUTPUT"
            main_root.mkdir()
            source_root.mkdir()
            output_root.mkdir()

            unzip_to_temp(main_zip.read(), main_root)
            unzip_to_temp(source_zip.read(), source_root)

            reports = process_invoice_batch(
                main_root=main_root,
                source_root=source_root,
                output_root=output_root,
                move_main_invoice=False,  # web uploads are temp copies; output still gets 1.pdf
            )

            df = pd.DataFrame([r.__dict__ for r in reports])
            output_zip_bytes = zip_folder(output_root)

    st.success("Done. Download the output ZIP below.")

    if not df.empty:
        st.subheader("Report")
        st.dataframe(df, use_container_width=True)

        warnings = df[df["status"] != "OK"]
        if not warnings.empty:
            st.subheader("Warnings to inspect")
            st.dataframe(warnings, use_container_width=True)

    st.download_button(
        "⬇️ Download SAD3000 Output ZIP",
        data=output_zip_bytes,
        file_name="SAD3000_OUTPUT.zip",
        mime="application/zip",
        use_container_width=True,
    )
