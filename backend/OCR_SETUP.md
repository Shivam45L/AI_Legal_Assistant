# Tesseract OCR setup

The backend renders each uploaded PDF page and runs Tesseract OCR on the page image. OCR text found in scans or visible images joins text extracted directly from the PDF, then follows the existing clause, PostgreSQL, ChromaDB, and Q&A flow. Native PDF text is preserved; matching OCR words are filtered to reduce duplication.

## Python packages

From the project root, run `python -m pip install -r requirements.txt`. This installs `pytesseract`, `pypdfium2`, and Pillow.

## Windows Tesseract executable

The Python wrapper does not install the Tesseract executable. Install Tesseract for Windows using the installer linked by the [Tesseract installation documentation](https://github.com/tesseract-ocr/tessdoc/blob/main/Installation.md#windows). Ensure English language data is installed. If `tesseract.exe` is not on PATH, set `TESSERACT_CMD` in the project-root `.env`, for example:

```env
TESSERACT_CMD=C:/Program Files/Tesseract-OCR/tesseract.exe
OCR_LANGUAGE=eng
OCR_RENDER_SCALE=3.0
```

`OCR_LANGUAGE` can name multiple installed languages, such as `eng+hin`; Tesseract needs the trained data for each language. Restart Uvicorn after changing `.env`. For other platforms, see the [official installation guide](https://github.com/tesseract-ocr/tessdoc/blob/main/Installation.md).
