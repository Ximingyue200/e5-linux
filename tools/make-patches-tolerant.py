"""Make prepare-kernel.py tolerant: log a failing patch and continue.

Rewrites every `runpy.run_path(X)['apply'](kernel)` into `_soft(X, kernel)`,
adds the `_soft` helper and a summary at the end of apply().
Idempotent.
"""
import re
import sys
from pathlib import Path

HELPER = '''

_FAILED = []


def _soft(path, kernel, **kwargs):
    """Apply one board patch; record it and carry on if it does not fit."""
    try:
        runpy.run_path(str(path))["apply"](kernel, **kwargs)
    except Exception as exc:  # noqa: BLE001 - any failure means "this patch does not fit"
        first = (str(exc).strip().splitlines() or [type(exc).__name__])[0]
        _FAILED.append((Path(str(path)).name, first))
        print("   !! patch skipped %s: %s" % (Path(str(path)).parent.name + "/" + Path(str(path)).name, first))


def _report():
    if not _FAILED:
        print("   all board patches applied")
        return
    print("   === %d patch(es) did not apply ===" % len(_FAILED))
    for name, why in _FAILED:
        print("     - %s: %s" % (name, why))
'''

CALL = re.compile(r"^(\s*)runpy\.run_path\((str\([^\n]*?)\)\['apply'\]\(kernel\)\s*$", re.M)


def transform(path):
    p = Path(path)
    text = p.read_text()
    if '_soft(' in text:
        print('%s: already tolerant' % p)
        return 0

    count = 0

    def repl(m):
        nonlocal count
        count += 1
        return '%s_soft(%s, kernel)' % (m.group(1), m.group(2))

    text, n = CALL.subn(repl, text)
    print('%s: rewrote %d call(s)' % (p, n))

    # insert helper after the imports (before the first def)
    m = re.search(r"^(def |BASE =|HERE =)", text, re.M)
    if not m:
        print('%s: cannot find insertion point' % p, file=sys.stderr)
        return 1
    text = text[:m.start()] + HELPER.strip() + '\n\n\n' + text[m.start():]

    # report at the end of apply(): insert before the final top-level block
    m2 = re.search(r"^if __name__", text, re.M)
    tail = '\n    _report()\n'
    if m2:
        text = text[:m2.start()] + tail + '\n' + text[m2.start():]
    else:
        text = text + '\n' + tail

    p.write_text(text)
    compile(text, str(p), 'exec')
    print('%s: OK (syntax valid)' % p)
    return 0


def main():
    rc = 0
    for arg in sys.argv[1:]:
        rc |= transform(arg)
    return rc


if __name__ == '__main__':
    sys.exit(main())
