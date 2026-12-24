from multiprocessing import freeze_support

freeze_support()  # the process that draws the sheet music is this program again: it stops here, before the window

from mabiscribe.gui import main  # noqa: E402

main()
