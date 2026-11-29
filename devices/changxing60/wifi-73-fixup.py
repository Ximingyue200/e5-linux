"""cfg80211 / dma-direct API changes between 7.2 and 7.3, applied to sprd_wlan_combo.

Three changes in mainline 7.3:

  * cfg80211_ops.mgmt_tx and .remain_on_channel now take the cookie by value
    (u64) instead of a pointer (u64 *).
  * dma_capable() gained an "attrs" argument.

Everything else in the vendor driver is unchanged.
"""
from pathlib import Path

COMMON = 'drivers/unisoc_platform/sprd_wlan_combo/common/cfg80211.c'
SC2355_TX = 'drivers/unisoc_platform/sprd_wlan_combo/sc2355/tx.c'

REPLACEMENTS = (
    # --- remain_on_channel: cookie by value ---
    (COMMON,
     '\t\t\t\t    unsigned int duration, u64 *cookie,\n',
     '\t\t\t\t    unsigned int duration, u64 cookie,\n'),
    (COMMON,
     '\t*cookie = vif->listen_cookie = ++remain_index;\n'
     '\tnetdev_info(wdev->netdev, "%s %d for %dms, cookie %lld\\n",\n'
     '\t\t    __func__, chan->center_freq, duration, *cookie);\n',
     '\tcookie = vif->listen_cookie = ++remain_index;\n'
     '\tnetdev_info(wdev->netdev, "%s %d for %dms, cookie %lld\\n",\n'
     '\t\t    __func__, chan->center_freq, duration, cookie);\n'),
    (COMMON,
     '\t\t\t       channel_type, duration, cookie);\n',
     '\t\t\t       channel_type, duration, &cookie);\n'),
    (COMMON,
     '\tcfg80211_ready_on_channel(wdev, *cookie, chan, duration, GFP_KERNEL);\n',
     '\tcfg80211_ready_on_channel(wdev, cookie, chan, duration, GFP_KERNEL);\n'),
    # --- mgmt_tx: cookie by value ---
    (COMMON,
     '\t\t\t  struct cfg80211_mgmt_tx_params *params, u64 *cookie)\n',
     '\t\t\t  struct cfg80211_mgmt_tx_params *params, u64 cookie)\n'),
    (COMMON,
     '\t*cookie = ++mgmt_index;\n'
     '\tnetdev_info(wdev->netdev, "%s cookie %lld\\n", __func__, *cookie);\n',
     '\tcookie = ++mgmt_index;\n'
     '\tnetdev_info(wdev->netdev, "%s cookie %lld\\n", __func__, cookie);\n'),
    (COMMON,
     '\t\t\t\t   wait, cookie, buf, len);\n',
     '\t\t\t\t   wait, &cookie, buf, len);\n'),
    (COMMON,
     '\t\t\t\tcfg80211_mgmt_tx_status(wdev, *cookie, buf, len,\n',
     '\t\t\t\tcfg80211_mgmt_tx_status(wdev, cookie, buf, len,\n'),
    # --- dma_capable gained attrs ---
    (SC2355_TX,
     'dma_capable(wiphy_dev(hif->priv->wiphy), dma_addr, skb->len, true)',
     'dma_capable(wiphy_dev(hif->priv->wiphy), dma_addr, skb->len, true, 0)'),
)


def apply(kernel):
    kernel = Path(kernel)
    done = 0
    missing = []
    for rel, old, new in REPLACEMENTS:
        path = kernel / rel
        if not path.exists():
            missing.append(rel + ' (file missing)')
            continue
        text = path.read_text()
        if new in text:
            done += 1
            continue
        if old not in text:
            missing.append('%s: %r' % (Path(rel).name, old.strip()[:60]))
            continue
        path.write_text(text.replace(old, new, 1))
        done += 1
    print('   wifi 7.3 fixup: %d/%d applied' % (done, len(REPLACEMENTS)))
    for m in missing:
        print('   wifi 7.3 fixup MISS: ' + m)


if __name__ == '__main__':
    import sys
    apply(sys.argv[1])
