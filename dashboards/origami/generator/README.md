# Origami dashboards generator (WO-0586)

HA runs `generate.py` at start and after each git-sync (`shell_command.dean_origami_generate`):

- the dashboards Dean (dean-demo) and Origami Lab (hidden from the sidebar) go to `/config/origami/`
  (`configuration.yaml`, `lovelace.dashboards`), with the sample codes in `/config/origami/CODES.md`;
- the 11 Origami modules go to `/config/www/bubble/bubble-modules.yaml` (Bubble Card reads this
  file when Bubble Card Tools is not installed).

The Origami source (github.com/hazymorning/origami, a pinned tag) is in `/config/origami-src`:
the dean-tofu init container of Home Assistant downloads it (`ORIGAMI_VERSION`).
The theme is in git (`themes/origami.yaml`); after an Origami update, write it again:

```sh
curl -sL https://codeload.github.com/hazymorning/origami/tar.gz/refs/tags/V3.1 | tar -xz -C /tmp
cd dashboards/origami/generator
ORIGAMI_SRC=/tmp/origami-3.1 python3 base.py ../../../themes/origami.yaml
ORIGAMI_SRC=/tmp/origami-3.1 python3 -B generate.py /tmp/origami-out /tmp/bubble-modules.yaml  # test run
```

Light rule: each light control calls an SL script (skill home-assistant, one light path).
Brightness only shows (read-only slider).
