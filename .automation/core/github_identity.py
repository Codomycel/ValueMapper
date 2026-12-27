"""The only GitHub identity and repository the automation may write as / to.

Constants, not config: a config edit must not redirect writes to another account.
Every write path calls verify_write_identity() first and fails closed.
"""
import os
import subprocess

ALLOWED_LOGIN = "jeevasusej"
ALLOWED_REPO = "Codomycel/ValueMapper"
_GH_PROFILE_DIR = "ValueMapper-gh"


class IdentityError(Exception):
    pass


def apply_gh_env() -> None:
    """Point gh (and git's gh credential helper) at the isolated profile.

    Scheduled tasks inherit no GH_CONFIG_DIR, so without this they would use
    whatever account the default gh profile holds. Token variables override the
    profile and are dropped.
    """
    local = os.environ.get("LOCALAPPDATA")
    if local:
        os.environ["GH_CONFIG_DIR"] = os.path.join(local, _GH_PROFILE_DIR)
    for name in ("GH_TOKEN", "GITHUB_TOKEN", "GH_HOST"):
        os.environ.pop(name, None)


def _output(cmd: list, cwd: str | None = None) -> str:
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise IdentityError(f"cannot run {cmd[0]}: {type(e).__name__}")
    if r.returncode != 0:
        raise IdentityError(f"{cmd[0]} failed: {r.stderr.strip()[:200]}")
    return r.stdout.strip()


def verify_write_identity() -> None:
    login = _output(["gh", "api", "user", "--jq", ".login"])
    if login.lower() != ALLOWED_LOGIN.lower():
        raise IdentityError(
            f"active GitHub login is not '{ALLOWED_LOGIN}'; refusing to write"
        )


def verify_push_remote(cwd: str, remote: str = "origin") -> None:
    url = _output(["git", "remote", "get-url", "--push", remote], cwd=cwd)
    path = url.lower().removesuffix("/").removesuffix(".git")
    allowed = ALLOWED_REPO.lower()
    if path not in (f"https://github.com/{allowed}", f"git@github.com:{allowed}"):
        raise IdentityError(f"remote '{remote}' does not point to {ALLOWED_REPO}; refusing to push")
