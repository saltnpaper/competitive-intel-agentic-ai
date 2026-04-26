import os
import threading
from datetime import datetime

_logger_instance = None
_lock = threading.Lock()


class Logger:
    def __init__(self, company_name: str = "unknown"):
        self.company_name = company_name
        self.log_file = f"run_log_{company_name}.txt"
        self._file_handle = None
        self._open_file()

    def _open_file(self):
        try:
            self._file_handle = open(self.log_file, "a", encoding="utf-8")
        except Exception as e:
            print(f"[Logger] Could not open log file: {e}")

    def log(self, message: str):
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        formatted = f"[{timestamp}] {message}"
        print(formatted)
        if self._file_handle:
            try:
                self._file_handle.write(formatted + "\n")
                self._file_handle.flush()
            except Exception:
                pass

    def close(self):
        if self._file_handle:
            self._file_handle.close()
            self._file_handle = None


def init_logger(company_name: str) -> Logger:
    global _logger_instance
    with _lock:
        if _logger_instance is not None:
            _logger_instance.close()
        _logger_instance = Logger(company_name=company_name)
    return _logger_instance


def get_logger() -> Logger:
    global _logger_instance
    with _lock:
        if _logger_instance is None:
            _logger_instance = Logger(company_name="unknown")
    return _logger_instance
