#!/usr/bin/env python3
"""Write clauses.tsv: every MUST and SHOULD requirement of the HiveMind specs.

    python spec_coverage/extract.py <architecture clone> [<commit or ref>]
    python spec_coverage/extract.py <architecture clone> [<commit or ref>] --check
    python spec_coverage/extract.py <architecture clone> --text

A clause id is ``<spec>/<section>/<hash>``. The hash covers the words of the
sentence, so an edit elsewhere never moves an id, and an edit of the sentence
always changes it. A sentence with several keywords gives one clause for each,
``<hash>.1``, ``<hash>.2``: a test can prove one of them and not the other.

The "Conformance" section of each spec repeats the body and is left out.
``--check`` writes nothing and fails when the committed list differs from the
specs, at the recorded commit if no other is given. ``--text`` prints the
sentence of each clause. The architecture repository is private, so the list
holds no text, and CI cannot run this script.
"""
import argparse
import hashlib
import re
import subprocess
import sys
from pathlib import Path

LIST = Path(__file__).with_name("clauses.tsv")
# A full stop ends a sentence, except in "e.g." and "i.e.".
SENTENCE_END = re.compile(r"(?<!e\.g\.)(?<!i\.e\.)(?<=[.!?])(?:\s+)(?=[A-Z*`\"(])")
# A bullet needs a space after it: a line can start with bold text.
NEW_BLOCK = re.compile(r"\s*([-*+]\s|\d+\.\s|\|)")


def git(repo, *args):
    return subprocess.run(["git", "-C", repo, *args], check=True, text=True,
                          capture_output=True).stdout


def blocks(markdown):
    """Yield (section, text) for each paragraph, list item and table row."""
    section, title, lines, fenced = "0", "", [], False

    def flush():
        text = " ".join(" ".join(lines).split())
        lines.clear()
        if text and title != "Conformance":
            yield section, text

    for line in markdown.splitlines():
        if line.lstrip().startswith("```"):
            yield from flush()
            fenced = not fenced
        elif fenced:
            continue
        elif line.startswith("#"):
            yield from flush()
            numbered = re.match(r"#+\s+(\d+(?:\.\d+)*)\.?\s+(.*)", line)
            if numbered:
                section, title = numbered.groups()
        elif not line.strip():
            yield from flush()
        else:
            line = re.sub(r"^\s*>\s?", "", line)
            if NEW_BLOCK.match(line):
                yield from flush()
            lines.append(line)
    yield from flush()


def sentences(text):
    """Split a block. A table cell keeps the first cell of its row as context."""
    if not text.startswith("|"):
        yield from SENTENCE_END.split(re.sub(r"^([-*+]|\d+\.)\s+", "", text))
        return
    first, *cells = [cell.strip() for cell in text.strip("|").split(" | ")]
    yield first
    for cell in cells:
        for sentence in SENTENCE_END.split(cell):
            yield f"{first}: {sentence}"


def requirements(sentence):
    """Yield (level, sentence) for each keyword, with only that keyword bold."""
    plain = " ".join(sentence.replace("**", "").replace("`", "").split())
    for match in re.finditer(r"\b(MUST|SHOULD)( NOT)?\b", plain):
        yield match[0], f"{plain[:match.start()]}**{match[0]}**{plain[match.end():]}"


def extract(repo, commit):
    rows, seen = [], set()
    for name in sorted(git(repo, "ls-tree", "--name-only", commit).split()):
        spec = re.fullmatch(r"hivemind-(\w+)-1\.md", name)
        if not spec:
            continue
        for section, block in blocks(git(repo, "show", f"{commit}:{name}")):
            for sentence in sentences(block):
                if "are used as in RFC 2119" in sentence:
                    continue
                parts = list(requirements(sentence))
                if not parts:
                    continue
                words = parts[0][1].replace("**", "")
                digest = hashlib.sha256(words.encode()).hexdigest()[:4]
                base = f"{spec[1].upper()}-1/{section}/{digest}"
                if base in seen:
                    sys.exit(f"two sentences share the id {base}: use a longer hash")
                seen.add(base)
                for n, (level, text) in enumerate(parts, 1):
                    rows.append((f"{base}.{n}" if len(parts) > 1 else base, level, text))
    return rows


def render(rows, commit):
    head = (f"# JarbasHiveMind/architecture {commit}\n"
            "# Written by extract.py. Do not edit.\nid\tlevel\n")
    return head + "".join(f"{clause}\t{level}\n" for clause, level, _ in rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("repo")
    parser.add_argument("ref", nargs="?")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--text", action="store_true")
    args = parser.parse_args()
    old = LIST.read_text()
    recorded = old.split()[2]
    old_rows = extract(args.repo, recorded)
    if args.text:
        for row in old_rows:
            print(*row, sep="\t")
        return
    ref = args.ref or (recorded if args.check else "origin/dev")
    commit = git(args.repo, "rev-parse", ref).strip()
    rows = extract(args.repo, commit)
    new = render(rows, commit)
    before = {clause: text for clause, _, text in old_rows}
    after = {clause: text for clause, _, text in rows}
    for clause in sorted(before.keys() - after.keys()):
        print(f"gone  {clause}  {before[clause]}")
    for clause in sorted(after.keys() - before.keys()):
        print(f"new   {clause}  {after[clause]}")
    if args.check:
        same = new.splitlines()[1:] == old.splitlines()[1:]
        sys.exit(0 if same else f"clauses.tsv does not match the specs at {ref}")
    LIST.write_text(new)
    print(f"{len(after)} clauses")


if __name__ == "__main__":
    main()
