"""Windows process-tree ownership for the foreground numerical runner."""
import ctypes as c
from ctypes import wintypes as w


class BasicLimits(c.Structure):
    _fields_ = [("process_time", c.c_longlong), ("job_time", c.c_longlong),
                ("flags", w.DWORD), ("min_ws", c.c_size_t), ("max_ws", c.c_size_t),
                ("active", w.DWORD), ("affinity", c.c_size_t), ("priority", w.DWORD),
                ("schedule", w.DWORD)]


class ExtendedLimits(c.Structure):
    _fields_ = [("basic", BasicLimits), ("io", c.c_ulonglong * 6),
                ("memory", c.c_size_t * 4)]


class OwnedJob:
    def __init__(self, process_handle):
        kernel = c.WinDLL("kernel32", use_last_error=True)
        def api(name, args, result):
            fn = getattr(kernel, name)
            fn.argtypes, fn.restype = args, result
            def checked(*values):
                answer = fn(*values)
                if not answer:
                    raise c.WinError(c.get_last_error())
                return answer
            return checked
        create = api("CreateJobObjectW", [w.LPVOID, w.LPCWSTR], w.HANDLE)
        configure = api("SetInformationJobObject", [w.HANDLE,c.c_int,w.LPVOID,w.DWORD],w.BOOL)
        assign = api("AssignProcessToJobObject", [w.HANDLE,w.HANDLE], w.BOOL)
        self._terminate = api("TerminateJobObject", [w.HANDLE,w.UINT], w.BOOL)
        self._close = api("CloseHandle", [w.HANDLE], w.BOOL)
        self.handle = create(None,None)
        try:
            limits = ExtendedLimits()
            limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            configure(self.handle,9,c.byref(limits),c.sizeof(limits))
            assign(self.handle,process_handle)
        except BaseException:
            self.close()
            raise

    def terminate(self):
        self._terminate(self.handle, 1)

    def close(self):
        self._close(self.handle)
