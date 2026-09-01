#!/usr/bin/env python3
"""Drag-and-drop desktop interface for PPT Photo Corrector."""

from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from ppt_photo_corrector import IMAGE_SUFFIXES, process_image_file

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
except ImportError:  # The file picker remains usable without drag-and-drop.
    DND_FILES = None
    TkinterDnD = None


def normalize_image_paths(paths: list[str | Path]) -> list[Path]:
    """Return supported, existing image paths without duplicates."""
    result: list[Path] = []
    seen: set[Path] = set()
    for raw_path in paths:
        path = Path(raw_path).expanduser().resolve()
        if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES and path not in seen:
            result.append(path)
            seen.add(path)
    return result


def output_directory_for(paths: list[Path]) -> Path:
    """Store a GUI batch beside its first input image."""
    if not paths:
        raise ValueError("尚未选择图片")
    return paths[0].parent / "corrected"


def open_directory(path: Path) -> None:
    if sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    elif os.name == "nt":
        os.startfile(path)  # type: ignore[attr-defined]
    else:
        subprocess.Popen(["xdg-open", str(path)])


class CorrectorApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.paths: list[Path] = []
        self.events: queue.Queue[tuple[str, object]] = queue.Queue()
        self.output_dir: Path | None = None

        root.title("PPT 图片矫正与去频闪")
        root.geometry("820x700")
        root.minsize(720, 640)
        self._configure_style()
        self._build_ui()
        self._enable_drop()
        self.root.after(100, self._poll_events)

    def _configure_style(self) -> None:
        style = ttk.Style(self.root)
        if "aqua" in style.theme_names():
            style.theme_use("aqua")
        style.configure("Title.TLabel", font=("TkDefaultFont", 20, "bold"))
        style.configure("Hint.TLabel", foreground="#64748b")
        style.configure("Primary.TButton", font=("TkDefaultFont", 12, "bold"))

    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, padding=22)
        outer.pack(fill="both", expand=True)

        ttk.Label(outer, text="PPT 图片矫正与去频闪", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            outer,
            text="拖入一张或多张图片，自动拉正 PPT 并降低投影频闪条纹",
            style="Hint.TLabel",
        ).pack(anchor="w", pady=(4, 16))

        self.drop_zone = tk.Label(
            outer,
            text="将图片拖到这里\n\n或点击下方“选择图片”",
            font=("TkDefaultFont", 15),
            fg="#2563eb",
            bg="#eff6ff",
            relief="groove",
            bd=2,
            height=6,
        )
        self.drop_zone.pack(fill="x")

        actions = ttk.Frame(outer)
        actions.pack(fill="x", pady=(12, 8))
        ttk.Button(actions, text="选择图片…", command=self._choose_files).pack(side="left")
        ttk.Button(actions, text="移除选中", command=self._remove_selected).pack(side="left", padx=8)
        ttk.Button(actions, text="清空", command=self._clear).pack(side="left")
        self.count_label = ttk.Label(actions, text="0 张图片", style="Hint.TLabel")
        self.count_label.pack(side="right")

        list_frame = ttk.Frame(outer)
        list_frame.pack(fill="both", expand=True)
        self.file_list = tk.Listbox(list_frame, selectmode=tk.EXTENDED, height=8)
        scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=self.file_list.yview)
        self.file_list.configure(yscrollcommand=scrollbar.set)
        self.file_list.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        options = ttk.LabelFrame(outer, text="处理选项", padding=10)
        options.pack(fill="x", pady=12)
        ttk.Label(options, text="PPT 比例").grid(row=0, column=0, sticky="w")
        self.aspect_var = tk.StringVar(value="16:9")
        ttk.Combobox(
            options, textvariable=self.aspect_var, values=("16:9", "4:3", "auto"),
            width=8, state="readonly",
        ).grid(row=0, column=1, padx=(8, 24))
        ttk.Label(options, text="去频闪强度").grid(row=0, column=2, sticky="w")
        self.strength_var = tk.DoubleVar(value=1.05)
        ttk.Spinbox(options, from_=0.0, to=1.5, increment=0.05, textvariable=self.strength_var, width=7).grid(
            row=0, column=3, padx=(8, 24)
        )
        self.debug_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(options, text="保存角点检查图", variable=self.debug_var).grid(row=0, column=4, sticky="w")

        self.output_label = ttk.Label(outer, text="输出：选择图片后显示", style="Hint.TLabel")
        self.output_label.pack(anchor="w")
        self.progress = ttk.Progressbar(outer, mode="determinate")
        self.progress.pack(fill="x", pady=(8, 5))
        self.status_label = ttk.Label(outer, text="就绪", style="Hint.TLabel")
        self.status_label.pack(anchor="w")

        bottom = ttk.Frame(outer)
        bottom.pack(fill="x", pady=(12, 0))
        self.open_button = ttk.Button(bottom, text="打开输出文件夹", command=self._open_output, state="disabled")
        self.open_button.pack(side="left")
        self.start_button = ttk.Button(
            bottom, text="开始处理", command=self._start, style="Primary.TButton", state="disabled"
        )
        self.start_button.pack(side="right")

        if TkinterDnD is None:
            self.drop_zone.configure(text="拖拽组件未安装\n\n请点击下方“选择图片”")

    def _enable_drop(self) -> None:
        if DND_FILES is None:
            return
        for widget in (self.root, self.drop_zone, self.file_list):
            widget.drop_target_register(DND_FILES)  # type: ignore[attr-defined]
            widget.dnd_bind("<<Drop>>", self._on_drop)  # type: ignore[attr-defined]

    def _on_drop(self, event: object) -> None:
        data = getattr(event, "data", "")
        dropped = list(self.root.tk.splitlist(data))
        self._add_paths(dropped)

    def _choose_files(self) -> None:
        patterns = " ".join(f"*{suffix}" for suffix in sorted(IMAGE_SUFFIXES))
        selected = filedialog.askopenfilenames(
            title="选择一张或多张图片",
            filetypes=(("支持的图片", patterns), ("所有文件", "*.*")),
        )
        self._add_paths(list(selected))

    def _add_paths(self, raw_paths: list[str | Path]) -> None:
        existing = set(self.paths)
        added = [path for path in normalize_image_paths(raw_paths) if path not in existing]
        if not added:
            if raw_paths:
                self.status_label.configure(text="未发现支持的图片文件")
            return
        self.paths.extend(added)
        self._refresh_list()
        self.status_label.configure(text=f"已添加 {len(added)} 张图片")

    def _remove_selected(self) -> None:
        selected = set(self.file_list.curselection())
        self.paths = [path for index, path in enumerate(self.paths) if index not in selected]
        self._refresh_list()

    def _clear(self) -> None:
        self.paths.clear()
        self._refresh_list()
        self.status_label.configure(text="已清空")

    def _refresh_list(self) -> None:
        self.file_list.delete(0, tk.END)
        for path in self.paths:
            self.file_list.insert(tk.END, str(path))
        self.count_label.configure(text=f"{len(self.paths)} 张图片")
        state = "normal" if self.paths else "disabled"
        self.start_button.configure(state=state)
        if self.paths:
            self.output_dir = output_directory_for(self.paths)
            self.output_label.configure(text=f"输出：{self.output_dir}")
        else:
            self.output_dir = None
            self.output_label.configure(text="输出：选择图片后显示")

    def _start(self) -> None:
        if not self.paths or self.output_dir is None:
            return
        try:
            strength = float(self.strength_var.get())
            if not 0 <= strength <= 1.5:
                raise ValueError
        except (tk.TclError, ValueError):
            messagebox.showerror("参数错误", "去频闪强度应在 0 到 1.5 之间。")
            return

        batch = list(self.paths)
        output_dir = self.output_dir
        self._set_busy(True)
        self.progress.configure(maximum=len(batch), value=0)
        self.status_label.configure(text="正在准备处理…")
        worker = threading.Thread(
            target=self._process_batch,
            args=(batch, output_dir, self.aspect_var.get(), strength, self.debug_var.get()),
            daemon=True,
        )
        worker.start()

    def _process_batch(
        self, paths: list[Path], output_dir: Path, aspect: str, strength: float, debug: bool
    ) -> None:
        failures: list[tuple[Path, str]] = []
        for index, source in enumerate(paths, start=1):
            self.events.put(("progress", (index - 1, f"正在处理：{source.name}")))
            try:
                process_image_file(
                    source,
                    output_dir,
                    aspect_value=aspect,
                    flicker_strength=strength,
                    debug=debug,
                )
            except Exception as error:
                failures.append((source, str(error)))
            self.events.put(("progress", (index, f"已完成 {index}/{len(paths)}")))
        self.events.put(("done", (output_dir, failures, len(paths))))

    def _poll_events(self) -> None:
        try:
            while True:
                event, payload = self.events.get_nowait()
                if event == "progress":
                    value, text = payload  # type: ignore[misc]
                    self.progress.configure(value=value)
                    self.status_label.configure(text=text)
                elif event == "done":
                    output_dir, failures, total = payload  # type: ignore[misc]
                    self._finish(output_dir, failures, total)
        except queue.Empty:
            pass
        self.root.after(100, self._poll_events)

    def _finish(self, output_dir: Path, failures: list[tuple[Path, str]], total: int) -> None:
        self._set_busy(False)
        self.output_dir = output_dir
        self.open_button.configure(state="normal")
        succeeded = total - len(failures)
        self.status_label.configure(text=f"处理完成：成功 {succeeded} 张，失败 {len(failures)} 张")
        if failures:
            details = "\n".join(f"• {path.name}: {error}" for path, error in failures[:8])
            messagebox.showwarning("部分图片处理失败", f"成功 {succeeded} 张，失败 {len(failures)} 张。\n\n{details}")
        else:
            messagebox.showinfo("处理完成", f"已完成 {succeeded} 张图片。\n\n输出目录：\n{output_dir}")

    def _set_busy(self, busy: bool) -> None:
        self.start_button.configure(state="disabled" if busy else ("normal" if self.paths else "disabled"))

    def _open_output(self) -> None:
        if self.output_dir and self.output_dir.exists():
            try:
                open_directory(self.output_dir)
            except OSError as error:
                messagebox.showerror("无法打开文件夹", str(error))


def main() -> int:
    if TkinterDnD is not None:
        root = TkinterDnD.Tk()
    else:
        root = tk.Tk()
    CorrectorApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
