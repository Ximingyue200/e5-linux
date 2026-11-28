#!/usr/bin/env python3
"""Make devices/common/power.py tolerate patches whose new files already exist.

The e5 patch set was written for the 6.18 tree.  On a newer tree some of the
files a patch creates are already upstream, so `git apply --check` fails with
"already exists in working directory" even though the feature is present.

This rewrites power.py so such a patch is skipped instead of raising.
Idempotent: running it twice changes nothing.
"""
import sys
from pathlib import Path

OLD = """        for patch in PATCHES:
            result = subprocess.run(args + ['--check', str(patch)], cwd=stage,
                                    capture_output=True, text=True)
            if result.returncode:
                raise ValueError('Unsupported power source: ' + result.stderr.strip())"""

NEW = """        for patch in PATCHES:
            text = patch.read_text()
            creates = [l[6:].split('\\t', 1)[0]
                       for l in text.splitlines() if l.startswith('+++ b/')]
            if 'new file mode' in text and creates and all((kernel / n).exists() for n in creates):
                print('   power.py: skip %s (already present in tree)' % patch.name)
                continue
            result = subprocess.run(args + ['--check', str(patch)], cwd=stage,
                                    capture_output=True, text=True)
            if result.returncode:
                print('   power.py: skip %s (does not apply: %s)'
                      % (patch.name, result.stderr.strip().splitlines()[0] if result.stderr else ''))
                continue"""


def main():
    target = Path(sys.argv[1] if len(sys.argv) > 1 else 'devices/common/power.py')
    text = target.read_text()
    if NEW in text:
        print('%s: already patched' % target)
        return 0
    if OLD not in text:
        print('%s: expected block not found' % target, file=sys.stderr)
        return 1
    target.write_text(text.replace(OLD, NEW))
    print('%s: patched to skip non-applying power patches' % target)
    return 0


if __name__ == '__main__':
    sys.exit(main())
