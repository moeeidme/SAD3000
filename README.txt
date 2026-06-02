
SAD 3000 - One Click Invoice Find & Merge
=========================================

What this upgrade does
----------------------
- Takes main invoice PDFs.
- Extracts the BL from each main invoice.
- Creates one output folder per main invoice.
- Places the main invoice as `1.pdf`.
- Finds matching Mawani/DPW source PDFs by the same BL.
- Renames matches:
  - Mawani.pdf
  - Mawani 2.pdf if duplicate Mawani is found
  - DPW 1.pdf, DPW 2.pdf, etc.
- Merges in this order:
  1. 1.pdf
  2. Mawani PDFs
  3. DPW PDFs
  4. Other matched PDFs
- Exports:
  - final merged PDFs in `MERGED_OUTPUT`
  - `sad3000_report.csv`

Important move/copy rule
------------------------
Desktop/server CLI:
- By default, the main invoice is MOVED into its output folder and renamed `1.pdf`.
- Use `--copy-main` only if you want to preserve original main files.

Web app:
- A website cannot directly move files from your computer.
- The uploaded file copy is placed as `1.pdf` in the output ZIP.
- Your original local files remain untouched.

Run as web app
--------------
1. Install:
   pip install -r requirements.txt

2. Run:
   streamlit run sad3000_web_app.py

3. Open the local URL Streamlit gives you.

Run as desktop/server CLI
-------------------------
python sad3000_cli.py --main "C:\Path\MainInvoices" --source "C:\Path\SourcePDFs" --output "C:\Path\SAD3000_OUTPUT"

To copy instead of moving main invoices:
python sad3000_cli.py --main "C:\Path\MainInvoices" --source "C:\Path\SourcePDFs" --output "C:\Path\SAD3000_OUTPUT" --copy-main

Folder upload recommendation for web
------------------------------------
Create two ZIP files:
1. Main_Invoices.zip
2. Source_Attachments.zip

The source ZIP can include subfolders like:
- Mawani/
- DPW/

The app will search recursively inside the ZIP.
