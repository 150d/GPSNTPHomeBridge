"""Syntax checks for the shell scripts."""

import json
import os
import re
import subprocess

import pytest
from conftest import FIXTURES_DIR, REPO_ROOT

SHELL_SCRIPTS = [
    "gpsntphomebridge.sh",
    "scripts/ntp_service_ntpd.sh",
    "scripts/ntp_service_chronyd.sh",
    "scripts/gpsserver.sh",
]


@pytest.mark.parametrize("script", SHELL_SCRIPTS)
def test_shell_syntax_is_valid(script):
    result = subprocess.run(
        ["bash", "-n", str(REPO_ROOT / script)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("flag", ["--full", "--bridge-only", "--update", "--uninstall"])
def test_installer_help_lists_mode_flags(flag):
    result = subprocess.run(
        ["bash", str(REPO_ROOT / "gpsntphomebridge.sh"), "--help"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert flag in result.stdout


def test_installer_menu_descriptions_fit_the_screen():
    """Every menu item has a description, and no line runs past 60 columns."""
    installer = (REPO_ROOT / "gpsntphomebridge.sh").read_text()
    items = re.search(r"^MENU_ITEMS=\((.*)\)$", installer, re.M).group(1)
    block = re.search(r"^MENU_DESC=\(\n(.*?)\n\)$", installer, re.M | re.S).group(1)
    descriptions = re.findall(r'"(.*?)"', block, re.S)
    assert len(descriptions) == len(re.findall(r'"(.*?)"', items))
    for description in descriptions:
        for line in description.splitlines():
            assert len(line) <= 60, line


def run_installer_function(name, script, **variables):
    """Run bash code with one function taken from the installer."""
    installer = (REPO_ROOT / "gpsntphomebridge.sh").read_text()
    function = re.search(rf"^{name}\(\) \{{.*?^\}}", installer, re.S | re.M).group(0)
    return subprocess.run(
        ["bash", "-c", f"set -e\n{function}\n{script}"],
        capture_output=True,
        text=True,
        env={**os.environ, **variables},
    )


@pytest.fixture
def saved_install(tmp_path):
    """An install with a custom web root, reporting on chrony."""
    home = tmp_path / "opt"
    config = tmp_path / "etc"
    home.mkdir()
    config.mkdir()
    (config / "bridge.env").write_text("WEB_ROOT=/srv/my\\ web\n")
    (home / "ntp_service.sh").symlink_to(home / "ntp_service_chronyd.sh")
    return {
        "NTP_HOME_DIR": str(home),
        "NTP_CONFIG_DIR": str(config),
        "WEB_ROOT": "/var/www/html",
        "NTP_SERVER": "ntpd",
        "WEB_ROOT_SET": "0",
        "NTP_SERVER_SET": "0",
    }


def load_saved(variables):
    result = run_installer_function(
        "load_saved_settings",
        'load_saved_settings; echo "$WEB_ROOT|$NTP_SERVER"',
        **variables,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip().split("|")


def test_saved_settings_are_kept(saved_install):
    """Regression: a rerun went back to /var/www/html and to ntpd."""
    assert load_saved(saved_install) == ["/srv/my web", "chronyd"]


def test_saved_settings_plain_service_file_means_ntpd(saved_install, tmp_path):
    """Installs before 0.2 had no symlink and only supported ntpd."""
    link = tmp_path / "opt" / "ntp_service.sh"
    link.unlink()
    link.write_text("#!/bin/bash\n")
    saved_install["NTP_SERVER"] = "chronyd"
    assert load_saved(saved_install)[1] == "ntpd"


def test_flags_win_over_saved_settings(saved_install):
    saved_install.update(WEB_ROOT="/flag", WEB_ROOT_SET="1", NTP_SERVER_SET="1")
    assert load_saved(saved_install) == ["/flag", "ntpd"]


@pytest.mark.parametrize(
    ("installed", "latest", "older"),
    [
        ("0.3.1", "0.4.0", True),
        ("0.4.0", "0.4.0", False),
        ("0.5.0", "0.4.0", False),
        ("0.3.9", "0.3.10", True),
        ("0.3.10", "0.3.9", False),
    ],
)
def test_version_comparison(installed, latest, older):
    result = run_installer_function("version_lt", f"version_lt {installed} {latest}")
    assert (result.returncode == 0) is older, result.stderr


def test_newest_release_skips_other_tags(tmp_path):
    """Pre-releases and unrelated tags are not offered as updates."""
    fake = tmp_path / "git"
    tags = ["v0.5.0-rc1", "v0.4.0", "v0.3.1", "nightly"]
    lines = "".join(f"abc\trefs/tags/{tag}\n" for tag in tags)
    fake.write_text(f"#!/bin/sh\nprintf '%s' '{lines}'\n")
    fake.chmod(0o755)
    result = run_installer_function(
        "latest_release_tag",
        "latest_release_tag",
        PATH=f"{tmp_path}{os.pathsep}{os.environ['PATH']}",
        REPO_URL="unused",
    )
    assert result.stdout.strip() == "v0.4.0", result.stderr


@pytest.mark.parametrize(("version", "published"), [("0.4.0", True), ("", False)])
def test_chrony_publishes_bridge_version(version, published):
    script = (REPO_ROOT / "scripts/ntp_service_chronyd.sh").read_text()
    defs = re.search(r"^JQ_DEFS='.*?^'", script, re.S | re.M).group(0)
    crv = re.search(r"^JQ_CRV=.*?^'", script, re.S | re.M).group(0)
    tracking = (
        "50505300,PPS,1,1767090000.0,0.000001,0.000002,0.000003,"
        "-7.5,0.001,0.02,0.0001,0.0002,16.0,Normal"
    )
    result = subprocess.run(
        [
            "bash",
            "-c",
            f'{defs}\n{crv}\njq -nc --arg tracking "$1" --arg stats "" '
            '--arg bridge_version "$2" "$JQ_CRV"',
            "bash",
            tracking,
            version,
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["stratum"] == 1
    assert data.get("bridge_version") == (version if published else None)
    assert ("bridge_version" in data) is published


def test_installer_declares_jq_dependency():
    """gpsserver.sh calls jq, so the installer has to install it.

    Regression: jq was missing from DEPENDENCIES, so a clean install left the
    GPS endpoint permanently serving the error fallback.
    """
    installer = (REPO_ROOT / "gpsntphomebridge.sh").read_text()
    dependencies = next(
        line for line in installer.splitlines() if line.startswith("DEPENDENCIES=")
    )
    assert "jq" in dependencies


def test_chrony_ntpdata_converts_hex_refid(tmp_path):
    """Stratum 2+ peers get their refid as a dotted address.

    Regression: chronyc -n ntpdata prints an IP refid as hex with empty
    brackets ("8B8F051E ()"), and ntpdata_csv kept only the bracket text, so
    those peers were served with an empty refid.
    """
    script = (REPO_ROOT / "scripts/ntp_service_chronyd.sh").read_text()
    function = re.search(r"^ntpdata_csv\(\) \{.*?^\}", script, re.S | re.M).group(0)

    # Stand-in chronyc that prints output captured from a chronyd container
    fake = tmp_path / "chronyc"
    fake.write_text(f"#!/bin/sh\ncat '{FIXTURES_DIR / 'chronyc_ntpdata.txt'}'\n")
    fake.chmod(0o755)

    env = os.environ.copy()
    env["PATH"] = f"{tmp_path}{os.pathsep}{env['PATH']}"
    result = subprocess.run(
        ["bash", "-c", f"{function}\nntpdata_csv"],
        capture_output=True,
        text=True,
        env=env,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        "45.154.197.21,139.143.5.30,0.021414597",
        "45.138.55.61,GPS,0.026143211",
    ]


def test_gps_collector_keeps_longest_satellite_list():
    """The published SKY report is the complete one, not the first one.

    Regression: with NMEA receivers gpsd sends a satellite list that grows by
    one constellation at a time within a cycle. The collector took the first
    report, so Galileo and BeiDou never reached the web root.
    """
    script = (REPO_ROOT / "scripts/gpsserver.sh").read_text()
    flags, program = re.search(r"\| jq (-\w+) '(.*?)'", script, re.S).groups()

    def sky(*gnssids, **extra):
        satellites = [{"PRN": n, "gnssid": g} for n, g in enumerate(gnssids)]
        return json.dumps({"class": "SKY", "satellites": satellites, **extra})

    stream = "\n".join(
        [
            '{"class":"VERSION","release":"3.25"}',
            '{"class":"SKY","hdop":0.5}',
            sky(0, 6),
            sky(0, 6, 2),
            sky(0, 6, 2, 3, hdop=0.6),
            sky(0, 6, 2, 3, hdop=0.7),
            sky(0, 6),
            '{"class":"SKY","satell',  # cut off by the timeout
        ]
    )
    result = subprocess.run(
        ["jq", flags, program], input=stream, capture_output=True, text=True
    )

    assert result.returncode == 0, result.stderr
    published = json.loads(result.stdout)
    assert [s["gnssid"] for s in published["satellites"]] == [0, 6, 2, 3]
    assert published["hdop"] == 0.7  # the newest of the longest lists
