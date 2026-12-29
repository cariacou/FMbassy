"""Imported by every tool here that calculates: at most WORKERS processes, one thread each, and only the time nobody else wants."""
import os
import sys

WORKERS = int(os.environ.get("LOGO_WORKERS", 4))
for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):  # read when numpy is loaded: import this first
    os.environ.setdefault(name, "1")
if sys.platform == "win32":
    import ctypes
    kernel = ctypes.WinDLL("kernel32")
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    kernel.SetPriorityClass(ctypes.c_void_p(kernel.GetCurrentProcess()), 0x40)  # IDLE_PRIORITY_CLASS
elif hasattr(os, "nice"):
    os.nice(19)
