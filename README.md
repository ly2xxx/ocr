# Image → Markdown OCR

Extract text from images and save each result as a `.md` file alongside the original.

## Setup

### 1. Install Tesseract-OCR

Download the Windows installer from:
**https://github.com/UB-Mannheim/tesseract/wiki**

- Install to the default path: `C:\Program Files\Tesseract-OCR\`
- Optional: tick extra language packs during install (default is English only)

### 2. Install Python dependencies

```powershell
uv sync
```

### 3. Run the app

```powershell
uv run ocr_app.py
```

## Usage

1. Click **Browse…** and select a folder containing images
2. Set the **Language** code (default `eng`; use `+` for multiple, e.g. `eng+fra`)
3. Tick **Overwrite existing .md** if you want to re-process files
4. Click **Start OCR**

Each image produces a sibling `.md` file:

```
photos/
  receipt.png   →  receipt.md
  scan.jpg      →  scan.jpg.md   (actually scan.md)
```

## Supported formats

`.jpg` `.jpeg` `.png` `.bmp` `.tiff` `.tif` `.webp`

## Language codes

| Language    | Code  |
|-------------|-------|
| English     | eng   |
| French      | fra   |
| German      | deu   |
| Spanish     | spa   |
| Chinese Simplified | chi_sim |
| Japanese    | jpn   |

Combine with `+`: `eng+fra`
