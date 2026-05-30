"""
OCR App — select a folder, extract text from images, save as .md files.
Requires: Pillow, pytesseract, Tesseract-OCR (see README.md)
"""

import tkinter as tk
from tkinter import ttk, filedialog, scrolledtext, messagebox
import threading
import queue
import os
import subprocess
from pathlib import Path

# ── Subprocess interception to monitor and control Tesseract execution ──────
_original_popen = subprocess.Popen
_active_procs = []
_procs_lock = threading.Lock()

def _patched_popen(args, *pargs, **kwargs):
    is_tesseract = False
    if isinstance(args, (list, tuple)):
        is_tesseract = any("tesseract" in str(arg).lower() for arg in args)
    elif isinstance(args, str):
        is_tesseract = "tesseract" in args.lower()
    else:
        is_tesseract = "tesseract" in str(args).lower()

    proc = _original_popen(args, *pargs, **kwargs)

    if is_tesseract:
        with _procs_lock:
            # Clean up finished processes to avoid memory leaks
            _active_procs[:] = [p for p in _active_procs if p.poll() is None]
            _active_procs.append(proc)

    return proc

subprocess.Popen = _patched_popen

try:
    from PIL import Image, ImageOps, ImageEnhance
    import pytesseract
    OCR_AVAILABLE = True
    # Ensure pytesseract uses our patched Popen
    if hasattr(pytesseract, "subprocess"):
        pytesseract.subprocess.Popen = _patched_popen
    if hasattr(pytesseract, "pytesseract") and hasattr(pytesseract.pytesseract, "subprocess"):
        pytesseract.pytesseract.subprocess.Popen = _patched_popen
except ImportError:
    OCR_AVAILABLE = False

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif", ".webp"}

TESSERACT_PATHS = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    r"C:\Soft\Tesseract-OCR\tesseract.exe",
    r"C:\Users\{}\AppData\Local\Programs\Tesseract-OCR\tesseract.exe".format(
        os.environ.get("USERNAME", "")
    ),
]


def find_tesseract():
    for path in TESSERACT_PATHS:
        if os.path.isfile(path):
            return path
    return None


def preprocess_image(img, auto_rotate=True):
    """Normalise orientation and enhance contrast before OCR."""
    # Honour any EXIF orientation tag (phones/cameras embed this)
    try:
        img = ImageOps.exif_transpose(img)
    except Exception:
        pass

    img = img.convert("RGB")

    if auto_rotate:
        # Ask Tesseract OSD which direction the page is pointing
        try:
            osd = pytesseract.image_to_osd(
                img.convert("L"),
                output_type=pytesseract.Output.DICT,
                nice=0,
            )
            angle = osd.get("rotate", 0)
            if angle:
                img = img.rotate(angle, expand=True)
        except Exception:
            pass

    # Mild contrast boost improves OCR on washed-out scans
    img = ImageEnhance.Contrast(img).enhance(1.4)
    return img


class OCRApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Image to Markdown OCR")
        self.geometry("720x560")
        self.resizable(True, True)
        self.configure(bg="#1e1e2e")

        self._folder = tk.StringVar()
        self._lang = tk.StringVar(value="eng")
        self._overwrite = tk.BooleanVar(value=False)
        self._auto_rotate = tk.BooleanVar(value=True)
        self._running = False
        self._queue = queue.Queue()
        self._skip_requested = False

        self._setup_tesseract()
        self._build_ui()
        self._poll_queue()

    def _setup_tesseract(self):
        if not OCR_AVAILABLE:
            return
        path = find_tesseract()
        if path:
            pytesseract.pytesseract.tesseract_cmd = path

    def _build_ui(self):
        pad = {"padx": 12, "pady": 6}

        # ── Header ──────────────────────────────────────────────────────────
        hdr = tk.Frame(self, bg="#313244", pady=10)
        hdr.pack(fill="x")
        tk.Label(
            hdr,
            text="Image → Markdown OCR",
            bg="#313244",
            fg="#cdd6f4",
            font=("Segoe UI", 15, "bold"),
        ).pack()

        # ── Folder row ──────────────────────────────────────────────────────
        row1 = tk.Frame(self, bg="#1e1e2e")
        row1.pack(fill="x", **pad)
        tk.Label(row1, text="Folder:", bg="#1e1e2e", fg="#a6adc8",
                 font=("Segoe UI", 10)).pack(side="left")
        tk.Entry(
            row1,
            textvariable=self._folder,
            bg="#313244",
            fg="#cdd6f4",
            insertbackground="#cdd6f4",
            relief="flat",
            font=("Segoe UI", 10),
            width=52,
        ).pack(side="left", padx=(6, 6))
        tk.Button(
            row1,
            text="Browse…",
            command=self._browse,
            bg="#89b4fa",
            fg="#1e1e2e",
            activebackground="#74c7ec",
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            padx=10,
        ).pack(side="left")

        # ── Options row ─────────────────────────────────────────────────────
        row2 = tk.Frame(self, bg="#1e1e2e")
        row2.pack(fill="x", **pad)
        tk.Label(row2, text="Language:", bg="#1e1e2e", fg="#a6adc8",
                 font=("Segoe UI", 10)).pack(side="left")
        lang_entry = tk.Entry(
            row2,
            textvariable=self._lang,
            bg="#313244",
            fg="#cdd6f4",
            insertbackground="#cdd6f4",
            relief="flat",
            font=("Segoe UI", 10),
            width=10,
        )
        lang_entry.pack(side="left", padx=(6, 16))
        tk.Label(
            row2,
            text="(e.g. eng, fra, deu+eng)",
            bg="#1e1e2e",
            fg="#6c7086",
            font=("Segoe UI", 9),
        ).pack(side="left")
        tk.Checkbutton(
            row2,
            text="Overwrite existing .md",
            variable=self._overwrite,
            bg="#1e1e2e",
            fg="#a6adc8",
            selectcolor="#313244",
            activebackground="#1e1e2e",
            activeforeground="#cdd6f4",
            font=("Segoe UI", 9),
        ).pack(side="right")
        tk.Checkbutton(
            row2,
            text="Auto-rotate",
            variable=self._auto_rotate,
            bg="#1e1e2e",
            fg="#a6adc8",
            selectcolor="#313244",
            activebackground="#1e1e2e",
            activeforeground="#cdd6f4",
            font=("Segoe UI", 9),
        ).pack(side="right", padx=(0, 12))

        # ── Progress ─────────────────────────────────────────────────────────
        prog_frame = tk.Frame(self, bg="#1e1e2e")
        prog_frame.pack(fill="x", padx=12, pady=(0, 4))
        self._status_var = tk.StringVar(value="Ready.")
        tk.Label(
            prog_frame,
            textvariable=self._status_var,
            bg="#1e1e2e",
            fg="#a6adc8",
            font=("Segoe UI", 9),
            anchor="w",
        ).pack(fill="x")
        self._progress = ttk.Progressbar(prog_frame, mode="determinate", length=100)
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(
            "TProgressbar", troughcolor="#313244", background="#89b4fa", thickness=8
        )
        self._progress.pack(fill="x", pady=(2, 0))

        # ── Log ──────────────────────────────────────────────────────────────
        log_frame = tk.Frame(self, bg="#1e1e2e")
        log_frame.pack(fill="both", expand=True, padx=12, pady=(4, 0))
        self._log = scrolledtext.ScrolledText(
            log_frame,
            bg="#181825",
            fg="#cdd6f4",
            insertbackground="#cdd6f4",
            font=("Consolas", 9),
            relief="flat",
            state="disabled",
            wrap="word",
        )
        self._log.pack(fill="both", expand=True)
        # colour tags
        self._log.tag_config("ok", foreground="#a6e3a1")
        self._log.tag_config("skip", foreground="#f9e2af")
        self._log.tag_config("err", foreground="#f38ba8")
        self._log.tag_config("info", foreground="#89dceb")

        # ── Buttons ───────────────────────────────────────────────────────────
        btn_frame = tk.Frame(self, bg="#1e1e2e")
        btn_frame.pack(fill="x", padx=12, pady=10)
        self._start_btn = tk.Button(
            btn_frame,
            text="Start OCR",
            command=self._start,
            bg="#a6e3a1",
            fg="#1e1e2e",
            activebackground="#94e2d5",
            relief="flat",
            font=("Segoe UI", 10, "bold"),
            padx=18,
            pady=4,
        )
        self._start_btn.pack(side="left")
        self._skip_btn = tk.Button(
            btn_frame,
            text="Skip Image",
            command=self._skip,
            bg="#f9e2af",
            fg="#1e1e2e",
            activebackground="#f9e2af",
            relief="flat",
            font=("Segoe UI", 10, "bold"),
            padx=18,
            pady=4,
            state="disabled",
        )
        self._skip_btn.pack(side="left", padx=(8, 0))
        tk.Button(
            btn_frame,
            text="Clear Log",
            command=self._clear_log,
            bg="#45475a",
            fg="#cdd6f4",
            activebackground="#585b70",
            relief="flat",
            font=("Segoe UI", 9),
            padx=12,
            pady=4,
        ).pack(side="left", padx=(8, 0))
        tk.Button(
            btn_frame,
            text="Open Folder",
            command=self._open_folder,
            bg="#45475a",
            fg="#cdd6f4",
            activebackground="#585b70",
            relief="flat",
            font=("Segoe UI", 9),
            padx=12,
            pady=4,
        ).pack(side="left", padx=(8, 0))

    # ── Helpers ──────────────────────────────────────────────────────────────

    def _browse(self):
        folder = filedialog.askdirectory(title="Select image folder")
        if folder:
            self._folder.set(folder)

    def _open_folder(self):
        folder = self._folder.get().strip()
        if folder and os.path.isdir(folder):
            os.startfile(folder)

    def _clear_log(self):
        self._log.configure(state="normal")
        self._log.delete("1.0", "end")
        self._log.configure(state="disabled")

    def _log_line(self, text, tag="info"):
        self._log.configure(state="normal")
        self._log.insert("end", text + "\n", tag)
        self._log.see("end")
        self._log.configure(state="disabled")

    def _poll_queue(self):
        try:
            while True:
                msg = self._queue.get_nowait()
                kind = msg.get("kind")
                if kind == "log":
                    self._log_line(msg["text"], msg.get("tag", "info"))
                elif kind == "status":
                    self._status_var.set(msg["text"])
                elif kind == "progress":
                    self._progress["value"] = msg["value"]
                elif kind == "done":
                    self._running = False
                    self._start_btn.configure(state="normal")
                    self._skip_btn.configure(state="disabled")
                    self._status_var.set(msg["text"])
        except Exception:
            pass
        self.after(100, self._poll_queue)

    # ── OCR worker ───────────────────────────────────────────────────────────

    def _start(self):
        if not OCR_AVAILABLE:
            messagebox.showerror(
                "Missing dependencies",
                "Install dependencies first:\n\npip install Pillow pytesseract\n\n"
                "Then install Tesseract-OCR from:\n"
                "https://github.com/UB-Mannheim/tesseract/wiki",
            )
            return

        folder = self._folder.get().strip()
        if not folder or not os.path.isdir(folder):
            messagebox.showwarning("No folder", "Please select a valid folder first.")
            return

        if find_tesseract() is None:
            messagebox.showerror(
                "Tesseract not found",
                "Tesseract-OCR executable was not found.\n\n"
                "Download and install it from:\n"
                "https://github.com/UB-Mannheim/tesseract/wiki\n\n"
                "Default install path:\n"
                r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            )
            return

        self._running = True
        self._skip_requested = False
        self._start_btn.configure(state="disabled")
        self._skip_btn.configure(state="normal")
        self._progress["value"] = 0
        threading.Thread(
            target=self._worker,
            args=(
                folder,
                self._lang.get().strip() or "eng",
                self._overwrite.get(),
                self._auto_rotate.get(),
            ),
            daemon=True,
        ).start()

    def _skip(self):
        if not self._running:
            return

        self._skip_requested = True
        self._queue.put({
            "kind": "log",
            "text": ">> Skip button clicked. Interrupting current OCR process...",
            "tag": "info",
        })

        # Terminate any active tesseract processes
        with _procs_lock:
            for proc in _active_procs:
                if proc.poll() is None:
                    try:
                        proc.terminate()
                    except Exception:
                        pass
            _active_procs.clear()

    def _worker(self, folder, lang, overwrite, auto_rotate):
        q = self._queue
        images = [
            p
            for p in Path(folder).iterdir()
            if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
        ]
        images.sort(key=lambda p: p.name.lower())
        total = len(images)

        if total == 0:
            q.put({"kind": "log", "text": "No images found in folder.", "tag": "err"})
            q.put({"kind": "done", "text": "Done — no images found."})
            return

        q.put({"kind": "log", "text": f"Found {total} image(s). Starting OCR…", "tag": "info"})

        ok_count = skip_count = err_count = 0

        for idx, img_path in enumerate(images, start=1):
            if self._skip_requested:
                self._skip_requested = False
                q.put({
                    "kind": "log",
                    "text": f"  SKIP  {img_path.name} (skipped by user)",
                    "tag": "skip",
                })
                skip_count += 1
                continue

            md_path = img_path.with_suffix(".md")
            pct = int(idx / total * 100)
            q.put({"kind": "status", "text": f"[{idx}/{total}] Processing {img_path.name}…"})
            q.put({"kind": "progress", "value": pct})

            if md_path.exists() and not overwrite:
                q.put({
                    "kind": "log",
                    "text": f"  SKIP  {img_path.name} → {md_path.name} already exists",
                    "tag": "skip",
                })
                skip_count += 1
                continue

            try:
                img = Image.open(img_path)
                if self._skip_requested:
                    raise RuntimeError("Skipped by user")

                img = preprocess_image(img, auto_rotate=auto_rotate)
                if self._skip_requested:
                    raise RuntimeError("Skipped by user")

                text = pytesseract.image_to_string(img, lang=lang)
                if self._skip_requested:
                    raise RuntimeError("Skipped by user")

                text = text.strip()

                md_content = (
                    f"# {img_path.stem}\n\n"
                    f"*Source: `{img_path.name}`*\n\n"
                    "---\n\n"
                    f"{text}\n"
                )
                md_path.write_text(md_content, encoding="utf-8")
                q.put({
                    "kind": "log",
                    "text": f"  OK    {img_path.name} → {md_path.name} ({len(text)} chars)",
                    "tag": "ok",
                })
                ok_count += 1
            except Exception as exc:
                if self._skip_requested:
                    self._skip_requested = False
                    q.put({
                        "kind": "log",
                        "text": f"  SKIP  {img_path.name} (skipped by user)",
                        "tag": "skip",
                    })
                    skip_count += 1
                else:
                    q.put({
                        "kind": "log",
                        "text": f"  ERR   {img_path.name}: {exc}",
                        "tag": "err",
                    })
                    err_count += 1

        summary = f"Done — {ok_count} extracted, {skip_count} skipped, {err_count} errors."
        q.put({"kind": "log", "text": "\n" + summary, "tag": "info"})
        q.put({"kind": "done", "text": summary})


if __name__ == "__main__":
    app = OCRApp()
    app.mainloop()
