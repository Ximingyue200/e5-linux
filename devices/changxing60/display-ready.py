"""Defer P720S20 panel probe until its actual DPHY supplier is ready.

The installed boot can enumerate DSI before DPHY. The vendor attach returns
EINVAL for that transient condition, after registering an embedded panel0
device backed by devm memory; probe failure then frees that live class device.
Check the supplier before allocating/registering the panel, allowing the
ordinary deferred-probe machinery to retry without leaving panel0 behind.

Handles both allocation forms:
  6.18  panel = devm_kzalloc(&slave->dev, sizeof(*panel), GFP_KERNEL);
  7.2   panel = devm_drm_panel_alloc(&slave->dev, struct sprd_panel, base, ...);
"""
from pathlib import Path


PREFLIGHT = '''static int sprd_panel_phy_ready(struct mipi_dsi_device *slave)
{
\tstruct device *phy_dev;
\tbool ready;

\tphy_dev = sprd_disp_pipe_get_output(slave->host->dev);
\tif (!phy_dev)
\t\treturn -EPROBE_DEFER;
\tready = dev_get_drvdata(phy_dev) != NULL;
\tput_device(phy_dev);
\treturn ready ? 0 : -EPROBE_DEFER;
}

'''

GUARD = ('\t/* A deferred PHY must not leave a freed panel0 class device. */\n'
         '\tret = sprd_panel_phy_ready(slave);\n'
         '\tif (ret)\n\t\treturn ret;\n\n')

# newest first: the tree we build against may carry either form
ANCHORS = (
    # 7.2: refcounted panel from devm_drm_panel_alloc()
    ('\tpanel = devm_drm_panel_alloc(&slave->dev, struct sprd_panel, base,\n'
     '\t\t\t\t     &sprd_panel_funcs, DRM_MODE_CONNECTOR_DSI);'),
    # 6.18: plain devm_kzalloc()
    '\tpanel = devm_kzalloc(&slave->dev, sizeof(*panel), GFP_KERNEL);',
)


def apply(kernel):
    path = Path(kernel) / 'drivers/unisoc_platform/sprd_disp/sprd_dsi_panel.c'
    source = path.read_text()

    anchor = 'static int sprd_panel_probe(struct mipi_dsi_device *slave)\n'
    if PREFLIGHT not in source:
        if source.count(anchor) != 1:
            raise ValueError('Unexpected P720S20 panel probe')
        source = source.replace(anchor, PREFLIGHT + anchor, 1)

    if GUARD not in source:
        for old in ANCHORS:
            if source.count(old) == 1:
                source = source.replace(old, GUARD + old, 1)
                break
        else:
            raise ValueError('Unexpected P720S20 panel allocation')

    path.write_text(source)
