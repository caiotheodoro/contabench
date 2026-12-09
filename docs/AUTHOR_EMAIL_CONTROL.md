# The author e-mail of a commit: the control, and the commits that are in history without it

`scripts/author_email_control.py`, `data/integration/author_email_exceptions.json`,
`tests/test_author_email_control.py`. Added by the wave-21 lane
`contabench-wave21/integration-author-email-control` on base
`098958e44e92b9128049f1f3eeef8af6a71f61c4`. Hand-written; no block of this file is generated.

## What happened

`AGENTS.md` rule 10 says to set the author e-mail repo-locally and names the address. A
repo-local setting lives in `.git/config`, which is not cloned, so a fresh clone commits with
whatever identity the machine has. Nothing in the tree read that before a commit or after it.

- The wave-19 integration head `1257559` was pushed with another address. The wave-20 audit
  disclosed it (`docs/WAVE19_INTEGRATION_AUDIT.md`) and left it as pushed.
- The wave-20 integration then repeated it: the integration commits on the first-parent chain of
  `contabench-wave20-integrated` from `799b748` to the head `098958e` carry that same other
  address as author and committer. The integration report listed it as a remaining blocker and
  the independent verifier as a nonblocking finding. The lane commits of that wave and its
  earlier preservation merges carry the required address.
- Reading the whole history for this lane found two more commits, of 2026-11-30, under a
  different person's address. Neither wave report named them.

Every such commit is a row of the ledger, with the two addresses git gives for it and one of
five classes. The ledger is the list; this file does not repeat the commit ids.

## Found while making this lane's own commits: the address is set by the agent shell

The lane's commits were made in a hosted agent session. There the interactive shell defines
`git` as a function that, for every git command, exports `GIT_AUTHOR_EMAIL` and
`GIT_COMMITTER_EMAIL` from a session file holding the requester's address. Environment
variables outrank `user.email`, so neither a repo-local setting nor variables set on the
command line change what such a session commits. That is one observed mechanism that produces
the other address of the wave-19 and wave-20 rows; whether it is what produced those rows was
not measured.

Three consequences, none hidden:

- **The commits of this lane carry that other address.** On the lane they were after
  `closed_at`, were not ledger rows, and `make author-email-history` exited 2 naming them. At
  wave-21 integration they were disclosed in the ledger together with the other already-pushed
  wave-21 worker and integration commits carrying a wrong address. That disclosure does not
  correct, approve or validate those commits; no commit was rewritten.
- **`make author-email-identity` cannot see a shell function.** It asks git from a child
  process, where the function does not exist, and so can answer `held` in a session that will
  commit with another address. It did so here.
- **The hooks do see it.** A hook runs inside the commit, with the variables the function set.
  With the hooks installed, such a session cannot commit at all until its identity is the
  required one.

Getting such a session to commit with the required address is a setting of the agent account
or of the session, outside this tree; it is the owner's. The wave-21 manual integration used
`/usr/bin/git` directly with the repo-local noreply identity, so the merge adopting this control
and the ledger-close commit carry the required address. An integration made by a shell that
overrides identity will still fail the history test, by design.

## What the ledger is and is not

- **A disclosure.** A row says that a pushed commit carries another address. It does not
  correct the commit, approve it, say why it happened, or say who typed it.
- **Not rewritten.** No commit was amended, rebased or filtered, and none will be by this
  control: the commits are pushed, later commits and committed receipts name them by id, and a
  rewrite would change every one of those ids.
- **Not validation.** The wave-20 head is a red checkpoint. A row says nothing about what a
  commit validates, and a held check says nothing about `make validate`.
- **Closed.** The ledger names `closed_at`, the wave-21 merge commit that adopted this
  control (`e4ace7176441841721393a748d423e9a291c8c84`). The check refuses a row that is not that
  commit or an ancestor of it. A commit made after it cannot be excused by adding a row;
  `tests/test_author_email_control.py` also pins `closed_at` and the rows. The wave-21
  integration advanced the closure exactly once, from the wave-20 head to that merge, so the
  already-pushed wrong-address commits discovered in this wave could be disclosed rather than
  rewritten.

## The control, going forward

| When | Command | What it does |
|---|---|---|
| Once per clone | `git config --local user.email <the address of AGENTS.md rule 10>` | The setting the rule asks for. No script of the tree runs it. |
| Once per clone | `make author-email-hooks-install` | Writes `pre-commit` and `pre-merge-commit` hooks that run the identity check. `git commit` and a `git merge` that makes a commit are refused before the commit exists. |
| Before the first merge of an integration | `make author-email-identity` | Reads what git would write as author and committer now, as a child process sees it. Exit 2 names the address and the remedy. Blind to a shell function that wraps `git` (above). |
| Before a push, and in `make test` | `make author-email-history` | Reads every commit reachable from HEAD. Exit 2 names each commit with another author or committer address that is not a ledger row. |

`make test` runs the history check as
`tests/test_author_email_control.py::test_history_of_this_checkout_carries_no_unrecorded_author_email`,
so `make validate` and the hosted run fail on a tree whose history holds such a commit.

If the check fails on commits that are not pushed, amend them with the right identity. If they
are pushed, do not rewrite them silently and do not add a ledger row silently: the wave-21
integration's one-time reopening is recorded in the integration report and in this file, and any
later reopening needs the same visible review. The check is designed to make either action a
deliberate, inspectable diff rather than a quiet erasure.

## Limits

- The hooks are local, are not cloned, and are not installed by anything automatic.
  `--no-verify`, `git cherry-pick`, `git rebase`, `git am` and a commit made on the hosting
  site run neither hook. The history check is what names those, after the fact.
- The history check cannot stop a push. It is not wired into the pre-push hook of
  `scripts/integration_gate.py`.
- Exit 3 (`cannot_decide`) is given for a copy without `.git`, a shallow clone, or a recorded
  commit that is not in the clone. It is never a pass. The test holds that answer locally and
  fails on it in CI, where history is checked out whole.
- In a hosted `pull_request` run the commit checked out is the hosting site's own merge. The
  check reads its two parents instead of it; that merge commit itself is not held.
- Only the e-mail is read. Names are not (history holds several), and the other half of rule
  10, no AI attribution lines, is not checked here.
- A lane branch is held like any other history: a lane commit with another address fails the
  check once merged. Lanes should run `make author-email-identity` too.
