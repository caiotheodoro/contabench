"""The author e-mail control (`scripts/author_email_control.py`, AGENTS.md rule 10).

Three things are held. The history of this checkout carries no commit with another author or
committer e-mail outside the closed ledger `data/integration/author_email_exceptions.json`.
The ledger is the one read on the integrated tree and is closed at the wave-21 merge that
adopted the control. And on
scripted repositories the control says what it was made to say: a wrong author, a wrong
committer, a row added for a later commit, a stale row, a shallow clone, the identity read
before a commit, and the hooks through `git commit` and `git merge` themselves.

Where history cannot be read (a copy without `.git`, a shallow clone) the control answers
`cannot_decide`, which is not a pass: locally the test holds that answer, in CI it fails
(`tests/history.py`, DECISIONS.md D044). No test here reruns a check of an old commit or reads a
file under `src/`.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

from history import in_ci

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "author_email_control.py"
REQUIRED = "required@example.invalid"
OTHER = "other@example.invalid"
WAVE20_HEAD = "098958e44e92b9128049f1f3eeef8af6a71f61c4"
WAVE21_AUTHOR_CONTROL_MERGE = "e4ace7176441841721393a748d423e9a291c8c84"
# Typed a second time on purpose: the ledger is kept by hand, and a row added to it must also
# be added here, in a diff a reader sees.
RECORDED = {
    "other_person_identity": {
        "00efd98e223757e196ea96254436aa2b0affb2eb",
        "381ad9e3edddf52f209a601eeb0f5e05b8ed5da2",
    },
    "wave19_integration_head": {
        "1257559e6af5d17e06a54602ce47bcb8892dacba",
    },
    "wave20_integration": {
        WAVE20_HEAD,
        "44f22bd7a0616144f2f513e6b2bfba21a4664b16",
        "799b74850214542199838f8958ee91a1455a081c",
        "8058f1cb2639bd2954d460a6f622aad14cde8ee5",
        "887930e3974df4956a3b3b3ed8a15416ab5c1770",
        "8cab0930e5377ee58e8d1bc533a7d240a0f2bdb6",
        "950482fe1d964d96232c5d3beb0001d0d2fdcb90",
        "f48229b5415752f489780da893795dfe3305565a",
    },
    "wave21_integration_identity": {
        "3da4a566c927f8f3e3984a619b4850ad6fffe9be",
        "5e379248ffe5a6f810f55fed9b4aaadeb0dc5118",
        "63d04313f40b094861ded75daf43a045aa537066",
        "783117ed771b0f150990e38c156a7afd6489a7d0",
        "93d114731c8809015574dc64ef6237d58d961619",
        "e80e357cfe5404ac816093e3b4a9691d5ba941bf",
    },
    "wave21_worker_shell_wrapper": {
        "043557ab92c1ce7a56784be2cd27877500f50b3f",
        "2e4a5d19ac0998c1c950ad8a181a3c7797493e28",
        "3155c02b5d1560a424dfd7e1211894d7b128d5c6",
        "3aced48d483e38451fcf4e847f65df769b3da5c7",
        "3d37b0e504bafa4e8ed2ab8931f915f04cd33ecd",
        "48adc22648891aa47a50ecfcf95eca36f3c0131f",
        "682c435a53884c035c603b10e4277f8bb6dbde36",
        "7671a1901daa2affb064083a4b2fafc2b4f8c754",
        "769da666c2cf06718000bd353aa6cd936cc7971c",
        "9bc487e23e3378992bde7153fef7314ee924274c",
        "a995c5d8348b2918f0760bbc25f9ada8879cc3aa",
        "cd7f1801f5a664e64ca100ca8405a458a1961813",
        "fb972451ab15c6bd867ecd060ddbb8087c879d04",
        "fd19329523905168b2fd487905b59d3e85865e6c",
    },
}


def _load():
    spec = importlib.util.spec_from_file_location("author_email_control", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


aec = _load()


# --- this checkout ---------------------------------------------------------------------------


def test_agents_names_the_required_email_once_and_the_script_types_none() -> None:
    required = aec.required_email(ROOT)
    assert required.endswith("@users.noreply.github.com")
    assert "@" not in SCRIPT.read_text(encoding="utf-8").replace("]+@[", "")


def test_the_ledger_is_the_recorded_one_and_is_closed_at_the_wave21_merge() -> None:
    ledger = aec.load_ledger(ROOT)
    assert aec.ledger_shape_problems(ledger) == []
    assert ledger["closed_at"] == WAVE21_AUTHOR_CONTROL_MERGE
    by_class: dict[str, set[str]] = {name: set() for name in ledger["classes"]}
    for row in ledger["rows"]:
        by_class[row["class"]].add(row["commit"])
    assert by_class == RECORDED
    required = aec.required_email(ROOT)
    for row in ledger["rows"]:
        assert (row["author_email"], row["committer_email"]) != (required, required)


def test_history_of_this_checkout_carries_no_unrecorded_author_email() -> None:
    code, result = aec.check(ROOT)
    if code == aec.CANNOT_DECIDE:
        # not a pass of the control: there is no history here to hold it to
        assert not in_ci(), f"CI must check out full history (fetch-depth: 0): {result['why']}"
        assert result["state"] == "cannot_decide"
        return
    assert code == aec.HELD, "\n".join(result.get("problems", []))
    assert result["unrecorded"] == []


def test_the_makefile_names_the_commands() -> None:
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    for target, command in (
        ("author-email-history", "check"),
        ("author-email-identity", "identity"),
        ("author-email-hooks-install", "install-hooks"),
        ("author-email-hooks-status", "hook-status"),
    ):
        recipe = makefile.split(f"\n{target}: ## ")[1].split("\n\n")[0]
        assert recipe.endswith(f"\t$(AUTHOR_EMAIL_CONTROL) {command}"), target
    assert "AUTHOR_EMAIL_CONTROL = $(PYTHON) scripts/author_email_control.py\n" in makefile


# --- scripted repositories -------------------------------------------------------------------


class Toy:
    def __init__(self, path: Path) -> None:
        self.repo = path
        path.mkdir()
        (path / "scripts").mkdir()
        (path / "data" / "integration").mkdir(parents=True)
        (path / "scripts" / SCRIPT.name).write_bytes(SCRIPT.read_bytes())
        (path / "AGENTS.md").write_text(
            f"10. **Rule.** Set the author email repo-locally (`{REQUIRED}`); no more.\n",
            encoding="utf-8",
        )
        self.git("init", "-q", "-b", "trunk")
        self.count = 0

    def env(self, author: str | None, committer: str | None) -> dict[str, str]:
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith(("GIT_", "GITHUB_")) and k != "CI"
        }
        env.update(
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM="1",
            GIT_AUTHOR_NAME="toy",
            GIT_COMMITTER_NAME="toy",
            GIT_AUTHOR_DATE="2026-01-01T00:00:00Z",
            GIT_COMMITTER_DATE="2026-01-01T00:00:00Z",
        )
        if author is not None:
            env["GIT_AUTHOR_EMAIL"] = author
        if committer is not None:
            env["GIT_COMMITTER_EMAIL"] = committer
        return env

    def git(
        self,
        *args: str,
        author: str | None = REQUIRED,
        committer: str | None = REQUIRED,
        check: bool = True,
    ) -> subprocess.CompletedProcess:
        done = subprocess.run(
            ["git", "-C", str(self.repo), *args],
            capture_output=True,
            text=True,
            env=self.env(author, committer),
        )
        if check:
            assert done.returncode == 0, done.stderr
        return done

    def commit(self, author: str = REQUIRED, committer: str = REQUIRED) -> str:
        self.count += 1
        (self.repo / f"file{self.count}").write_text(str(self.count), encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", f"c{self.count}", author=author, committer=committer)
        return self.head()

    def head(self) -> str:
        return self.git("rev-parse", "HEAD").stdout.strip()

    def ledger(self, closed_at: str, rows: list[tuple[str, str, str]]) -> None:
        doc = {
            "schema": aec.LEDGER_SCHEMA,
            "what": "toy",
            "closed_at": closed_at,
            "classes": {"toy": "a planted exception"},
            "rows": [
                {"commit": sha, "author_email": a, "committer_email": c, "class": "toy"}
                for sha, a, c in rows
            ],
        }
        (self.repo / aec.LEDGER_REL).write_text(json.dumps(doc), encoding="utf-8")

    def check(self, **env: str) -> tuple[int, dict]:
        return aec.check(self.repo, self.env(None, None) | env)

    def run(self, command: str, author: str | None, committer: str | None):
        return subprocess.run(
            [sys.executable, str(self.repo / "scripts" / SCRIPT.name), command],
            capture_output=True,
            text=True,
            env=self.env(author, committer),
        )


def test_a_wrong_author_or_committer_fails_and_only_a_closed_row_excuses_it(tmp_path) -> None:
    toy = Toy(tmp_path / "toy")
    first = toy.commit()
    toy.ledger(first, [])
    assert toy.check()[0] == aec.HELD

    wrong_author = toy.commit(author=OTHER)
    code, result = toy.check()
    assert code == aec.PROBLEM and result["unrecorded"] == [wrong_author]

    # disclosed and closed at that commit: held, and the row is counted
    toy.ledger(wrong_author, [(wrong_author, OTHER, REQUIRED)])
    code, result = toy.check()
    assert code == aec.HELD and result["recorded_exceptions_in_this_history"] == 1

    # a later commit with a wrong committer is not excused by the earlier row
    wrong_committer = toy.commit(committer=OTHER)
    code, result = toy.check()
    assert code == aec.PROBLEM and result["unrecorded"] == [wrong_committer]

    # and adding a row for it does not excuse it either: the ledger is closed
    toy.ledger(wrong_author, [(wrong_author, OTHER, REQUIRED), (wrong_committer, REQUIRED, OTHER)])
    code, result = toy.check()
    assert code == aec.PROBLEM
    assert any("is not an ancestor of closed_at" in p for p in result["problems"])

    # a conforming descendant does not make the wrong commit go away
    toy.ledger(wrong_author, [(wrong_author, OTHER, REQUIRED)])
    toy.commit()
    assert toy.check()[1]["unrecorded"] == [wrong_committer]


def test_a_stale_or_mistyped_row_and_a_malformed_ledger_are_problems(tmp_path) -> None:
    toy = Toy(tmp_path / "toy")
    good = toy.commit()
    bad = toy.commit(author=OTHER, committer=OTHER)

    toy.ledger(bad, [(bad, OTHER, OTHER), (good, REQUIRED, REQUIRED)])
    code, result = toy.check()
    assert code == aec.PROBLEM
    assert any("carries the required e-mail" in p for p in result["problems"])

    toy.ledger(bad, [(bad, OTHER, REQUIRED)])
    code, result = toy.check()
    assert code == aec.PROBLEM
    assert any("e-mails git does not give" in p for p in result["problems"])

    toy.ledger(bad, [(bad, OTHER, OTHER), (bad, OTHER, OTHER)])
    assert toy.check()[0] == aec.PROBLEM

    (toy.repo / aec.LEDGER_REL).write_text('{"schema": "x"}', encoding="utf-8")
    assert toy.check()[0] == aec.PROBLEM

    (toy.repo / aec.LEDGER_REL).unlink()
    assert toy.check()[0] == aec.CANNOT_DECIDE


def test_history_that_cannot_be_read_is_cannot_decide_and_never_held(tmp_path) -> None:
    toy = Toy(tmp_path / "toy")
    first = toy.commit(author=OTHER)
    toy.ledger(first, [(first, OTHER, REQUIRED)])
    toy.commit()  # commits the ledger too
    assert toy.check()[0] == aec.HELD

    shallow = tmp_path / "shallow"
    toy.git("clone", "-q", "--depth", "1", toy.repo.as_uri(), str(shallow))
    code, result = aec.check(shallow, toy.env(None, None))
    assert (code, result["why"]) == (aec.CANNOT_DECIDE, "shallow_clone")

    export = tmp_path / "export"
    export.mkdir()
    for rel in ("AGENTS.md", aec.LEDGER_REL):
        (export / rel).parent.mkdir(parents=True, exist_ok=True)
        (export / rel).write_bytes((toy.repo / rel).read_bytes())
    code, result = aec.check(export, toy.env(None, None))
    assert (code, result["why"]) == (aec.CANNOT_DECIDE, "no_git_checkout")

    # the same copy placed inside another repository is still not a checkout of this one
    inside = toy.repo / "copy"
    inside.mkdir()
    for rel in ("AGENTS.md", aec.LEDGER_REL):
        (inside / rel).parent.mkdir(parents=True, exist_ok=True)
        (inside / rel).write_bytes((toy.repo / rel).read_bytes())
    code, result = aec.check(inside, toy.env(None, None))
    assert (code, result["why"]) == (aec.CANNOT_DECIDE, "no_git_checkout")

    (toy.repo / "AGENTS.md").write_text("no rule here\n", encoding="utf-8")
    assert toy.check()[0] == aec.CANNOT_DECIDE


def test_a_hosted_pull_request_merge_is_read_through_its_parents(tmp_path) -> None:
    toy = Toy(tmp_path / "toy")
    base = toy.commit()
    toy.ledger(base, [])
    toy.git("checkout", "-q", "-b", "request")
    lane = toy.commit()
    toy.git("checkout", "-q", "trunk")
    toy.commit()
    # what the hosting site checks out for a pull_request run: its own merge, its own e-mail
    toy.git("merge", "-q", "--no-ff", "-m", "site merge", "request", author=OTHER, committer=OTHER)
    merge = toy.head()

    code, result = toy.check()
    assert code == aec.PROBLEM and result["unrecorded"] == [merge]
    code, result = toy.check(GITHUB_EVENT_NAME="pull_request")
    assert code == aec.HELD and lane in result["heads"] and merge not in result["heads"]

    # a wrong commit on the request itself is still found
    toy.git("checkout", "-q", "request")
    wrong = toy.commit(author=OTHER)
    toy.git("checkout", "-q", "trunk")
    toy.git("reset", "-q", "--hard", "HEAD^")
    toy.git("merge", "-q", "--no-ff", "-m", "site merge", "request", author=OTHER, committer=OTHER)
    code, result = toy.check(GITHUB_EVENT_NAME="pull_request")
    assert code == aec.PROBLEM and result["unrecorded"] == [wrong]


def test_identity_reads_what_the_next_commit_would_carry(tmp_path) -> None:
    toy = Toy(tmp_path / "toy")
    assert toy.run("identity", REQUIRED, REQUIRED).returncode == aec.HELD
    for author, committer, role in ((OTHER, REQUIRED, "author"), (REQUIRED, OTHER, "committer")):
        done = toy.run("identity", author, committer)
        assert done.returncode == aec.PROBLEM
        result = json.loads(done.stderr[: done.stderr.rindex("}") + 1])
        assert [role in p for p in result["problems"]] == [True]
        assert f"git config --local user.email {REQUIRED}" in result["remedy"]
    # the repo-local setting is what the rule asks for, and it is read
    toy.git("config", "--local", "user.email", REQUIRED)
    toy.git("config", "--local", "user.name", "toy")
    assert toy.run("identity", None, None).returncode == aec.HELD
    toy.git("config", "--local", "user.email", OTHER)
    assert toy.run("identity", None, None).returncode == aec.PROBLEM


def test_the_hooks_refuse_a_commit_and_a_merge_through_git_itself(tmp_path) -> None:
    toy = Toy(tmp_path / "toy")
    base = toy.commit()
    assert set(aec.hook_states(toy.repo).values()) == {"not_installed"}
    assert toy.run("hook-status", REQUIRED, REQUIRED).returncode == aec.PROBLEM
    assert toy.run("install-hooks", REQUIRED, REQUIRED).returncode == aec.HELD
    assert set(aec.hook_states(toy.repo).values()) == {"installed"}
    assert toy.run("hook-status", REQUIRED, REQUIRED).returncode == aec.HELD

    (toy.repo / "new").write_text("x", encoding="utf-8")
    toy.git("add", "-A")
    for author, committer in ((OTHER, REQUIRED), (REQUIRED, OTHER)):
        done = toy.git("commit", "-q", "-m", "x", author=author, committer=committer, check=False)
        assert done.returncode != 0 and "would carry" in done.stderr
        assert toy.head() == base
    done = toy.git("commit", "-q", "-m", "x", "--author", f"toy <{OTHER}>", check=False)
    assert done.returncode != 0 and toy.head() == base
    toy.git("commit", "-q", "-m", "x")
    trunk = toy.head()
    assert trunk != base

    toy.git("checkout", "-q", "-b", "lane", base)
    toy.commit()
    toy.git("checkout", "-q", "trunk")
    done = toy.git("merge", "-q", "--no-ff", "-m", "m", "lane", committer=OTHER, check=False)
    assert done.returncode != 0 and toy.head() == trunk
    toy.git("merge", "--abort", check=False)
    toy.git("merge", "-q", "--no-ff", "-m", "m", "lane")
    assert toy.head() != trunk

    # a limit kept in view: --no-verify goes past the hook, and the history check then names it
    (toy.repo / "past").write_text("x", encoding="utf-8")
    toy.git("add", "-A")
    toy.git("commit", "-q", "--no-verify", "-m", "past the hook", author=OTHER)
    toy.ledger(base, [])
    code, result = toy.check()
    assert code == aec.PROBLEM and result["unrecorded"] == [toy.head()]


def test_install_leaves_another_hook_as_it_is(tmp_path) -> None:
    toy = Toy(tmp_path / "toy")
    toy.commit()
    hook = aec.hooks_dir(toy.repo) / "pre-commit"
    hook.parent.mkdir(parents=True, exist_ok=True)
    hook.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    assert toy.run("install-hooks", REQUIRED, REQUIRED).returncode == aec.PROBLEM
    assert hook.read_text(encoding="utf-8") == "#!/bin/sh\nexit 0\n"
    assert aec.hook_states(toy.repo) == {
        "pre-commit": "another_hook",
        "pre-merge-commit": "not_installed",
    }
