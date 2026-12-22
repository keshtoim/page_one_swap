"""Постраничный просмотр результата до сохранения."""
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from tkinter import ttk
from typing import Callable, Optional

from PIL import ImageTk

from pdf_maker.core import PdfReplaceError, build_pdf
from pdf_maker.render import render_page


class Preview(ttk.Frame):
    def __init__(self, parent, on_ready: Callable[[bool], None]):
        super().__init__(parent, style="Card.TFrame", padding=12)
        self.on_ready = on_ready
        self.data: Optional[bytes] = None
        self.index = self.count = 0
        self.zoom = 100
        self._timer = None
        self._job = None
        # Все обращения к PDFium выполняются последовательно, вне цикла Tk.
        self._worker = ThreadPoolExecutor(max_workers=1)
        bar = ttk.Frame(self, style="Card.TFrame")
        bar.pack(fill="x", pady=(0, 10))
        ttk.Label(bar, text="Предпросмотр", style="CardBold.TLabel").pack(side="left")
        self.plus = ttk.Button(bar, text="+", width=3, command=lambda: self._scale(25))
        self.fit = ttk.Button(bar, text="Вписать", width=9, command=lambda: self._scale(0))
        self.minus = ttk.Button(bar, text="−", width=3, command=lambda: self._scale(-25))
        for button in (self.plus, self.fit, self.minus):
            button.pack(side="right", padx=2)

        footer = ttk.Frame(self, style="Card.TFrame")
        footer.pack(side="bottom", pady=(10, 0))
        self.prev = ttk.Button(footer, text="←", width=4, command=lambda: self._turn(-1))
        self.prev.pack(side="left")
        self.counter = ttk.Label(footer, style="Card.TLabel", anchor="center", width=17)
        self.counter.pack(side="left")
        self.next = ttk.Button(footer, text="→", width=4, command=lambda: self._turn(1))
        self.next.pack(side="left")

        self.canvas = tk.Canvas(self, width=320, height=200, bg="#e8edf6", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", self._resize)
        self.canvas.bind("<ButtonPress-1>", lambda e: self.canvas.scan_mark(e.x, e.y))
        self.canvas.bind("<B1-Motion>", lambda e: self.canvas.scan_dragto(e.x, e.y, gain=1))
        self.canvas.bind("<MouseWheel>", self._wheel)
        self._message("Выберите оба PDF для предпросмотра")
        self._controls()

    def _controls(self):
        self.counter.configure(text=f"{self.index + 1} из {self.count}" if self.count else "—")
        self.fit.configure(text="Вписать" if self.zoom == 100 else f"{self.zoom}%")
        for button, enabled in ((self.prev, self.index > 0), (self.next, self.index + 1 < self.count),
                                (self.minus, self.count and self.zoom > 50), (self.fit, self.count),
                                (self.plus, self.count and self.zoom < 400)):
            button.state(["!disabled" if enabled else "disabled"])

    def _message(self, text):
        c = self.canvas
        self._photo = None
        c.delete("all")
        c.configure(scrollregion=(0, 0, 0, 0), cursor="")
        c.xview_moveto(0)
        c.yview_moveto(0)
        c.create_text(c.winfo_width() // 2, c.winfo_height() // 2, text=text, tags="message",
                      font=("Segoe UI", 10), fill="#475875", width=280, justify="center")

    def _cancel(self):
        if self._timer is not None:
            self.after_cancel(self._timer)
            self._timer = None
        if self._job is not None:
            self._job.cancel()
            self._job = None

    def load(self, source: str, cover: str):
        self._cancel()
        self.data = None
        self.index = self.count = 0
        self.zoom = 100
        self.on_ready(False)
        self._controls()
        if not source or not cover:
            self._message("Выберите оба PDF для предпросмотра")
            return
        self._message("Подготовка документа…")
        self._timer = self.after(300, self._submit, build_pdf, source, cover)

    def _submit(self, func, *args):
        self._job = self._worker.submit(func, *args)
        self._timer = self.after(30, self._poll)

    def _poll(self):
        if self._job is None:
            return
        if not self._job.done():
            self._timer = self.after(30, self._poll)
            return
        job, self._job, self._timer = self._job, None, None
        try:
            result = job.result()
            if self.data is None:
                self.data = result
                self.on_ready(True)
                self._draw()
            else:
                image, self.count = result
                self._show(ImageTk.PhotoImage(image, master=self))
        except PdfReplaceError as exc:
            self._message(str(exc))
        except Exception as exc:
            self._message(f"Не удалось показать документ: {exc}")

    def _show(self, photo: ImageTk.PhotoImage):
        self._photo = photo
        c = self.canvas
        w = max(c.winfo_width(), photo.width() + 24)
        h = max(c.winfo_height(), photo.height() + 24)
        c.delete("all")
        c.configure(scrollregion=(0, 0, w, h), cursor="fleur" if self.zoom > 100 else "")
        c.create_image(w // 2, h // 2, image=self._photo)
        c.xview_moveto((w - c.winfo_width()) / (2 * w))
        c.yview_moveto(0)
        self._controls()

    def _resize(self, event):
        self.canvas.coords("message", event.width // 2, event.height // 2)
        if self.data is not None:
            self._draw()

    def _draw(self):
        self._cancel()
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        self._timer = self.after(80, self._submit, render_page, self.data, self.index,
                                 max(1, w - 24), max(1, h - 24), self.zoom / 100)

    def _turn(self, delta):
        if 0 <= self.index + delta < self.count:
            self.index += delta
            self._message("Загрузка страницы…")
            self._controls()
            self._draw()

    def _scale(self, delta):
        if self.count:
            self.zoom = max(50, min(400, self.zoom + delta)) if delta else 100
            self._controls()
            self._draw()

    def _wheel(self, event):
        direction = -1 if event.delta > 0 else 1
        if event.state & 4:
            self._scale(-25 * direction)
        elif self.zoom > 100:
            self.canvas.yview_scroll(direction, "units")
        else:
            self._turn(direction)

    def destroy(self):
        self._cancel()
        self._worker.shutdown(wait=False, cancel_futures=True)
        super().destroy()
