"""basicgdic [inputfile [outputfile]] - same calling forms as basicgdic.m.

* no arguments: start the GUI
* inputfile: start the GUI and load a saved state (section 9 <Load>)
* inputfile outputfile: headless mode - load, correlate with the stored
  options, save everything to outputfile and exit
"""

from __future__ import annotations

import argparse
import os
import sys

from .dialogs import ScriptedDialogs
from .session import Session
from .status import appendstatus, headlessstatus


class HeadlessDialogs(ScriptedDialogs):
    """basicgdic.m still raises its message boxes in headless mode; here they
    are printed and questions take their default answer."""

    def msgdlg(self, lines):
        super().msgdlg(lines)
        for ln in [lines] if isinstance(lines, str) else lines:
            print(f"[msgdlg] {ln}", file=sys.stderr)

    def questdlg(self, question, title, b1, b2=None, default=None):
        self.log.append(("questdlgjn", question))
        ans = default or b1
        for ln in [question] if isinstance(question, str) else question:
            print(f"[questdlg] {ln}", file=sys.stderr)
        print(f"[questdlg] -> {ans}", file=sys.stderr)
        return ans


def _absolute(path, basedir):
    if os.path.isabs(path) or (len(path) > 1 and path[1] == ":"):
        return path
    return os.path.join(basedir or "", path)


def load_input(s: Session, inputfile):
    """The 'load the input variables' block of basicgdic.m. Returns the
    resolved file name, or None when nothing was loaded."""
    inputfile = _absolute(inputfile, s.D["gui"]["ini"]["basedir"]["value"])
    if not os.path.exists(inputfile):
        s.msgdlg(f"The input file ({inputfile}) was not found, nothing loaded")
        return None
    s.infoload(inputfile)
    D = s.D
    D["inputfile"] = inputfile
    D["gui"]["stat"] = appendstatus(D["gui"]["stat"], f"[9] basicgdic data loaded from {inputfile}")
    return inputfile


def headless(inputfile, outputfile, cwd=None, stream=None):
    s = Session(cwd=cwd, dialogs=HeadlessDialogs(), headless_stream=stream)
    ini_input = s.D["gui"]["ini"].get("inputfile", {}).get("value")
    inputfile = load_input(s, inputfile or ini_input)
    if inputfile is None:
        return s, 1
    D = s.D
    outputfile = _absolute(outputfile, D["gui"]["ini"]["basedir"]["value"])
    D["outputfile"] = outputfile
    headlessstatus(f"inputfile {inputfile} loaded (GUI handle is 1)", stream)
    s.set("corliveview", "Value", 1)
    headlessstatus("starting correlation", stream)
    s.corgo()
    s.D.pop("outputfile", None)
    headlessstatus(f"writing outputfile {outputfile}", stream)
    s.infosave(outputfile)
    headlessstatus(f"outputfile {outputfile} saved", stream)
    headlessstatus("exiting basicgdic", stream)
    return s, 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="basicgdic", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("inputfile", nargs="?")
    p.add_argument("outputfile", nargs="?")
    a = p.parse_args(argv)
    if a.outputfile:
        _, code = headless(a.inputfile, a.outputfile)
        return code
    from .gui.app import MainWindow, create_app, show_startup_homage

    app = create_app(sys.argv[:1])
    w = MainWindow()
    w.show()
    show_startup_homage(w)
    inputfile = a.inputfile or w.s.D["gui"]["ini"].get("inputfile", {}).get("value")
    if inputfile:
        w._run(load_input, w.s, inputfile)
    return app.exec()

if __name__ == "__main__":
    sys.exit(main())
