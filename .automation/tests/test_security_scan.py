"""The publishing scanner must catch each kind of leak, without repeating it in its report."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import security_scan  # noqa: E402

# Built at run time so that this file does not itself trip the scanner.
PROFILE = "C:" + "\\Users\\" + "somebody" + "\\tool.exe"
FEED = "https://corp." + "pkgs.visualstudio.com/_packaging"
KEY = "oy2" + "a" * 43


def categories(path, data):
    return {category for _, category in security_scan.scan([(path, data)])[0]}


def test_findings_by_category():
    assert categories("a.json", PROFILE.encode()) == {"Windows user profile path"}
    assert categories("a.xml", PROFILE.encode("utf-16")) == {"Windows user profile path"}
    assert categories("a.yml", FEED.encode()) == {"private package feed"}
    assert categories("a.yml", KEY.encode()) == {"token or key"}
    assert categories("x/obj/project.assets.json", b"{}") == {"file that must not be published"}


def test_placeholders_and_ordinary_text_pass():
    assert categories("a.md", b"C:/Users/<you>/tool C:/Users/runneradmin/x secrets.NUGET_API_KEY") == set()
