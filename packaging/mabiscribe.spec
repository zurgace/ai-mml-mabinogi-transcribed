# PyInstaller spec for the Windows download, run by packaging/build.sh: one folder holding
# mabiscribe.exe (command line) and mabiscribe-gui.exe (the window), which share their libraries.
import os

from PyInstaller.utils.hooks import collect_data_files

# Basic Pitch's model, and resampy's filters, which they load at run time.
datas = collect_data_files("basic_pitch") + collect_data_files("resampy")
cli = Analysis([os.path.join(SPECPATH, "run_cli.py")], datas=datas)
# Qt Multimedia plays the song the player opened (compare.py imports it only when it is needed), with
# the LGPL FFmpeg libraries that come with PySide6.
# verovio draws the sheet music (sheet.py imports it only when it is needed), with its fonts in its data folder.
gui = Analysis([os.path.join(SPECPATH, "run_gui.py")], datas=datas + collect_data_files("verovio"),
               hiddenimports=["PySide6.QtMultimedia", "verovio"])
cli_exe = EXE(PYZ(cli.pure), cli.scripts, [], exclude_binaries=True, name="mabiscribe", console=True)
gui_exe = EXE(PYZ(gui.pure), gui.scripts, [], exclude_binaries=True, name="mabiscribe-gui", console=False)
COLLECT(cli_exe, cli.binaries, cli.datas, gui_exe, gui.binaries, gui.datas, name="mabiscribe")
