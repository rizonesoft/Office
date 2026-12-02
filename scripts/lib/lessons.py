# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Read the lesson files of `docs/lessons/` (D00 T05 §1; the format is `docs/lessons/README.md`).

A lesson is frontmatter of flat `key: value` lines between two `---` lines, then a one-paragraph body. `read` refuses
what makes a file unreadable as a lesson: no frontmatter, a line that is not `key: value`, an unknown or duplicate
key, a missing required key, and an `id` that differs from the file name. The value rules (dates, roles, sources and
the rest) are `check_store`'s, which `scripts/lessons.py check` prints in one run and the index (D00 T05 §2:
`build_index`, `query`, `rank`) requires to be clean. Stdlib only.
"""
import datetime
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import sqlite3
import subprocess
import tempfile

REQUIRED = ("id", "applies", "topics", "roles", "source", "added", "status")
OPTIONAL = ("fix", "retired_by", "revised", "apart")
KEYS = REQUIRED + OPTIONAL
LINE = re.compile(r"^([a-z_]+):(?:[ \t]+(.*?))?\s*$")


class LessonError(Exception):
    """A file that cannot be read as a lesson. `problems` holds every structural fault found in it, each naming the
    file and the key, so one run reports them all; the message is the first."""

    def __init__(self, problems):
        self.problems = list(problems) if isinstance(problems, (list, tuple)) else [problems]
        super().__init__("; ".join(self.problems))


def lesson_files(folder):
    """The lesson files of `folder`: every `*.md` in it but the README; `triage/` and other folders are not read."""
    return sorted(p for p in Path(folder).glob("*.md") if p.is_file() and p.name.lower() != "readme.md")


def read(path):
    """{key: value, ..., "body": text} of the lesson at `path`; LessonError when it cannot be read as one."""
    path = Path(path)
    name = path.name
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise LessonError(f"{name}: cannot be read ({error})") from None
    lines = text.replace("\r\n", "\n").split("\n")
    if not lines or lines[0].strip() != "---":
        raise LessonError(f"{name}: no frontmatter (the first line must be ---)")
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        raise LessonError(f"{name}: the frontmatter is not closed by a --- line") from None
    fields, problems = {}, []
    for number, line in enumerate(lines[1:end], 2):
        if not line.strip():
            continue
        match = LINE.match(line)
        if not match:
            problems.append(f"{name}: line {number} is not a flat key: value line")
            continue
        key, value = match[1], (match[2] or "").strip()
        if key not in KEYS:
            problems.append(f"{name}: unknown key {key!r}")
        elif key in fields:
            problems.append(f"{name}: duplicate key {key!r}")
        else:
            fields[key] = value
    problems += [f"{name}: missing key {k!r}" for k in REQUIRED if k not in fields]
    if "id" in fields and fields["id"] != path.stem:
        problems.append(f"{name}: id {fields['id']!r} differs from the file name {path.stem!r}")
    if problems:
        raise LessonError(problems)
    fields["body"] = "\n".join(lines[end + 1:]).strip()
    return fields


def items(value):
    """The comma-separated items of a field value, stripped, empty ones dropped."""
    return [part.strip() for part in value.split(",") if part.strip()]


def topics(readme):
    """The words the README's Topics list allows: each `- \\`word\\`` item under its `## Topics` heading."""
    words, inside = set(), False
    for line in Path(readme).read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            inside = line.strip().lower() == "## topics"
            continue
        match = re.match(r"^- `([a-z0-9-]+)`", line)
        if inside and match:
            words.add(match[1])
    return words


# The rules of docs/lessons/README.md (D00 T05 §1), shared by `scripts/lessons.py check` and the index (§2).

ID = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
ROLES = {"main", "reader"}  # and `all`; the removed writer roles (section-writer, principal-implementer) are refused
STATUSES = {"active", "retired"}
MAX_BODY = 600
DASHES = {"—": "em dash", "–": "en dash"}
REVIEW_SOURCE = re.compile(r"^(?P<record>[^#\s]+\.md)#(?P<kind>round|plan|completion|reconciliation)"
                           r"(?:-(?P<number>[1-9][0-9]{0,3}))?/finding-(?P<finding>[1-9][0-9]{0,3})$")
DECISION_SOURCE = re.compile(r"^decision-(?P<number>[1-9][0-9]{0,5})$")  # bounded, so int() never fails
SPEC = "docs/specs/2026-10-23-campaign-scope-design.md"
GIT_SECONDS = 60
# A review pass's heading: `## Round 3: astra (...)`, `## Completion review: ...`; the reviewer is always named.
PASS_HEADING = re.compile(r"^## [A-Z][^:]*: [a-z0-9-]+ \(")


def git(root, *args):
    """(exit code, standard output) of a short git command in `root`."""
    done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=GIT_SECONDS)
    return done.returncode, done.stdout


