# -*- coding: utf-8 -*-

from pathlib import Path

import pytest

from ruyipage._bidi import browser_module, browsing_context, emulation, network, script, session


class DummyDriver:
    def __init__(self):
        self.calls = []

    def run(self, method, params=None, **kwargs):
        self.calls.append((method, params, kwargs))
        return {"ok": True}


def test_create_user_context_sends_latest_optional_parameters():
    driver = DummyDriver()
    browser_module.create_user_context(driver, accept_insecure_certs=True, proxy={"proxyType": "manual", "httpProxy": "proxy.test"}, unhandled_prompt_behavior={"default": "dismiss"})
    assert driver.calls[-1] == ("browser.createUserContext", {"acceptInsecureCerts": True, "proxy": {"proxyType": "manual", "httpProxy": "proxy.test"}, "unhandledPromptBehavior": {"default": "dismiss"}}, {})


def test_set_file_dialog_behavior_sends_discriminated_union():
    driver = DummyDriver()

    browser_module.set_file_dialog_behavior(driver, "accept", "/tmp/a.txt")
    assert driver.calls[-1] == (
        "browser.setFileDialogBehavior",
        {"fileDialogBehavior": {"type": "accept", "paths": ["/tmp/a.txt"]}},
        {},
    )
    browser_module.set_file_dialog_behavior(
        driver,
        "accept",
        ("/tmp/a.txt", Path("/tmp/b.txt")),
        user_contexts="uc-1",
    )
    assert driver.calls[-1][1] == {
        "fileDialogBehavior": {
            "type": "accept",
            "paths": ["/tmp/a.txt", str(Path("/tmp/b.txt"))],
        },
        "userContexts": ["uc-1"],
    }
    browser_module.set_file_dialog_behavior(driver, "dismiss", user_contexts=["uc-1", "uc-2"])
    assert driver.calls[-1][1] == {
        "fileDialogBehavior": {"type": "dismiss"},
        "userContexts": ["uc-1", "uc-2"],
    }
    browser_module.set_file_dialog_behavior(driver, None)
    assert driver.calls[-1][1] == {"fileDialogBehavior": None}
    # 任意可迭代对象都展开成列表，不能把 set 整个塞进去（json 序列化会失败）
    browser_module.set_file_dialog_behavior(driver, "dismiss", user_contexts={"uc-1"})
    assert driver.calls[-1][1]["userContexts"] == ["uc-1"]
    browser_module.set_file_dialog_behavior(
        driver, "dismiss", user_contexts=(uc for uc in ["uc-1", "uc-2"])
    )
    assert driver.calls[-1][1]["userContexts"] == ["uc-1", "uc-2"]


@pytest.mark.parametrize(
    "behavior, paths, user_contexts, error, match",
    [
        ("accept", None, None, ValueError, "required"),
        ("accept", [], None, ValueError, "must not be empty"),
        ("accept", [""], None, ValueError, "empty strings"),
        ("accept", [b"/tmp/a.txt"], None, TypeError, "os.PathLike"),
        ("accept", 42, None, TypeError, "list of paths"),
        ("dismiss", ["/tmp/a.txt"], None, ValueError, "only valid"),
        (None, ["/tmp/a.txt"], None, ValueError, "only valid"),
        ("cancel", None, None, ValueError, "accept"),
        ("dismiss", None, [], ValueError, "must not be empty"),
        ("dismiss", None, ["uc-1", ""], ValueError, "non-empty strings"),
        ("dismiss", None, [1], ValueError, "non-empty strings"),
        ("dismiss", None, 7, TypeError, "iterable of strings"),
    ],
)
def test_set_file_dialog_behavior_rejects_invalid_shapes(
    behavior, paths, user_contexts, error, match
):
    driver = DummyDriver()
    with pytest.raises(error, match=match):
        browser_module.set_file_dialog_behavior(
            driver, behavior, paths, user_contexts=user_contexts
        )
    assert driver.calls == []


def test_subscribe_supports_user_contexts():
    driver = DummyDriver()
    session.subscribe(driver, ["network.beforeRequestSent"], user_contexts=["uc-1"])
    assert driver.calls[-1][1] == {"events": ["network.beforeRequestSent"], "userContexts": ["uc-1"]}


def test_unsubscribe_attributes_do_not_send_nonstandard_contexts():
    driver = DummyDriver()
    with pytest.raises(ValueError, match="does not accept contexts"):
        session.unsubscribe(
            driver,
            events=["network.beforeRequestSent"],
            contexts=["ctx-1"],
        )


def test_set_bypass_csp_uses_standard_parameter_and_scope():
    driver = DummyDriver()
    browsing_context.set_bypass_csp(driver, contexts=["ctx-1"], bypass=True)
    assert driver.calls[-1][1] == {"bypass": True, "contexts": ["ctx-1"]}


def test_start_screencast_flattens_media_options():
    driver = DummyDriver()
    browsing_context.start_screencast(driver, "ctx-1", mime_type="video/webm", video={"width": 1280, "height": 720, "frameRate": 30}, audio=False)
    assert driver.calls[-1][1] == {"context": "ctx-1", "mimeType": "video/webm", "video": {"width": 1280, "height": 720, "frameRate": 30}, "audio": False}


def test_emulation_fields_match_latest_schema():
    driver = DummyDriver()
    with pytest.raises(ValueError, match="platform"):
        emulation.set_user_agent_override(driver, "UA", platform="ignored")
    emulation.set_user_agent_override(driver, "UA")
    emulation.set_screen_orientation_override(
        driver,
        "landscape-primary",
        angle=90,
        contexts=["context-1"],
    )
    assert driver.calls[-1][1] == {
        "screenOrientation": {
            "type": "landscape-primary",
            "natural": "portrait",
        },
        "contexts": ["context-1"],
    }
    emulation.set_network_conditions(driver, offline=False)
    assert driver.calls[-1][1] == {"networkConditions": None}
    emulation.set_scripting_enabled(
        driver,
        enabled=True,
        contexts=["context-1"],
    )
    assert driver.calls[-1][1] == {
        "enabled": None,
        "contexts": ["context-1"],
    }
    emulation.set_scrollbar_type_override(driver, "overlay")
    assert driver.calls[-1][1] == {"scrollbarType": "overlay"}
    emulation.set_text_layout_mode_override(driver, "mobile", contexts="context-1")
    assert driver.calls[-1][0] == "emulation.setTextLayoutModeOverride"
    assert driver.calls[-1][1] == {"textLayoutMode": "mobile", "contexts": ["context-1"]}
    emulation.set_text_layout_mode_override(driver, None)
    assert driver.calls[-1][1] == {"textLayoutMode": None}
    emulation.set_forced_colors_mode_theme_override(driver, "none")
    assert driver.calls[-1][1] == {"theme": None}


def test_geolocation_override_forwards_complete_coordinates():
    driver = DummyDriver()

    emulation.set_geolocation_override(
        driver,
        latitude=40.7128,
        longitude=-74.006,
        accuracy=25,
        altitude=12.5,
        altitude_accuracy=3.5,
        heading=45,
        speed=2.25,
        contexts=["ctx-1"],
    )

    assert driver.calls[-1][1] == {
        "coordinates": {
            "latitude": 40.7128,
            "longitude": -74.006,
            "accuracy": 25,
            "altitude": 12.5,
            "altitudeAccuracy": 3.5,
            "heading": 45,
            "speed": 2.25,
        },
        "contexts": ["ctx-1"],
    }


def test_viewport_meta_override_exists_and_supports_scope():
    driver = DummyDriver()
    emulation.set_viewport_meta_override(driver, viewport_meta=True, user_contexts=["uc-1"])
    assert driver.calls[-1] == ("emulation.setViewportMetaOverride", {"viewportMeta": True, "userContexts": ["uc-1"]}, {})


def test_data_collector_uses_latest_parameters():
    driver = DummyDriver()
    network.add_data_collector(driver, data_types=["response"], user_contexts=["uc-1"])
    assert driver.calls[-1][1] == {"dataTypes": ["response"], "maxEncodedDataSize": 10485760, "collectorType": "blob", "userContexts": ["uc-1"]}


def test_get_data_allows_omitting_collector_and_disowning():
    driver = DummyDriver()
    network.get_data(driver, None, "req-1", data_type="response", disown=True)
    assert driver.calls[-1][1] == {"request": "req-1", "dataType": "response", "disown": True}


def test_add_preload_script_supports_user_contexts():
    driver = DummyDriver()
    script.add_preload_script(driver, "() => 1", user_contexts=["uc-1"])
    assert driver.calls[-1][1] == {"functionDeclaration": "() => 1", "userContexts": ["uc-1"]}


def test_download_behavior_requires_folder_for_allowed_behavior(tmp_path):
    driver = DummyDriver()
    with pytest.raises(ValueError, match="download_path"):
        browser_module.set_download_behavior(driver, behavior="allow")
    browser_module.set_download_behavior(driver, behavior=None)
    assert driver.calls[-1][1] == {"downloadBehavior": None}
