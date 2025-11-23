import streamlit as st
import pandas as pd
from pathlib import Path
import subprocess
import tempfile

st.set_page_config(page_title="Folder PDF OCR (in-place)", layout="wide")

st.title("📄 Folder PDF OCR (process in place)")

st.markdown(
    """
    Point this at a root folder and it will:
    - Find all PDFs (optionally in subfolders)
    - Skip ones that already look processed
    - Create OCR'd copies **in the same folder** with a suffix in the name.
    """
)

# ─────────────────────────
# Sidebar: settings
# ─────────────────────────
with st.sidebar:
    st.header("Settings")

    root_folder_str = st.text_input(
        "Root folder to scan",
        value="WATAC",   # change this default to whatever makes sense on your machine
        help="Example (macOS): /Users/yourname/Documents/WATAC",
    )

    recurse = st.checkbox(
        "Recurse into subfolders",
        value=True,
        help="If checked, scan all subfolders with rglob('*.pdf').",
    )

    suffix = st.text_input(
        "Suffix for OCR files",
        value="_OCR",
        help="This is appended before .pdf, e.g. file_OCR.pdf",
    )

    language = st.text_input(
        "OCR language(s)",
        value="eng",
        help="Same as ocrmypdf -l, e.g. 'eng', 'eng+fra'.",
    )

    skip_text = st.checkbox(
        "Skip pages that already have text (--skip-text)",
        value=True
    )

    deskew = st.checkbox(
        "Deskew pages (--deskew)",
        value=True
    )

    force_ocr = st.checkbox(
        "Force re-OCR even if text is present (--force-ocr)",
        value=False,
        help="Use with care; can make files bigger or slower to open."
    )

st.divider()

# ─────────────────────────
# Scan for PDFs
# ─────────────────────────
root_path = Path(root_folder_str).expanduser()

if not root_path.exists() or not root_path.is_dir():
    st.error("Root folder does not exist or is not a directory. Double-check the path.")
else:
    # Find pdfs
    if recurse:
        pdf_paths = sorted(root_path.rglob("*.pdf"))
    else:
        pdf_paths = sorted(root_path.glob("*.pdf"))

    # Filter out already-processed files (by suffix in stem)
    if suffix:
        pdf_paths = [p for p in pdf_paths if suffix.lower() not in p.stem.lower()]

    total_found = len(pdf_paths)

    if total_found == 0:
        st.info("No PDFs found that need processing (or everything already has the suffix).")
    else:
        st.write(f"**Found {total_found} PDF file(s) to OCR.**")
        preview_df = pd.DataFrame({
            "folder": [str(p.parent.relative_to(root_path)) for p in pdf_paths],
            "file": [p.name for p in pdf_paths],
            "will_write": [
                p.with_name(p.stem + suffix + p.suffix).name for p in pdf_paths
            ],
        })
        st.dataframe(preview_df, use_container_width=True, height=300)

        run = st.button(f"🚀 Run OCR on {total_found} file(s)")

        if run:
            results = []
            progress = st.progress(0.0)
            status_box = st.empty()

            for i, input_pdf in enumerate(pdf_paths, start=1):
                output_pdf = input_pdf.with_name(input_pdf.stem + suffix + input_pdf.suffix)

                # Avoid clobbering if something already exists
                output_pdf.parent.mkdir(parents=True, exist_ok=True)

                # Write input to a temp file in case ocrmypdf dislikes read-only streams
                with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
                    tmp.write(input_pdf.read_bytes())
                    tmp_path = Path(tmp.name)

                cmd = ["ocrmypdf"]

                if skip_text:
                    cmd.append("--skip-text")
                if deskew:
                    cmd.append("--deskew")
                if force_ocr:
                    cmd.append("--force-ocr")

                cmd.extend(["-l", language])
                cmd.extend([str(tmp_path), str(output_pdf)])

                try:
                    completed = subprocess.run(
                        cmd,
                        check=True,
                        capture_output=True,
                        text=True,
                    )
                    status = "ok"
                    msg = completed.stderr.strip() or "Completed"
                except subprocess.CalledProcessError as e:
                    status = "error"
                    msg = (e.stderr or str(e)).strip()

                # Clean up temp file
                try:
                    tmp_path.unlink(missing_ok=True)
                except TypeError:
                    if tmp_path.exists():
                        tmp_path.unlink()

                results.append(
                    {
                        "input": str(input_pdf),
                        "output": str(output_pdf),
                        "status": status,
                        "message": msg,
                    }
                )

                progress.progress(i / total_found)
                status_box.write(f"Processing {i}/{total_found}: `{input_pdf.name}` → `{output_pdf.name}`")

            st.success("Batch OCR finished.")
            st.dataframe(pd.DataFrame(results), use_container_width=True)
