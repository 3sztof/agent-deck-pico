"""README theme gallery, on the board: for every theme, the overview with the pet below the
rows (two busy tabs) and a permission request. `tools/demo.py --themes` runs this and frames
each shot in the device picture. Made-up data only (app.py)."""

import sys

import app

import theme as themes

m = app.main
m.ANIMATE = False

for name in themes.THEMES:
    app.page("Agents", app.FEW, theme_name=name)
    m.pick_id = None
    m.render()
    m.led_update(force=True)
    sys.stdout.write("SCENE theme-{}-overview - {} {} {} 0\n".format(name, *m.led_rgb))
    import shot

    shot.dump(m.display)
    app.page("Ask", theme_name=name)
    m.render()
    m.led_update(force=True)
    sys.stdout.write("SCENE theme-{}-request - {} {} {} 0\n".format(name, *m.led_rgb))
    shot.dump(m.display)
print("DEMO END")
