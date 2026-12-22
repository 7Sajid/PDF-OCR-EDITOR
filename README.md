# Folio PDF Editor

A Windows desktop editor for PDF text and scanned pages. It uses PySide6 for the interface and PyMuPDF for PDF rendering, editing and local OCR. No cloud account or Adobe installation is required.

- Select existing text or group compatible lines into a paragraph. Preview changes, adjust size, color and alignment, wrap or fit text, and undo edits.
- Reuse available embedded glyphs or installed fonts, or choose a TTF/OTF file.
- Recognize English and Bangla on one page or across a document. Search recognized text and optionally include an invisible search layer in the exported copy.
- Open PDFs, PNGs, JPEGs, BMPs and TIFFs. Export to a separate PDF without overwriting the original.

## Run from source

Tested on Windows 11 x64 with Python 3.14. Run these commands in PowerShell with Python 3.14 available as `python`:

```powershell
git clone https://github.com/7Sajid/PDF-OCR-EDITOR.git
cd PDF-OCR-EDITOR
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe make_sample.py
.\.venv\Scripts\python.exe editor.py
```

`make_sample.py` generates `Try Folio.pdf` and the application icon. Click **Try a sample** to edit native text on page one, then use **OCR page** on page two. See [START HERE](START%20HERE.txt) for shortcuts and usage.

## Build the Windows launcher and run tests

Run from the same directory after the setup above. The launcher uses the .NET Framework C# compiler on Windows and starts the Python environment beside it. It is not a standalone bundle.

```powershell
$csc = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
& $csc /nologo /target:winexe '/out:PDF Editor.exe' /win32icon:folio.ico /reference:System.Windows.Forms.dll Launch.cs
.\.venv\Scripts\python.exe -m pytest -q
& '.\PDF Editor.exe' --self-test
```

The tests use Windows fonts including Arial and Nirmala UI, a desktop session, the generated sample, and the compiled launcher. The application and tests do not require user PDFs.

## Limits and third-party assets

Use upright, unencrypted PDFs that permit editing. Font matching depends on available glyphs. Scans do not contain the original font: proofread OCR text and inspect the background before saving. Reflow is local to the selected block. Editing can invalidate digital signatures. This is not a secure redaction tool.

- [Tesseract fast language data](https://github.com/tesseract-ocr/tessdata_fast): English and Bengali, [Apache 2.0](tessdata/LICENSE.txt).
- [Noto Sans Bengali](https://github.com/notofonts/noto-fonts): [SIL Open Font License](fonts/LICENSE.txt).
- Python dependencies are installed separately. Review their license terms, including those of PyMuPDF/MuPDF and Qt for Python, before redistribution. Use fonts you are permitted to embed.
