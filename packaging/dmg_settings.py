# dmgbuild settings for the PyBasicGDIC installer image.
# Invoked from the repository root by packaging/build_macos.sh.
# dmgbuild execs this file, so __file__ is not defined.
import os
import sys

# dmgbuild injects `defines` into this file's globals before executing it.
options = globals().get("defines", {})
root = os.path.abspath(options.get("root", os.getcwd()))

here = os.path.join(root, "packaging")
sys.path.insert(0, here)

from dmg_layout import (
    APPLICATIONS_ICON,
    APP_ICON,
    ICON_SIZE,
    TEXT_SIZE,
    WINDOW_POSITION,
    WINDOW_SIZE,
)

app = os.path.abspath(options.get("app", os.path.join(root, "dist", "PyBasicGDIC.app")))
app_name = os.path.basename(app)

files = [app]
symlinks = {"Applications": "/Applications"}
badge_icon = None
icon = os.path.join(root, "src", "basicgdic", "data", "icons", "icon.icns")
background = os.path.join(here, "dmg-background.png")

window_rect = (WINDOW_POSITION, WINDOW_SIZE)
icon_size = ICON_SIZE
text_size = TEXT_SIZE
icon_locations = {
    app_name: APP_ICON,
    "Applications": APPLICATIONS_ICON,
}
hide_extensions = [app_name]
default_view = "icon-view"
show_status_bar = False
show_toolbar = False
format = "UDZO"
