"""PyInstaller hook: bundle native TkDnD libraries and Tcl files."""

from PyInstaller.utils.hooks import collect_data_files

datas = collect_data_files("tkinterdnd2")