class Repository:
    """What the checks ask of the repository: its files, its commits and the decisions of the campaign spec. Each
    answer is remembered, so a store of thousands of lessons asks git once per distinct commit and glob."""

    def __init__(self, root):
        self.root = Path(root)
        code, out = git(self.root, "ls-files", "-z")
        listed = out.split("\0") if code == 0 else []
        # A tracked file must still be there: an unstaged deletion counts as gone.
        self.files = [PurePosixPath(f) for f in listed if f and (self.root / f).is_file()]
        spec = self.root / SPEC
        text = spec.read_text(encoding="utf-8") if spec.is_file() else ""
        self.decisions = {int(m[1]) for m in re.finditer(r"(?m)^(\d+)\. \*\*", text)}
        self._globs, self._commits = {}, {}

    def matches(self, glob):
        if glob not in self._globs:
            self._globs[glob] = any(f.full_match(glob) for f in self.files)
        return self._globs[glob]

    def commit_on_head(self, ref):
        if ref not in self._commits:
            ok = bool(re.fullmatch(r"[0-9a-f]{7,40}", ref))
            ok = ok and git(self.root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")[0] == 0
            self._commits[ref] = ok and git(self.root, "merge-base", "--is-ancestor", ref, "HEAD")[0] == 0
        return self._commits[ref]


# A finding in a review round: a numbered item whose text opens with its severity, in any form the records use:
# `**P1, ...`, `**P1: ...`, `**P1. ...`, `**P1:** ...`, `**P1.** ...`, `**[P1] ...`, `**P1** ...`, `**P1**, ...`.
FINDING = re.compile(r"^\s*(\d+)\.\s+\*\*\[?(P[123])\]?(\*\*)?[,:.]?(\*\*)?\s+(.*)$")
LOCATION = re.compile(r"`([^`\s]+:\d+(?:-\d+)?)`")
# The one other form: the location first, the severity in brackets: `` **`path:line` (P2): ...``.
FINDING_BY_PLACE = re.compile(r"^\s*(\d+)\.\s+\*\*((?:`[^`]+`(?:\s*(?:,|and)\s*)?)+)\s*\((P[123])\)[:,]?\s+(.*)$")
# A numbered item whose bold opening names a severity: a finding, in a known form or not.
LOOKS_LIKE_A_FINDING = re.compile(r"^\s*\d+\.\s+\*\*[^*]{0,200}\bP[123]\b")


# A completion gap that names its class before its severity (with an optional title prefix and optional backticks around the class): `**missing-in-scope, P2**: ...`, `**Title: `missing-in-scope`, P2.** ...`, `..., P2:** ...`, `..., P2**. ...`, or `... · P2**. ...`.
FINDING_BY_CLASS = re.compile(
    r"^\s*(\d+)\.\s+\*\*(?:[^*\n]+:\s*)?`?(?:missing-in-scope|missing-out-of-scope|in-scope|out-of-scope)`?"
    r"(?:\s*/\s*[a-z-]+)?\s*[,|\u00b7]\s*(P[123])[:.]?(?:\s+[^*\n]+)?\*\*[:.]?\s+(.*)$",
    re.IGNORECASE,
)
# A reconciliation's own finding, labelled as new before its severity: `**New finding, P3: Its title.** ...`, `**New finding, P2.** ...`, `**New finding (P2), title.** ...`, `**New finding, P3, record.** ...`, or `**New finding: P2.** ...`.
FINDING_NEW = re.compile(
    r"^\s*(\d+)\.\s+\*\*New finding(?:[,:]\s*|\s*\()(P[123])\)?(?:,\s*[a-z][a-z-]*(?=[.:]|\*\*))?[,:.]?(?:\*\*)?[:.]?\s+(.*)$",
    re.IGNORECASE,
)
# In a reconciliation, an item saying an earlier gap is closed or open reports on that gap; it is not a new finding.
# The status is the label itself: the bold text opens with it (`**closed, P2:**`, `**open, P3, gap 2:**`), names a
# prior gap before a colon (`**Gap 3: open, P2.**`, `**Completion gap 2: open, P2.**`, never `New finding:`), or
# follows the severity directly (`**P1, open: ...`). Words inside a finding's title are not a status.
STATUS = re.compile(
    r"^\s*\d+\.\s+\*\*(?:(?:closed|open)\b"
    r"|(?:(?:completion|reconciliation|plan|round|prior|previous)"
    r"(?:\s+(?:and\s+)?(?:completion|reconciliation|plan|round|prior|previous|\d+))*\s+)?"
    r"(?:gap|finding|item)\b[^*\n]{0,40}:\s*(?:closed|open)\b"
    r"|\[?P[123]\]?,\s*(?:`[^`]+`[,:]\s*)*(?:closed|open)(?:\s+overall)?\s*:)",
    re.IGNORECASE,
)
PASS_START = re.compile(r"^## (?:(Plan review|Completion review|Reconciliation review)\b|Round (\d+)\b)")
PASS_KINDS = {"Plan review": "plan", "Completion review": "completion", "Reconciliation review": "reconciliation"}
PASS_END = re.compile(r"^(?:OVERALL|COMPLETION|RECONCILIATION):")


def pass_findings(record_text):
    """{(kind, n): [finding, ...]} for every review pass of a record, in the record's order (D00 T05 §9). `kind` is
    `plan`, `round`, `completion` or `reconciliation`; `n` is a round's printed number, and for the other kinds the
    pass's place among the passes of its kind from the top of the record, counted whether or not it raised a
    finding, so a pass appended later never renumbers an earlier one. Each finding is `{"k", "severity",
    "location", "sentence"}`, `k` being its place among its pass's findings from 1 (the printed number where a pass
    numbers them once through; older rounds restart the numbers under each lens: 82 of the first 1,003 findings share
    a printed number within their round). A pass's text runs from its heading to its closing line (`OVERALL:`,
    `COMPLETION:` or `RECONCILIATION:`) or the next pass heading, so lens headings inside it stay part of it and what
    the writer adds after it does not; text inside a fenced code block is a quotation and is not read. A numbered item
    that names a severity in a form this reader does not know is
    kept with severity `?`, for the caller to refuse the record instead of dropping the finding."""
    passes, counts, current, kind, fenced = {}, {}, None, None, False
    for line in record_text.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced  # a fenced block quotes text: an example heading or finding in it is neither
            continue
        if fenced:
            continue
        start = PASS_START.match(line)
        if start:
            if start[2]:
                kind, number = "round", int(start[2])
            else:
                kind = PASS_KINDS[start[1]]
                number = counts[kind] = counts.get(kind, 0) + 1
            current = passes.setdefault((kind, number), [])
            continue
        if current is None:
            continue
        if PASS_HEADING.match(line):
            current = None  # a pass of a kind this reader does not list
            continue
        found, placed, classed = FINDING.match(line), FINDING_BY_PLACE.match(line), FINDING_BY_CLASS.match(line)
        if kind == "reconciliation" and STATUS.match(line):
            pass  # a report on an earlier gap
        elif found:
            rest = found[5].replace("**", "")
            current.append(_finding(len(current) + 1, found[2], LOCATION.search(rest), rest))
        elif placed:
            current.append(_finding(len(current) + 1, placed[3], LOCATION.search(placed[2]), placed[4].replace("**", "")))
        elif classed:
            rest = classed[3].replace("**", "")
            current.append(_finding(len(current) + 1, classed[2].upper(), LOCATION.search(rest), rest))
        elif FINDING_NEW.match(line):
            new = FINDING_NEW.match(line)
            rest = new[3].replace("**", "")
            current.append(_finding(len(current) + 1, new[2], LOCATION.search(rest), rest))
        elif LOOKS_LIKE_A_FINDING.match(line):
            current.append({"k": len(current) + 1, "severity": "?", "location": "", "sentence": line.strip()[:200]})
        if PASS_END.match(line):
            current = None
    return passes


def _finding(k, severity, where, told):
    # The sentence says what is wrong: a completion gap's class label and a leading location are told elsewhere.
    told = re.sub(r"^\|\s*", "", told)
    told = re.sub(r"^(?:missing-in-scope|missing-out-of-scope|in-scope|out-of-scope)(?:\s*/\s*[a-z-]+)?:?\s*", "", told)
    told = re.sub(r"^`[^`]+`[:,]?\s*", "", told)
    sentence = re.split(r"(?<=[.!?])\s", told, maxsplit=1)[0].strip()
    return {"k": k, "severity": severity, "location": where[1] if where else "", "sentence": sentence[:200]}


def pass_label(kind, number):
    """How a pass is written in a triage line: `round 3`, `reconciliation 2`, `plan` (`plan 2` for a second one)."""
    if kind in ("round", "reconciliation"):
        return f"{kind} {number}"
    return kind if number == 1 else f"{kind} {number}"


def round_findings(record_text):
    """{round number: [finding, ...]}: the rounds of `pass_findings`."""
    return {number: found for (kind, number), found in pass_findings(record_text).items() if kind == "round"}


def finding_at(record_text, kind, number, finding):
    """None when the record has no such pass; else whether that pass has a finding `finding` (its place among the
    pass's findings, as `pass_findings` counts them)."""
    passes = pass_findings(record_text)
    if (kind, int(number)) not in passes:
        return None
    return 1 <= int(finding) <= len(passes[(kind, int(number))])


def finding_in(record_text, round_number, finding):
    """`finding_at` for a round."""
    return finding_at(record_text, "round", round_number, finding)

def problems_of(lesson, repo, allowed_topics):
    """The rule problems of one read lesson, each naming the rule."""
    found = []
    name = lesson["id"]

    def say(rule, detail):
        found.append(f"{name}: {rule}: {detail}")
    for key, value in lesson.items():
        if key != "body" and not value:
            say("empty value", f"{key} is empty")
    if lesson["id"] and not ID.fullmatch(lesson["id"]):
        say("id", f"{lesson['id']!r} is not kebab-case")
    if lesson["status"] and lesson["status"] not in STATUSES:
        say("status", f"{lesson['status']!r} is neither active nor retired")
    if lesson["added"]:
        try:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", lesson["added"]):
                raise ValueError
            datetime.date.fromisoformat(lesson["added"])
        except ValueError:
            say("added", f"{lesson['added']!r} is not a YYYY-MM-DD date")
    if lesson["status"] == "retired" and not lesson.get("retired_by"):
        say("retired_by", "a retired lesson names what now enforces it")
    if lesson.get("revised"):
        try:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", lesson["revised"]):
                raise ValueError
            if datetime.date.fromisoformat(lesson["revised"]) < datetime.date.fromisoformat(lesson["added"]):
                say("revised", f"{lesson['revised']} is before the lesson was added ({lesson['added']})")
        except ValueError:
            say("revised", f"{lesson['revised']!r} is not a YYYY-MM-DD date on or after added")
    for other in items(lesson.get("apart", "")):
        if not ID.fullmatch(other) or other == lesson["id"]:
            say("apart", f"{other!r} is not another lesson's id")
        elif not (repo.root / "docs" / "lessons" / f"{other}.md").is_file():
            say("apart", f"{other!r} names no lesson file")
    body = lesson["body"]
    if not body:
        say("body", "the body is empty")
    elif re.search(r"\n\s*\n", body):
        say("body", "the body is more than one paragraph")
    if len(body) > MAX_BODY:
        say("body length", f"{len(body)} characters, more than {MAX_BODY}")
    for char, label in DASHES.items():
        if any(char in value for value in lesson.values()):
            say("dash", f"an {label}")
    for key in ("applies", "topics", "roles"):
        if lesson[key] and not items(lesson[key]):
            say("empty value", f"{key} names nothing")
    for word in items(lesson["topics"]):
        if word not in allowed_topics:
            say("topics", f"{word!r} is not in the README's Topics list")
    roles = items(lesson["roles"])
    for role in roles:
        if role != "all" and role not in ROLES:
            say("roles", f"{role!r} is not all, main or reader")
    if "all" in roles and len(roles) > 1:
        say("roles", "all stands alone")
    source = lesson["source"]
    review, decision = REVIEW_SOURCE.match(source), DECISION_SOURCE.match(source)
    if review:
        record = review["record"]
        path = repo.root / record
        if not record.startswith("docs/reviews/") or not path.is_file():
            say("source", f"{record} is not a review record in the repository")
        else:
            kind, number = review["kind"], review["number"]
            if number is None and kind in ("round", "reconciliation"):
                say("source", f"a {kind} is named with its number ({kind}-N)")
            else:
                number = int(number or 1)
                try:
                    present = finding_at(path.read_text(encoding="utf-8"), kind, number, review["finding"])
                except (OSError, UnicodeDecodeError) as error:
                    present = "unread"  # a record that is there and cannot be read is a refusal, not a crash
                    say("source", f"{record} cannot be read ({type(error).__name__})")
                heading = f"## Round {number}" if kind == "round" else f"{pass_label(kind, number)} review"
                if present == "unread":
                    pass
                elif present is None:
                    say("source", f"{record} has no {heading} heading")
                elif not present:
                    say("source", f"{pass_label(kind, number)} of {record} has no finding {review['finding']}")
        fix = lesson.get("fix")
        if not fix:
            say("fix", "a review source names the commit that fixed the finding")
        elif not repo.commit_on_head(fix):
            say("fix", f"{fix!r} is not a commit in the history of HEAD")
    elif decision:
        if int(decision["number"]) not in repo.decisions:
            say("source", f"{SPEC} has no decision {decision['number']}")
        if lesson.get("fix"):
            say("fix", "only a review source takes a fix commit")
    elif source:
        say("source", f"{source!r} is neither <record>#round-N/finding-K (or #plan, #completion, #reconciliation-N) "
                      f"nor decision-<N>")
    if lesson["status"] == "active":
        for glob in items(lesson["applies"]):
            if glob != "*" and not repo.matches(glob):
                say("applies", f"{glob!r} matches no file the repository holds")
    return found


def check_store(root):
    """(problems, lessons): every problem of every lesson under `root`, one line each, and the lessons that read."""
    root = Path(root)
    folder = root / "docs" / "lessons"
    allowed = topics(folder / "README.md")
    repo = Repository(root)
    found, seen, good = [], {}, []
    for path in lesson_files(folder):
        try:
            lesson = read(path)
        except LessonError as error:
            found.extend(error.problems)
            continue
        if lesson["id"] in seen:
            found.append(f"{lesson['id']}: duplicate id: also {seen[lesson['id']]}")
        seen[lesson["id"]] = path.name
        found.extend(problems_of(lesson, repo, allowed))
        good.append(lesson)
    found.extend(triage_problems(root))
    return found, good


# Triage (D00 T05 §3): `docs/lessons/triage/<path>.md` holds the dispositions of the findings of the review record
# `docs/reviews/<path>.md`, one file per record, one line per finding: `round N finding K: <disposition> [reason]`.

REVIEWS = "docs/reviews"
TRIAGE_LINE = re.compile(r"^\s*(?:[-*]\s+)?(?:(round|reconciliation) (\d+)|(plan|completion)(?: (\d+))?) finding (\d+):"
                         r"\s+(\S+)(?:\s+(.*))?$")


class RecordError(Exception):
    """A review record or a triage file that cannot be used; the message names the file."""


def triage_path(root, record):
    """The triage file of the review record `record` (a repository path under docs/reviews/)."""
    return Path(root) / "docs" / "lessons" / TRIAGE / PurePosixPath(record).relative_to(REVIEWS)


def read_triage(root, record, repo=None):
    """({(kind, n, k): disposition} of the valid lines, [problem, ...]) of a record's triage file; both empty when
    there is none. A line is valid when its finding exists in the record, no earlier line triaged it, and its
    disposition is `lesson:<id>` naming a lesson file, `enforced:<path>` naming a file the repository holds, or
    `one-off` followed by a reason. RecordError when the triage file or its record cannot be read."""
    root = Path(root)
    path = triage_path(root, record)
    name = path.relative_to(root).as_posix()
    if not path.is_file():
        return {}, []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as error:
        raise RecordError(f"{name}: cannot be read ({type(error).__name__})") from None
    try:
        passes = pass_findings((root / record).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return {}, [f"{name}: its review record {record} does not exist or cannot be read"]
    valid, problems, seen = {}, [], set()
    for number, line in enumerate(lines, 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        where = f"{name}:{number}"
        match = TRIAGE_LINE.match(line)
        if not match:
            problems.append(f"{where}: not a triage line (round N finding K: <disposition> [reason]; plan, "
                            f"completion and reconciliation N name the other passes)")
            continue
        kind = match[1] or match[3]
        key = (kind, int(match[2] or match[4] or 1), int(match[5]))
        word, reason = match[6], (match[7] or "").strip()
        named = f"{pass_label(key[0], key[1])} finding {key[2]}"
        if key[:2] not in passes or not 1 <= key[2] <= len(passes[key[:2]]):
            problems.append(f"{where}: {record} has no {named}")
            continue
        if key in seen:
            # Two lines for one finding, whatever each says and whichever came first: neither stands, so the
            # finding stays outstanding until one is removed.
            problems.append(f"{where}: {named} already has a disposition"
                            + (f" ({valid[key]})" if key in valid else ""))
            valid.pop(key, None)
            continue
        seen.add(key)
        if word.startswith("lesson:"):
            lesson_id = word[len("lesson:"):].rstrip(",.;")
            if not ID.fullmatch(lesson_id) or not (root / "docs" / "lessons" / f"{lesson_id}.md").is_file():
                problems.append(f"{where}: lesson:{lesson_id} names no lesson file")
            else:
                valid[key] = f"lesson:{lesson_id}"
        elif word.startswith("enforced:"):
            target = word[len("enforced:"):].rstrip(",.;")
            held = (root / target).is_file() if repo is None else PurePosixPath(target) in repo.files
            if not target or ".." in PurePosixPath(target).parts or not held:
                problems.append(f"{where}: enforced:{target} names no file the repository holds")
            else:
                valid[key] = f"enforced:{target}"
        elif word.rstrip(",.;:") == "one-off":
            if not reason:
                problems.append(f"{where}: one-off needs a reason")
            else:
                valid[key] = "one-off"
        else:
            problems.append(f"{where}: {word!r} is not lesson:<id>, enforced:<path> or one-off")
    return valid, problems


def triage_problems(root, repo=None):
    """Every problem of every triage file under `root`, for `check`."""
    root = Path(root)
    base = root / "docs" / "lessons" / TRIAGE
    found = []
    for path in sorted(base.rglob("*.md")) if base.is_dir() else ():
        record = (PurePosixPath(REVIEWS) / path.relative_to(base).as_posix()).as_posix()
        try:
            found.extend(read_triage(root, record, repo)[1])
        except RecordError as error:
            found.append(str(error))
    return found


def review_records(root):
    """Every review record under docs/reviews/ that holds a review pass of any kind, as repository paths."""
    base = Path(root) / REVIEWS
    return [path.relative_to(root).as_posix() for path in sorted(base.rglob("*.md"))
            if any(PASS_START.match(line) for line in path.read_text(encoding="utf-8", errors="replace").splitlines())]


def candidates(root, records=None, untriaged=False, severities=("P1", "P2")):
    """The findings of the review `records` (all under docs/reviews/ when none is named) whose severity is one of
    `severities` (`P1` and `P2` unless `P3` is asked for too), from every pass (plan review, rounds, completion
    review, reconciliations), each `{"record", "kind", "number", "pass", "k", "severity", "location", "sentence"}`; with `untriaged`, only those with no valid line in
    the record's triage file. RecordError naming the file when a named record is missing, unreadable or holds no
    review pass, or a triage file cannot be read: an input that was skipped must never look like nothing to do."""
    root = Path(root)
    named = records is not None and len(records) > 0
    out = []
    for record in (records if named else review_records(root)):
        record = PurePosixPath(str(record).replace("\\", "/")).as_posix()
        try:
            text = (root / record).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as error:
            raise RecordError(f"{record}: cannot be read ({type(error).__name__})") from None
        passes = pass_findings(text)
        if not passes:
            raise RecordError(f"{record}: holds no review pass")
        unread = [(key, f) for key, found in passes.items() for f in found if f["severity"] == "?"]
        if unread:
            key, finding = unread[0]
            raise RecordError(f"{record}: {pass_label(*key)} finding {finding['k']} names a severity in a form this "
                              f"reader does not know ({finding['sentence'][:80]}); teach pass_findings the form")
        done = {}
        if untriaged:
            if not record.startswith(REVIEWS + "/"):
                raise RecordError(f"{record}: is not under {REVIEWS}/, so it has no triage file")
            done = read_triage(root, record)[0]
        for (kind, number), found in passes.items():  # in the record's own order
            for finding in found:
                if finding["severity"] in severities and (kind, number, finding["k"]) not in done:
                    out.append({"record": record, "kind": kind, "number": number,
                                "pass": pass_label(kind, number), **finding})
    return out

# The index (D00 T05 §2): `build/lessons.sqlite`, a cache of the active lessons that makes them findable. The files
# are the truth; the index is rebuilt whenever they, or the triage files that count a lesson's evidence, change.

INDEX = os.path.join("build", "lessons.sqlite")
TRIAGE = "triage"
# A triage line is `<finding>: <disposition> [reason]`; its disposition is the first word after the first colon.
DISPOSITION = re.compile(r"^\s*(?:[-*]\s+)?[^:\n]+:\s+lesson:([a-z0-9]+(?:-[a-z0-9]+)*)(?=[\s,.;]|$)")
MAX_LIMIT = 10


class StoreInvalid(Exception):
    """The lesson store breaks a rule, so no index is built from it; `problems` holds every line of `check`."""

    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__(f"{len(self.problems)} problem(s) in the lesson store")


class IndexError_(Exception):
    """The index could not be written; the earlier one, if any, is still in place."""


def _store_files(root):
    folder = Path(root) / "docs" / "lessons"
    triage = sorted(p for p in (folder / TRIAGE).rglob("*.md") if p.is_file()) if (folder / TRIAGE).is_dir() else []
    readme = [folder / "README.md"] if (folder / "README.md").is_file() else []
    return lesson_files(folder), triage, readme


def cited_records(lessons):
    """The review records the lessons cite, sorted: part of what the index's digest covers."""
    found = set()
    for lesson in lessons:
        match = REVIEW_SOURCE.match(lesson.get("source", ""))
        if match:
            found.add(match["record"])
    return sorted(found)


def store_digest(root, records=()):
    """A digest of everything a valid index depends on, so a query never serves a store that `check` would now
    refuse: the lesson files, the triage files and the README by name, size and modification time; the campaign
    spec (its decisions) and the cited review `records` the same way; the commit at HEAD (a `fix` must be in its
    history); and git's list of tracked files with those deleted from the working tree (an `applies` glob must match
    a file that is still there). No file's content is read, so a query over thousands of lessons stays quick."""
    root = Path(root)
    digest = hashlib.sha256()

    def stamp(path):
        try:
            stat = path.stat()
            digest.update(f"{path.relative_to(root).as_posix()}\0{stat.st_size}\0{stat.st_mtime_ns}\n".encode())
        except OSError:
            digest.update(f"{path}\0gone\n".encode())
    for group in _store_files(root):
        for path in group:
            stamp(path)
    for name in (SPEC, *records):
        stamp(root / name)
    for args in (("rev-parse", "HEAD"), ("ls-files", "-z"), ("ls-files", "-d", "-z")):
        code, out = git(root, *args)
        digest.update(f"{' '.join(args)}\0{code}\0".encode() + hashlib.sha256(out.encode()).digest())
    return digest.hexdigest()

def evidence(root):
    """{lesson id: findings behind it}: the lines of the files under `docs/lessons/triage/` whose disposition is
    `lesson:<id>` (§3 writes those files; with none, every count is zero). Each line counts once, by the word that
    follows its first colon; a lesson mentioned in the reason of another disposition is not counted."""
    counts = {}
    for path in _store_files(root)[1]:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            match = DISPOSITION.match(line)  # the line's own disposition, once: a lesson named in a reason is not one
            if match:
                counts[match[1]] = counts.get(match[1], 0) + 1
    return counts


def build_index(root):
    """Write `build/lessons.sqlite` from a store that passes every rule: a temporary file beside it, then a replace,
    so an interrupted or failed build leaves the earlier index whole. StoreInvalid when a rule is broken;
    IndexError_ when the file cannot be written. Returns the number of active lessons indexed."""
    root = Path(root)
    problems, lessons = check_store(root)
    if problems:
        raise StoreInvalid(problems)
    records = cited_records(lessons)
    digest = store_digest(root, records)
    counts = evidence(root)
    target = root / INDEX
    tmp = None
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".lessons.", suffix=".tmp", dir=target.parent)
        os.close(fd)
        db = sqlite3.connect(tmp)
        try:
            db.executescript(
                "CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);"
                "CREATE TABLE lessons (id TEXT PRIMARY KEY, roles TEXT, topics TEXT, source TEXT, added TEXT,"
                " body TEXT, evidence INTEGER);"
                "CREATE TABLE globs (id TEXT, glob TEXT);"
                "CREATE VIRTUAL TABLE bodies USING fts5(id UNINDEXED, body);")
            active = [lesson for lesson in lessons if lesson["status"] == "active"]
            db.execute("INSERT INTO meta VALUES ('digest', ?)", (digest,))
            db.execute("INSERT INTO meta VALUES ('records', ?)", (json.dumps(records),))
            db.executemany("INSERT INTO lessons VALUES (?, ?, ?, ?, ?, ?, ?)", [
                (l["id"], ",".join(items(l["roles"])), ",".join(items(l["topics"])), l["source"], l["added"],
                 l["body"], counts.get(l["id"], 0)) for l in active])
            db.executemany("INSERT INTO globs VALUES (?, ?)",
                           [(l["id"], glob) for l in active for glob in items(l["applies"])])
            db.executemany("INSERT INTO bodies VALUES (?, ?)", [(l["id"], l["body"]) for l in active])
            db.commit()
        finally:
            db.close()
        os.replace(tmp, target)
        tmp = None
        return len(active)
    except (OSError, sqlite3.Error) as error:
        raise IndexError_(f"the lesson index could not be written ({type(error).__name__}: {error})") from None
    finally:
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:
                pass  # the temporary file is already gone


def open_index(root):
    """An open connection to a current index, rebuilding it first when it is missing, unreadable or stale."""
    root = Path(root)
    target = root / INDEX
    current = False
    if target.is_file():
        try:
            db = sqlite3.connect(target)
            try:
                meta = dict(db.execute("SELECT key, value FROM meta"))
                records = json.loads(meta.get("records", "[]"))
                current = meta.get("digest") == store_digest(root, records)
            finally:
                db.close()
        except (sqlite3.Error, ValueError, TypeError):
            current = False  # not a database, or not this one: rebuilt
    if not current:
        build_index(root)
    return sqlite3.connect(target)


def specificity(glob):
    """How specific a glob is, as a pair that sorts: (1 for an exact path with no wildcard, else 0; its literal
    characters less its wildcards). An exact path therefore outranks every pattern that also matches it, whatever
    their lengths; among patterns `scripts/*.py` (10) outranks `scripts/**/*.py` (9); a bracket class is one wildcard,
    so the characters inside it earn nothing; and `*`, which applies to everything, is the least specific of all."""
    plain = re.sub(r"\[[^\]]*\]", "?", glob)
    wild = sum(plain.count(char) for char in "*?")
    return (0 if wild else 1, len(plain) - 2 * wild)

def rank(found):
    """The one order every query result takes. `found` is {id: lesson} where each lesson holds `tier` (0 a glob
    matched a path, 1 a topic was asked for, 2 the text matched), `specific` (the `specificity` of its most specific
    matching glob), `text_rank` (FTS5's rank, smaller is better), `evidence`, `added` and `id`. A path match comes first, the
    most specific glob first; then a topic match; then a text match by FTS5's rank; within each, more evidence, then
    the newer date, then the id."""
    def key(lesson):
        exact, literal = lesson["specific"]
        within = (-exact, -literal) if lesson["tier"] == 0 else (0, lesson["text_rank"] if lesson["tier"] == 2 else 0)
        newer = -datetime.date.fromisoformat(lesson["added"]).toordinal()
        return (lesson["tier"], within, -lesson["evidence"], newer, lesson["id"])
    return sorted(found.values(), key=key)


def query(root, paths=(), role="main", topics_asked=(), text="", limit=5):
    """(the first `limit` matching lessons in rank order, how many more matched). A lesson matches when its roles
    include `role` or are `all`, AND a glob of it matches one of `paths`, or one of its topics is asked for, or its
    body holds every word of `text` (literal words: punctuation and FTS syntax in it are never an expression). Each
    lesson is returned once, with `why` saying what matched."""
    db = open_index(root)
    try:
        lessons = {row[0]: {"id": row[0], "roles": row[1].split(","), "topics": row[2].split(","), "source": row[3],
                            "added": row[4], "body": row[5], "evidence": row[6]}
                   for row in db.execute("SELECT id, roles, topics, source, added, body, evidence FROM lessons")}
        globs = {}
        for lesson_id, glob in db.execute("SELECT id, glob FROM globs"):
            globs.setdefault(lesson_id, []).append(glob)
        words = re.findall(r"\w+", text or "")
        ranks = {}
        if words:
            phrase = " ".join('"' + word.replace('"', '""') + '"' for word in words)
            ranks = dict(db.execute("SELECT id, rank FROM bodies WHERE bodies MATCH ? ORDER BY rank", (phrase,)))
    finally:
        db.close()
    targets = [PurePosixPath(str(path).replace("\\", "/")) for path in paths]
    found = {}
    for lesson_id, lesson in lessons.items():
        if role not in lesson["roles"] and "all" not in lesson["roles"]:
            continue
        matched = [glob for glob in globs.get(lesson_id, [])
                   if any(glob == "*" or target.full_match(glob) for target in targets)]
        asked = [topic for topic in topics_asked if topic in lesson["topics"]]
        if matched:
            best = max(matched, key=specificity)
            lesson.update(tier=0, specific=specificity(best), text_rank=0.0, why=f"glob {best}")
        elif asked:
            lesson.update(tier=1, specific=(0, 0), text_rank=0.0, why=f"topic {asked[0]}")
        elif lesson_id in ranks:
            lesson.update(tier=2, specific=(0, 0), text_rank=ranks[lesson_id], why=f"text {' '.join(words)}")
        else:
            continue
        lesson["why"] += f"; evidence {lesson['evidence']}"
        found[lesson_id] = lesson
    ordered = rank(found)
    return ordered[:limit], max(0, len(ordered) - limit)


# Upkeep (D00 T05 §8): a store that only grows stops working, so each area has a ceiling, and lessons that could be
# one, or that did not stop their fault, are work to do before a phase closes.

LESSON_CEILING = 40  # active lessons in one group
# Two lessons could be one when their texts share this share of their words (of four letters or more). Measured on
# the first fifteen lessons, 2026-11-12: lessons that teach different things share at most 0.14, the median 0.05.
MERGE_SIMILARITY = 0.30


def similarity(first, second):
    """The share of words (four letters or more, case ignored) two lesson bodies have in common, from 0 to 1."""
    one = set(re.findall(r"[a-z]{4,}", first.lower()))
    two = set(re.findall(r"[a-z]{4,}", second.lower()))
    return len(one & two) / len(one | two) if one | two else 0.0
RUN = re.compile(r"^- Run: (\d{4}-\d{2}-\d{2})")


def pass_runs(record_text):
    """{(kind, n): the date of the pass's `- Run:` line, or None when it has none}, for the passes `pass_findings`
    lists, numbered the same way."""
    runs, counts, current, fenced = {}, {}, None, False
    for line in record_text.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
            continue
        if fenced:
            continue
        start = PASS_START.match(line)
        if start:
            if start[2]:
                current = ("round", int(start[2]))
            else:
                kind = PASS_KINDS[start[1]]
                counts[kind] = counts.get(kind, 0) + 1
                current = (kind, counts[kind])
            runs.setdefault(current, None)
            continue
        if current is None:
            continue
        match = RUN.match(line)
        if match and runs[current] is None:
            runs[current] = datetime.date.fromisoformat(match[1])
        if PASS_HEADING.match(line) or PASS_END.match(line):
            current = None
    return runs


def group_of(glob):
    """The area a glob belongs to: its leading folders that hold no wildcard, at most two (`scripts/*.py` and
    `scripts/a.py` are `scripts`, `scripts/lib/*.py` is `scripts/lib`); `*` is its own group, and a pattern with no
    literal folder is `.`, the repository's top."""
    if glob == "*":
        return "*"
    folders = []
    for part in glob.split("/")[:-1]:
        if any(char in part for char in "*?[") or len(folders) == 2:
            break
        folders.append(part)
    return "/".join(folders) or "."


def report(root):
    """The state of the store for upkeep: `{"groups": {group: {"active": [lesson, ...], "retired": [id, ...]}},
    "over": [group, ...], "mergeable": [(group, id, id, topic), ...], "failing": [(id, record, pass, k, date), ...]}`.
    Active lessons are sorted by evidence, most first; a lesson counts once in each group its globs fall in.
    Mergeable: two active lessons of one group that share a topic, have a pair of globs matching the same tracked
    files or one's files within the other's, and say much the same (`similarity` of their bodies at or above
    MERGE_SIMILARITY), unless either names the other in `apart`. Failing: an active lesson a
    triage line names for a pass run on a later day than the later of its `added` and `revised` dates. StoreInvalid
    when the store breaks a rule; RecordError when a pass a triage line names carries no `Run:` date."""
    root = Path(root)
    problems, lessons = check_store(root)
    if problems:
        raise StoreInvalid(problems)
    counts = evidence(root)
    repo = Repository(root)
    by_id = {lesson["id"]: lesson for lesson in lessons}
    groups = {}
    for lesson in lessons:
        for group in sorted({group_of(glob) for glob in items(lesson["applies"])}):
            slot = groups.setdefault(group, {"active": [], "retired": []})
            if lesson["status"] == "active":
                slot["active"].append({**lesson, "evidence": counts.get(lesson["id"], 0)})
            else:
                slot["retired"].append(lesson["id"])
    for slot in groups.values():
        slot["active"].sort(key=lambda lesson: (-lesson["evidence"], lesson["id"]))
        slot["retired"].sort()
    matched = {}

    def files_of(glob):
        if glob not in matched:
            matched[glob] = (frozenset(repo.files) if glob == "*"
                             else frozenset(f for f in repo.files if f.full_match(glob)))
        return matched[glob]

    def overlap(first, second):
        for a in items(first["applies"]):
            for b in items(second["applies"]):
                one, two = files_of(a), files_of(b)
                if one and two and (one <= two or two <= one):
                    return True
        return False
    mergeable = []
    for group in sorted(groups):
        active = sorted(groups[group]["active"], key=lambda lesson: lesson["id"])
        for index, first in enumerate(active):
            for second in active[index + 1:]:
                shared = sorted(set(items(first["topics"])) & set(items(second["topics"])))
                kept_apart = (second["id"] in items(first.get("apart", ""))
                              or first["id"] in items(second.get("apart", "")))
                pair = (first["id"], second["id"])
                alike = similarity(first["body"], second["body"]) >= MERGE_SIMILARITY
                if shared and alike and not kept_apart and overlap(first, second) \
                        and not any(found[1:3] == pair for found in mergeable):
                    mergeable.append((group, first["id"], second["id"], shared[0]))
    failing = []
    base = root / "docs" / "lessons" / TRIAGE
    for path in sorted(base.rglob("*.md")) if base.is_dir() else ():
        record = (PurePosixPath(REVIEWS) / path.relative_to(base).as_posix()).as_posix()
        valid, _ = read_triage(root, record, repo)
        named = {key: word[len("lesson:"):] for key, word in valid.items() if word.startswith("lesson:")}
        if not named:
            continue
        runs = pass_runs((root / record).read_text(encoding="utf-8"))
        for (kind, number, k), lesson_id in sorted(named.items()):
            lesson = by_id.get(lesson_id)
            if lesson is None or lesson["status"] != "active":
                continue
            ran = runs.get((kind, number))
            if ran is None:
                raise RecordError(f"{record}: {pass_label(kind, number)} carries no `- Run:` date, so whether its "
                                  f"finding came after lesson {lesson_id} cannot be told")
            since = max(datetime.date.fromisoformat(lesson["added"]),
                        datetime.date.fromisoformat(lesson.get("revised") or lesson["added"]))
            if ran > since:  # the same day does not count: the dates hold no time
                failing.append((lesson_id, record, pass_label(kind, number), k, ran.isoformat()))
    over = [group for group in sorted(groups) if len(groups[group]["active"]) > LESSON_CEILING]
    return {"groups": groups, "over": over, "mergeable": mergeable, "failing": failing}


def reassign(root, lesson_id, disposition, delete=False):
    """Rewrite every `lesson:<lesson_id>` triage line to `disposition` (`lesson:<other>` when merging, `enforced:<path>`
    when a check replaced the lesson, `one-off <reason>` when it taught nothing), each triage file through a temporary
    file and a replace, and with `delete` remove the lesson file and take its id out of every other lesson's `apart`
    key. Returns how many triage lines changed. ValueError when the
    lesson or the target does not exist or the disposition is not one of the three."""
    root = Path(root)
    folder = root / "docs" / "lessons"
    if not ID.fullmatch(lesson_id) or not (folder / f"{lesson_id}.md").is_file():
        raise ValueError(f"no lesson {lesson_id!r} to reassign")
    word, _, reason = disposition.strip().partition(" ")
    if word.startswith("lesson:"):
        other = word[len("lesson:"):]
        if other == lesson_id or not ID.fullmatch(other) or not (folder / f"{other}.md").is_file():
            raise ValueError(f"lesson:{other} names no other lesson file")
    elif word.startswith("enforced:"):
        target = word[len("enforced:"):]
        if not target or ".." in PurePosixPath(target).parts or not (root / target).is_file():
            raise ValueError(f"enforced:{target} names no file the repository holds")
    elif word == "one-off":
        if not reason.strip():
            raise ValueError("one-off needs a reason")
    else:
        raise ValueError(f"{word!r} is not lesson:<id>, enforced:<path> or one-off")
    changed = 0
    base = folder / TRIAGE
    for path in sorted(base.rglob("*.md")) if base.is_dir() else ():
        lines = path.read_text(encoding="utf-8").split("\n")
        rewritten = []
        for line in lines:
            match = TRIAGE_LINE.match(line)
            if match and match[6].rstrip(",.;") == f"lesson:{lesson_id}":
                head = line[:match.start(6)]
                kept = f" {match[7].strip()}" if match[7] and word != "one-off" else ""
                rewritten.append(f"{head}{disposition.strip()}{kept}")
                changed += 1
            else:
                rewritten.append(line)
        if rewritten != lines:
            _replace_text(path, "\n".join(rewritten))
    if delete:
        # Another lesson that kept itself `apart` from this one must not be left naming a file that is gone.
        for path in lesson_files(folder):
            if path.stem == lesson_id:
                continue
            lines = path.read_text(encoding="utf-8").split("\n")
            rewritten = []
            for line in lines:
                match = re.match(r"^apart:[ \t]*(.*)$", line)
                if match and rewritten.count("---") < 2:
                    left = [other for other in items(match[1]) if other != lesson_id]
                    if left:
                        rewritten.append("apart: " + ", ".join(left))
                    continue  # an `apart` that named only the deleted lesson goes with it
                rewritten.append(line)
            if rewritten != lines:
                _replace_text(path, "\n".join(rewritten))
        (folder / f"{lesson_id}.md").unlink()
    return changed


def _replace_text(path, text):
    """Write `text` to `path` through a temporary file beside it and a replace."""
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise