# PyInstaller spec for the Windows download, run by packaging/build.sh: one folder holding
# mabiscribe.exe (command line) and mabiscribe-gui.exe (the window), which share their libraries.
import os

from PyInstaller.utils.hooks import collect_data_files

# Basic Pitch's model, and resampy's filters, which they load at run time.
datas = collect_data_files("basic_pitch") + collect_data_files("resampy")
cli = Analysis([os.path.join(SPECPATH, "run_cli.py")], datas=datas)
gui = Analysis([os.path.join(SPECPATH, "run_gui.py")], datas=datas)
cli_exe = EXE(PYZ(cli.pure), cli.scripts, [], exclude_binaries=True, name="mabiscribe", console=True)
gui_exe = EXE(PYZ(gui.pure), gui.scripts, [], exclude_binaries=True, name="mabiscribe-gui", console=False)
COLLECT(cli_exe, cli.binaries, cli.datas, gui_exe, gui.binaries, gui.datas, name="mabiscribe")
