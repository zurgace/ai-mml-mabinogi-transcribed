# PyInstaller spec for the Windows download, run by packaging/build.sh: one folder holding
# mabiscribe.exe (command line) and mabiscribe-gui.exe (the window), which share their libraries.
import os

from PyInstaller.utils.hooks import collect_data_files

# Basic Pitch's model, and resampy's filters, which they load at run time.
datas = collect_data_files("basic_pitch") + collect_data_files("resampy")
cli = Analysis([os.path.join(SPECPATH, "run_cli.py")], datas=datas)
gui = Analysis([os.path.join(SPECPATH, "run_gui.py")], datas=datas)
# UTF-8 everywhere, or printing a Korean or Japanese file name to a redirected console fails.
utf8 = [("X utf8_mode=1", None, "OPTION")]
cli_exe = EXE(PYZ(cli.pure), cli.scripts, utf8, exclude_binaries=True, name="mabiscribe", console=True)
gui_exe = EXE(PYZ(gui.pure), gui.scripts, utf8, exclude_binaries=True, name="mabiscribe-gui", console=False)
COLLECT(cli_exe, cli.binaries, cli.datas, gui_exe, gui.binaries, gui.datas, name="mabiscribe")
