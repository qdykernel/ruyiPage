# -*- coding: utf-8 -*-
"""``ele.input(path)`` 给 ``<input type="file">`` 传路径时的路径规范化。

Windows 版 Firefox（``nsLocalFile::InitWithPath``）只认带盘符或 UNC 的路径，
并且拒绝任何带正斜杠的路径——而 ``C:/data/a.png`` 在 Python 里是常规写法。
实测未规范化时报 ``unsupported operation: Failed to add file ...``。
"""

import os
from pathlib import Path

import pytest

from ruyipage._elements.firefox_element import FirefoxElement


class _RecordingDriver:
    def __init__(self):
        self.calls = []

    def run(self, method, params=None, **kwargs):
        self.calls.append((method, params))
        return {}


class _Owner:
    def __init__(self, is_local=True):
        self._context_id = "ctx-1"
        self._driver = type("Ctx", (), {"_browser_driver": _RecordingDriver()})()
        self.browser = type("Browser", (), {"is_local": is_local})()


def _file_input(owner):
    element = FirefoxElement.__new__(FirefoxElement)
    element._owner = owner
    element._shared_id = "shared-1"
    return element


@pytest.fixture
def file_input(monkeypatch):
    monkeypatch.setattr(FirefoxElement, "tag", property(lambda self: "input"))
    monkeypatch.setattr(FirefoxElement, "attr", lambda self, name: "file")
    return _file_input


def _sent_files(owner):
    method, params = owner._driver._browser_driver.calls[-1]
    assert method == "input.setFiles"
    return params["files"]


def test_relative_path_is_resolved_against_the_working_directory(
    file_input, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    owner = _Owner()

    file_input(owner).input("upload.txt")

    assert _sent_files(owner) == [os.path.join(str(tmp_path), "upload.txt")]


@pytest.mark.skipif(os.name != "nt", reason="Windows path rules")
def test_forward_slashes_become_native_windows_paths(file_input):
    owner = _Owner()

    file_input(owner).input("C:/data/a.png")

    assert _sent_files(owner) == [r"C:\data\a.png"]


@pytest.mark.skipif(os.name != "nt", reason="Windows path rules")
def test_drive_relative_path_gets_a_drive_letter(file_input, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    drive = os.path.splitdrive(str(tmp_path))[0]
    owner = _Owner()

    file_input(owner).input("/data/b.png")

    assert _sent_files(owner) == [drive + r"\data\b.png"]


def test_multiple_paths_and_pathlib_inputs_are_all_normalized(
    file_input, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    owner = _Owner()

    file_input(owner).input(["a.txt", Path("b.txt")])

    assert _sent_files(owner) == [
        os.path.join(str(tmp_path), "a.txt"),
        os.path.join(str(tmp_path), "b.txt"),
    ]


def test_single_pathlib_path_is_accepted(file_input, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    owner = _Owner()

    file_input(owner).input(Path("only.txt"))

    assert _sent_files(owner) == [os.path.join(str(tmp_path), "only.txt")]


def test_remote_browser_paths_are_sent_unchanged(file_input, tmp_path, monkeypatch):
    # 远程浏览器：本机工作目录和盘符对它没有意义
    monkeypatch.chdir(tmp_path)
    owner = _Owner(is_local=False)
    paths = ["a.txt", "C:/data/a.png", "/srv/b.png"]

    file_input(owner).input(paths)

    assert _sent_files(owner) == paths
