#!/usr/bin/env python3
"""P720S20 UFS bring-up, using the shared 41S/M8 UMS9620 platform.

The initial probe loads only display/USB; touch and power diagnostics are
explicit make-probe options. No 41S SGM41513 address remap, ST7123 firmware
or AW883xx amplifier is inherited.
"""
from pathlib import Path
import runpy

HERE=Path(__file__).resolve().parent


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


def _version_major(kernel):
    """Major number of the tree (7 for 7.x, 6 for 6.x)."""
    try:
        mk = (Path(kernel) / "Makefile").read_text()
        for line in mk.splitlines():
            if line.startswith("VERSION ="):
                return int(line.split("=")[1].strip())
    except Exception:
        pass
    return 0


def _has_of_gpio(kernel):
    return (Path(kernel) / "include/linux/of_gpio.h").exists()


def _header_fixup(kernel):
    """7.x dropped linux/of_gpio.h; vendor sources still include it."""
    if _has_of_gpio(kernel):
        print("   header fixup: skipped (of_gpio.h still present)")
        return
    root = Path(kernel)
    fixed = []
    for base in ("drivers", "include", "sound", "net"):
        d = root / base
        if not d.is_dir():
            continue
        for path in d.rglob("*.[ch]"):
            try:
                text = path.read_text(errors="ignore")
            except OSError:
                continue
            if "linux/of_gpio.h" not in text:
                continue
            path.write_text(text.replace("#include <linux/of_gpio.h>",
                                         "#include <linux/gpio/consumer.h>"))
            fixed.append(str(path.relative_to(root)))
    print("   header fixup: %d file(s): %s" % (len(fixed), fixed[:8]))


def _charger_full(fn, kernel, what):
    """The charger patch series assumes the 7.2 charger-manager layout; on a
    newer tree it may not apply.  Record and continue."""
    try:
        fn(kernel)
    except Exception as exc:
        first = (str(exc).strip().splitlines() or [type(exc).__name__])[0]
        _FAILED.append(("charger-hardware-full:" + what, first))
        print("   !! patch skipped charger-hardware-full:" + what + ": " + first)


def apply(kernel):
    kernel=Path(kernel)
    full=runpy.run_path(str(HERE.parent/'common/charger-hardware-full.py'))
    _charger_full(full['restore'], kernel, 'restore')
    runpy.run_path(str(HERE.parent/'m8/prepare-kernel.py'))['apply'](
        kernel,recipient='changxing60',
        charger_adapter=runpy.run_path(str(HERE/'charger.py'))['apply'])
    for path in ('common/ufs.py','common/display-pipeline.py','common/display-dsi-fifo.py','common/dwc3-sink-start.py',
                 'common/display-bindings.py','common/display-resume-planes.py','changxing60/display-ready.py',
                 'yuanhang41s/display.py','yuanhang41s/spi.py','yuanhang41s/display-imports.py',
                 'changxing60/touch.py','changxing60/spi-timing.py',
                 'changxing60/spi-do-stay.py','changxing60/spi-fifo.py',
                 'changxing60/spi-interval.py','changxing60/spi-rx-clear.py','changxing60/audio.py',
                 'changxing60/audio-dapm.py'):
        _soft(str(HERE.parent/path), kernel)
    # Own DT has the legacy UMP96xx CC controller, the combined UMS9620 PHY
    # and a real BQ boost regulator. Reuse the shared manual/host-sink ABI,
    # without importing the 41S TCPM or its charger register table.
    for path in ('common/dwc3-host-policy.py', 'common/dwc3-host-sink.py'):
        _soft(str(HERE.parent/path), kernel)
    _charger_full(full['apply'], kernel, 'apply')



    if _version_major(kernel) >= 7:
        _soft(str(HERE/'wifi-73-fixup.py'), kernel)
    else:
        print('   wifi 7.3 fixup: skipped (kernel ' + str(_version_major(kernel)) + '.x)')
    _header_fixup(kernel)
    _report()

if __name__=='__main__':
    import sys
    apply(sys.argv[1])
