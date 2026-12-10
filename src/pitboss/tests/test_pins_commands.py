"""npm install, npx, pnpm install and downloads are refused (keyword: lint-pins)."""

import unittest

from .pinstexts import DIGEST, block, run, steps
from .pinsasserts import assert_refused, clean, each, refused_at
from .pinsworld import one

DOWNLOAD = "curl -fsSLo t https://example.com/t"
PASSING = {
    "npm-ci": run("npm ci"),
    "npm-ci-block": block("          npm ci"),
    "npm-echo": run('echo "npm install"'),
    "npm-comment": block("          # npm install"),
    "npm-name": "      - name: npm install the packages",
    "npm-word": run("echo npm install"),
    "npm-other": run("npm test"),
    "npm-alone": run("npm"),
    "pnpm-frozen": run("pnpm install --frozen-lockfile"),
    "pnpm-frozen-flags": run("pnpm install --silent --frozen-lockfile"),
    "pnpm-other": run("pnpm test"),
    "npx-exact": run("npx playwright@1.58.2 install"),
    "npx-scoped": run("npx --yes @scope/pkg@1.2.3 run"),
    "npx-word": run("echo npx playwright"),
    "npx-alone": run("npx"),
    "parenthesis-alone": run("( npm ci )"),
}
INSTALLS = {
    "npm-install": (run("npm install"), 4),
    "npm-i": (run("npm i"), 4),
    "npm-install-package": (run("npm install left-pad"), 4),
    "npm-install-block": (block("          npm install"), 6),
    "npm-after-and": (run("cd app && npm install"), 4),
    "npm-after-sudo": (run("sudo npm install -g x"), 4),
    "npm-in-subshell": (run("(npm install)"), 4),
    "npm-after-semicolon": (run("cd app; npm install"), 4),
}
PNPM = {
    "pnpm-install": (run("pnpm install"), 4),
    "pnpm-i": (run("pnpm i"), 4),
    "pnpm-block": (block("          pnpm install --silent"), 6),
}
NPX = {
    "npx-unpinned": "npx playwright install",
    "npx-flag": "npx -y serve",
    "npx-scoped-unpinned": "npx @scope/pkg run",
    "npx-tag": "npx serve@latest",
    "npx-range": "npx serve@^14.0.0",
}
CHECKED = {
    "apt": run("sudo apt-get install -y -q libgmp-dev lld"),
    "curl-checked": block(
        "          curl -fsSLo tool.tgz https://example.com/tool.tgz\n"
        f'          echo "{DIGEST}  tool.tgz" | sha256sum -c'
    ),
    "curl-checked-first": block(
        "          sha256sum --version\n"
        "          curl -fsSLo tool.tgz https://example.com/tool.tgz"
    ),
    "wget-checked": block(
        "          wget https://example.com/tool.tgz\n"
        "          shasum -a 256 -c tool.sum"
    ),
    "curl-one-line": run(DOWNLOAD + " && sha256sum -c t.sum"),
    "curl-word": run("echo curl is used"),
    "curl-below-blank": block(f"          {DOWNLOAD}\n\n          b2sum -c t.sum"),
}
UNCHECKED = {
    "curl-unchecked": (block("          " + DOWNLOAD), 6),
    "wget-unchecked": (block("          wget https://example.com/tool.tgz"), 6),
    "curl-pipe-shell": (run("curl -fsSL https://example.com/install.sh | sh"), 4),
    "curl-other-step": (
        steps(
            "      - name: first\n        run: |\n          sha256sum -c a.sum\n"
            f"      - name: second\n        run: |\n          {DOWNLOAD}"
        ),
        9,
    ),
    "curl-after-step": (
        steps(
            f"      - name: first\n        run: |\n          {DOWNLOAD}\n"
            "      - name: second\n        run: |\n          sha256sum -c a.sum"
        ),
        6,
    ),
    "curl-not-in-a-step": (f"\n  {DOWNLOAD}", 2),
    "curl-top-line": (DOWNLOAD, 1),
}


class TestCommands(unittest.TestCase):
    """A command is read only where it is in the position of a command."""

    def test_commands_that_install_from_a_lock_pass(self) -> None:
        """Commands that install from a lock pass."""
        each(self, {**PASSING, **CHECKED}, clean)

    def test_npm_install_is_refused(self) -> None:
        """Npm install is refused."""
        each(self, INSTALLS, refused_at("use npm ci"))

    def test_the_command_is_named(self) -> None:
        """The command is named."""
        linted = one(run("npm install"))
        assert_refused(linted, "npm install installs what no lock names", "w.yml:4")

    def test_pnpm_install_without_a_frozen_lock_is_refused(self) -> None:
        """Pnpm install without a frozen lock is refused."""
        each(self, PNPM, refused_at("frozen-lockfile"))

    def test_npx_of_a_package_with_no_exact_version_is_refused(self) -> None:
        """Npx of a package with no exact version is refused."""
        refused = refused_at("package@1.2.3")
        each(self, NPX, lambda command: refused((run(command), 4)))

    def test_a_download_with_no_checksum_in_its_step_is_refused(self) -> None:
        """A download with no checksum in its step is refused."""
        each(self, UNCHECKED, refused_at("checksum"))

    def test_a_download_after_many_steps_is_refused(self) -> None:
        """A download after many steps is refused."""
        many = "".join(f"      - run: echo curl {i}\n" for i in range(3000))
        assert_refused(one(many + "      - run: curl x"), "checksum", "w.yml:3001")
