# NAB_entry.pyw — NAB 3 entry point.
#   (default)        web UI (nab_main, single-instance)
#   --classic        deprecated: the old Tk window was removed in v3.0.57;
#                    old shortcuts now open the current UI instead of failing
#   --mcp (Claude connection) / --pdf-bot / --ocr-finder / --tool X
#                    helper tools, each in its own process (not single-instance)
import sys
import logging
import traceback


def _log_setup():
    try:
        import os
        d = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "NAB")
        os.makedirs(d, exist_ok=True)
        logging.basicConfig(filename=os.path.join(d, "nab.log"), level=logging.INFO,
                            format="%(asctime)s %(levelname)s %(message)s")
    except Exception:
        pass


def _fail(what):
    """Log the crash and tell the person, instead of dying silently (a .pyw /
    frozen EXE has no console, so an unhandled traceback is invisible)."""
    logging.error("%s failed:\n%s", what, traceback.format_exc())
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(
            0, "NAB could not start (%s). Details are in the NAB log file." % what, "NAB", 0x10)
    except Exception:
        pass
    return 1


def dispatch(argv):
    """Route one launch. Returns the process exit code; never raises for a
    bad flag (``--tool`` with no name used to crash with IndexError, and an
    unknown tool name exited 0 having done nothing)."""
    args = list(argv[1:])
    try:
        if "--mcp" in args:                    # Claude Desktop starts this: stdio bridge to the running NAB (see nab_mcp.py)
            import nab_mcp
            nab_mcp.bridge_main()
            return 0
        if "--pdf-bot" in args:
            import nab_pdf
            nab_pdf.main()
            return 0
        if "--ocr-finder" in args:
            import image_ocr_finder
            image_ocr_finder.main()
            return 0
        if "--tool" in args:
            i = args.index("--tool")
            name = args[i + 1] if i + 1 < len(args) else ""
            if not name or name.startswith("--"):
                logging.error("--tool needs a tool name (tracker / subscriptions / tracker-end)")
                print("NAB: --tool needs a name (tracker, subscriptions, tracker-end)", file=sys.stderr)
                return 2
            import nab_main
            return nab_main.run_tool(name)
        if "--classic" in args:
            logging.warning("--classic: the classic window was removed in v3.0.57; opening the current UI")
        import nab_main
        return nab_main.main() or 0
    except SystemExit:
        raise
    except BaseException:
        if "--mcp" in args:
            # stdio bridge spawned by Claude: log only, never a modal dialog
            logging.error("MCP bridge failed:\n" + traceback.format_exc())
            return 1
        return _fail("NAB")


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()   # required for the OCR finder's process pool in a frozen EXE
    _log_setup()
    sys.exit(dispatch(sys.argv))
