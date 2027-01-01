# Tesseract OCR setup

The worker extracts native text with PDFium first. Tesseract is used only when a page has fewer than 40 alphanumeric characters of native text. Extracted and OCR text are merged while reducing duplicate words. This avoids OCR on most digital PDFs. A text-rich page containing a scanned image may not trigger OCR; this heuristic does not detect every embedded image's text.

The [Docker image](docker/README.md) already installs Tesseract and sets its Linux executable path. No Windows Tesseract installation is needed for Docker processing. The instructions below apply to a worker running directly on Windows.

## Python packages

From the project root, run `python -m pip install -r backend/docker/requirements.txt` for the complete dependency set, including `pytesseract`, `pypdfium2`, and Pillow.

## Windows Tesseract executable

The Python wrapper does not install the Tesseract executable. Install Tesseract for Windows using the installer linked by the [Tesseract installation documentation](https://github.com/tesseract-ocr/tessdoc/blob/main/Installation.md#windows). Ensure English language data is installed. If `tesseract.exe` is not on PATH, set `TESSERACT_CMD` in the project-root `.env`, for example:

```env
TESSERACT_CMD=C:/Program Files/Tesseract-OCR/tesseract.exe
OCR_LANGUAGE=eng
OCR_RENDER_SCALE=3.0
```

`OCR_LANGUAGE` can name multiple installed languages, such as `eng+hin`; Tesseract needs trained data for each language. Docker includes English; extra languages require additional language packages in the image. Restart/rebuild the worker after changing OCR settings. For other platforms, see the [official installation guide](https://github.com/tesseract-ocr/tessdoc/blob/main/Installation.md).
