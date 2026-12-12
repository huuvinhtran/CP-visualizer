"""Chọn trình thông dịch cho tiến trình dựng jail (không cần root).

Lỗi gặp trên CI: agent chạy bằng Python 3.14 của actions/setup-python (stdlib ở
/opt/hostedtoolcache), jail chỉ gắn /usr nên sau chroot thiếu module `warnings`.
"""
import os
import sys
import sysconfig

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cpviz_sandbox import jail  # noqa: E402


def test_stdlib_outside_usr_falls_back_to_system_python(monkeypatch):
    monkeypatch.delenv("CPVIZ_JAIL_PYTHON", raising=False)
    monkeypatch.setattr(sysconfig, "get_paths",
                        lambda: {"stdlib": "/opt/hostedtoolcache/Python/3.14.2/x64/lib/python3.14"})
    picked = jail._init_python()
    if os.access("/usr/bin/python3", os.X_OK):
        assert picked == "/usr/bin/python3"


def test_stdlib_under_usr_keeps_current_interpreter(monkeypatch):
    monkeypatch.delenv("CPVIZ_JAIL_PYTHON", raising=False)
    monkeypatch.setattr(sysconfig, "get_paths", lambda: {"stdlib": "/usr/lib/python3.12"})
    assert jail._init_python() == sys.executable


def test_env_override(monkeypatch):
    monkeypatch.setenv("CPVIZ_JAIL_PYTHON", "/custom/python3")
    assert jail._init_python() == "/custom/python3"
