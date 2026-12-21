"""WO-0586: write the Origami dashboards and the Bubble Card modules file.

Usage: ORIGAMI_SRC=<origami source> python3 generate.py <dashboards dir> <modules file>
HA runs it (shell_command.dean_origami_generate) at start and after each git-sync:
dashboards in /config/origami, modules in /config/www/bubble/bubble-modules.yaml.
The dashboards are written to a new folder first, then the folder replaces the old one.
"""
import pathlib, shutil, sys
import base
import dashboards

out, mods = pathlib.Path(sys.argv[1]), sys.argv[2]
base.modules(mods)
tmp = out.with_name(out.name + '.new')
shutil.rmtree(tmp, ignore_errors=True)
dashboards.WWW = pathlib.Path(mods).parent.parent
dashboards.main(tmp)
old = out.with_name(out.name + '.old')
shutil.rmtree(old, ignore_errors=True)
if out.exists():
    out.rename(old)
tmp.rename(out)
shutil.rmtree(old, ignore_errors=True)
print('origami: dashboards in', out, 'modules in', mods)
