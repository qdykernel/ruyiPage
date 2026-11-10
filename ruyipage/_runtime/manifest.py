# -*- coding: utf-8 -*-
"""Static Firefox runtime manifest for ruyiPage managed Firefox."""

RELEASE_TAG = "v1.2.79"
FIREFOX_VERSION = "159.0"
RELEASE_URL_TEMPLATE = "https://gitee.com/losenine888/ruyiPage/releases/download/{}"
RELEASE_BASE_URL = RELEASE_URL_TEMPLATE.format(RELEASE_TAG)

RUNTIME_NAME = "firefox"

# 每个平台各自记录 version / release：两个内核构建不一定同时完成，落后的平台
# 可以继续指向仍然可用的旧 release，而不是指向一个尚未上传资源的 tag 直接 404。
RUNTIMES = {
    "win64": {
        "name": RUNTIME_NAME,
        "version": FIREFOX_VERSION,
        "release": RELEASE_TAG,
        "asset": "firefox-159.0.en-US.win64-20261110.tar.xz",
        "archive_type": "tar.xz",
        "executable": "firefox/firefox.exe",
        "install_subdir": "firefox-159.0-v1.2.79-win64",
        "max_files": 20000,
        "max_total_size": 900 * 1024 * 1024,
    },
    "linux-x86_64": {
        "name": RUNTIME_NAME,
        # Linux 159 内核尚未构建，继续使用 v1.2.78 上的 158 资源。
        "version": "158.0",
        "release": "v1.2.78",
        "asset": "firefox-158.0.en-US.linux-x86_64-20261017.tar.xz",
        "archive_type": "tar.xz",
        "executable": "firefox/firefox",
        "install_subdir": "firefox-158.0-v1.2.78-linux-x86_64",
        "max_files": 20000,
        "max_total_size": 900 * 1024 * 1024,
    },
}


def runtime_url(info, base_url=None):
    """Return the download URL for a runtime info entry."""
    if base_url:
        root = base_url.rstrip("/")
    else:
        root = RELEASE_URL_TEMPLATE.format(info.get("release") or RELEASE_TAG)
    return "{}/{}".format(root.rstrip("/"), info["asset"])
