#!/usr/bin/python3 -I
"""The build's gates. Every tool reports what is wrong to one Report; tools/build.py stops at the end with the whole list.

  fail(gate, key, why)   stops the build unless src/text/known-problems.json allows it ("allowed": {"gate key": reason})
  count(what, n)         something not checked yet: stops the build only when n is above the recorded number ("counts")
  note(key, why)         worth a look, never stops: build/line-notes.txt

An allowed problem that no longer happens is reported, so the list shrinks. `build.py --accept REASON` writes the current
failures and counts into the file: for a baseline, never to get past a new fault."""
import collections, json, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import game  # noqa: E402

KNOWN = game.REPO / 'src/text/known-problems.json'
JP = re.compile(r'[ぁ-ゖァ-ヺ一-鿿々ｦ-ﾟ]')
TAG = re.compile(r'\{[^}]*\}')
OWN = '♪♥☆★♭♯％＝←→\u3000０'                         # drawn with the game's own glyphs


class Report:
    def __init__(self):
        self.found, self.counts, self.notes = {}, {}, []
        self.known = json.loads(KNOWN.read_text()) if KNOWN.exists() else {'allowed': {}, 'counts': {}}

    def fail(self, gate, key, why):
        self.found.setdefault(f'{gate} {key}', why)

    def count(self, what, n):
        self.counts[what] = n

    def note(self, key, why):
        self.notes.append(f'{key}\t{why}')

    def accept(self, reason):
        old = self.known['allowed']
        self.known = {'allowed': {k: old[k] if old.get(k, '').endswith(f': {why}') else f'{reason}: {why}' for k, why in sorted(self.found.items())}, 'counts': self.counts}
        KNOWN.write_text(json.dumps(self.known, ensure_ascii=False, indent=1) + '\n')

    def finish(self, stop=True):
        """Print the result; True if the build may go on."""
        allowed, was = self.known['allowed'], self.known['counts']
        new = {k: why for k, why in self.found.items() if not allowed.get(k, '').endswith(f': {why}')}
        (game.REPO / 'build/line-notes.txt').write_text('\n'.join(self.notes) + '\n')
        (game.REPO / 'build/problems.txt').write_text(''.join(f'{k}: {why}\n' for k, why in self.found.items()))
        per = collections.Counter(k.split()[0] for k in self.found)
        print(f'checks: {len(self.found)} problems ({", ".join(f"{g} {n}" for g, n in per.most_common()) or "none"}), '
              f'{len(self.found) - len(new)} of them listed; {len(self.notes)} notes in build/line-notes.txt')
        for what, n in self.counts.items():
            print(f'  {what}: {n}' + (f' (was {was[what]}: lower it with --accept)' if n < was.get(what, n) else ''))
        gone = [k for k in allowed if k not in self.found]
        if gone and stop:
            print(f'  {len(gone)} listed problems are fixed, take them out of {KNOWN.name}: ' + ', '.join(gone[:8]) + (' ...' if len(gone) > 8 else ''))
        over = [f'{what}: {n}, was {was.get(what, 0)}' for what, n in self.counts.items() if n > was.get(what, 0)]
        if not new and not over:
            return True
        print(f'{len(new) + len(over)} NEW PROBLEMS' + ('' if stop else ' (a test build: not stopped)'))
        for line in over + [f'{k}: {why}' for k, why in new.items()][:None if stop else 10]:
            print('  ' + line)
        return not stop


class Ledger:
    """Which step of the build changed which bytes. Two steps changing the same byte is a failure."""

    def __init__(self, rom):
        self.last, self.owner, self.runs = bytes(rom), {}, []

    def step(self, name, rom, report):
        now, old = bytes(rom), self.last.ljust(len(rom), b'\xff')
        at, size = 0, 4096
        while at < len(now):
            if now[at:at + size] != old[at:at + size]:
                for i in range(at, min(at + size, len(now))):
                    if now[i] == old[i]:
                        continue
                    if i in self.owner:
                        report.fail('bytes', f'{i:#x}', f'{name} changes a byte {self.owner[i]} already changed')
                    self.owner[i] = name
                    if self.runs and self.runs[-1][0] == name and i - self.runs[-1][2] <= 8:
                        self.runs[-1][2] = i
                    else:
                        self.runs.append([name, i, i])
            at += size
        self.last = now

    def write(self, path):
        path.write_text(''.join(f'{a:#08x}-{b:#08x} {b - a + 1:7d} {name}\n' for name, a, b in sorted(self.runs, key=lambda r: r[1])))


def glyphs(text):
    """Characters of English markup that neither our font nor the game's symbols can draw."""
    import printer
    return sorted({c for c in TAG.sub('', text) if c not in ' \n' and c not in printer.CHARS and c not in OWN})


def tags(text):
    return collections.Counter(t for t in TAG.findall(text) if t not in ('{p}', '{x:3a}'))      # 3a: the 8 px font's own colon


def style(jp, en):
    """House style rules a program can judge."""
    text, bad = TAG.sub('', en), []
    if re.search(r'\.{4,}', TAG.sub(' ', en)) and JP.search(jp):
        bad.append('more than three dots')
    if '...!' in text or re.search(r'(^|\{p\})\s*\.\.\.[^.?]*!', en):
        bad.append('ellipsis with "!"')
    if re.search(r'[~*]', text) and not re.search(r'[~*〜～＊]', jp):
        bad.append('tilde or asterisk')
    return bad


def line(report, key, jp, en):
    """Gates on one line of English against its Japanese markup."""
    if not en:
        report.fail('empty', key, 'no English')
        return
    if not en.strip():                     # a label blanked on purpose
        return
    if JP.search(en):
        report.fail('source', key, 'Japanese in the English')
    if odd := glyphs(en):
        report.fail('glyph', key, f'no glyph for {" ".join(odd)}')
    en_tags = tags(en.replace('{c:7f01}', ''))           # ours: the number before it is printed as a month name (printer.py strcat)
    if tags(jp) != en_tags:
        report.fail('markers', key, f'codes {dict(tags(jp) - en_tags)} missing, {dict(en_tags - tags(jp))} added')
    if faults := style(jp, en):
        report.fail('style', key, '; '.join(faults))
