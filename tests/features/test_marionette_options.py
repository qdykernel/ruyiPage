# -*- coding: utf-8 -*-

from pathlib import Path

from ruyipage._configs.firefox_options import FirefoxOptions


def _read_text(path):
    return Path(path).read_text(encoding="utf-8")


class TestFirefoxOptionsMarionette:
    def test_marionette_enabled_by_default(self):
        opts = FirefoxOptions()

        assert opts.marionette_enabled is True
        assert "--marionette" in opts.build_command()

    def test_enable_marionette_can_disable_launch_flag(self):
        opts = FirefoxOptions().enable_marionette(False)

        assert opts.marionette_enabled is False
        assert "--marionette" not in opts.build_command()

    def test_write_prefs_skips_marionette_when_disabled(self, tmp_path):
        opts = FirefoxOptions().set_profile(str(tmp_path)).enable_marionette(False)

        opts.write_prefs_to_profile()

        content = _read_text(tmp_path / "user.js")
        assert "marionette.enabled" not in content

    def test_write_prefs_keeps_marionette_when_enabled(self, tmp_path):
        opts = FirefoxOptions().set_profile(str(tmp_path)).enable_marionette(True)

        opts.write_prefs_to_profile()

        content = _read_text(tmp_path / "user.js")
        assert 'user_pref("marionette.enabled", true);' in content

    def test_write_prefs_disables_heavy_new_tab_ui_defaults(self, tmp_path):
        opts = FirefoxOptions().set_profile(str(tmp_path))

        opts.write_prefs_to_profile()

        content = _read_text(tmp_path / "user.js")
        assert 'user_pref("browser.newtabpage.enabled", false);' in content
        assert 'user_pref("browser.newtabpage.activity-stream.feeds.topsites", false);' in content
        assert 'user_pref("browser.newtabpage.activity-stream.feeds.section.topstories", false);' in content
        assert 'user_pref("browser.tabs.animate", false);' in content
        assert "toolkit.cosmeticAnimations.enabled" not in content

    def test_quick_start_can_disable_marionette(self):
        opts = FirefoxOptions().quick_start(marionette=False)

        assert opts.marionette_enabled is False
        assert "--marionette" not in opts.build_command()

    def test_marionette_port_is_unset_until_launch_assigns_one(self):
        opts = FirefoxOptions()

        # 启动前没有端口：固定写死 2828 正是多实例互相抢端口的根源
        assert opts.marionette_port is None

    def test_write_prefs_omits_port_when_unassigned(self, tmp_path):
        opts = FirefoxOptions().set_profile(str(tmp_path))

        opts.write_prefs_to_profile()

        assert "marionette.port" not in _read_text(tmp_path / "user.js")

    def test_write_prefs_pins_assigned_port(self, tmp_path):
        opts = FirefoxOptions().set_profile(str(tmp_path)).set_marionette_port(2900)

        opts.write_prefs_to_profile()

        assert opts.marionette_port == 2900
        assert 'user_pref("marionette.port", 2900);' in _read_text(tmp_path / "user.js")

    def test_write_prefs_skips_port_when_marionette_disabled(self, tmp_path):
        opts = (
            FirefoxOptions()
            .set_profile(str(tmp_path))
            .set_marionette_port(2900)
            .enable_marionette(False)
        )

        opts.write_prefs_to_profile()

        assert "marionette.port" not in _read_text(tmp_path / "user.js")

    def test_set_marionette_port_none_restores_auto_assignment(self):
        opts = FirefoxOptions().set_marionette_port(2900).set_marionette_port(None)

        assert opts.marionette_port is None

    def test_explicit_user_prefs_win_over_assigned_port(self, tmp_path):
        opts = FirefoxOptions().set_profile(str(tmp_path)).set_marionette_port(2900)
        opts.set_pref("marionette.port", 3100)

        opts.write_prefs_to_profile()

        assert 'user_pref("marionette.port", 3100);' in _read_text(tmp_path / "user.js")

    def test_copy_keeps_each_instance_port_independent(self):
        opts = FirefoxOptions()

        clone = opts.copy()
        clone._set_marionette_port_for_launch(2900)

        assert opts.marionette_port is None
        assert clone.marionette_port == 2900
