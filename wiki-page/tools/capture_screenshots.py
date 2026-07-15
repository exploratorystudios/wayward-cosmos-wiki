#!/usr/bin/env python3
"""Capture deterministic Wayward Cosmos wiki screenshots.

Run from the repository root:

    .venv/bin/python wiki-page/tools/capture_screenshots.py

The script uses the real game renderers with SDL's headless video driver.  A
silent audio shim avoids spending capture time synthesising music; no visual
code is replaced.  All captures use the same seed and logical 1280x720 frame.
"""

from __future__ import annotations

import math
import os
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("HOME", "/tmp/wayward-cosmos-wiki-capture")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import pygame

from game import audio as audio_module


class _SilentAudioDirector:
    """AudioDirector-compatible no-op used only by this documentation tool."""

    enabled = False
    muted = True
    master = music_vol = sfx_vol = 0.0

    def __init__(self, game):
        self.game = game

    def __getattr__(self, _name):
        return lambda *args, **kwargs: None


audio_module.AudioDirector = _SilentAudioDirector

from game.main import Game
from game.space import Pirate
from game import menus


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "wiki-page" / "assets" / "screenshots"
SEED = 424242
SIZE = (1280, 720)


def save(game: Game, name: str, state=None, modal=None) -> None:
    state = state or game.state
    game.screen.fill((0, 0, 0))
    state.draw(game.screen)
    if modal is not None:
        modal.draw(game.screen, game.fonts)
    pygame.image.save(game.screen, OUT / name)
    print(f"captured {name}")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    game = Game(seed=SEED, size=SIZE)
    game.show_help = False

    # Launch collection / title UI.
    save(game, "01-launch-collection.png")

    game.launch()
    game.show_help = False
    game.messages.clear()

    # Normal system flight and a staged-but-authentic combat frame.
    game.space.target = game.space.nav_points()[0] if game.space.nav_points() else None
    save(game, "02-spaceflight.png", game.space)
    danger = max(2, game.system.node.danger)
    foe = Pirate(SEED ^ 0xC0FFEE, game.space.x + 390, game.space.y - 95,
                 danger, archetype="gunship", galaxy_index=game.galaxy_index)
    foe.heading = 190
    game.space.pirates = [foe]
    game.space.target = None
    save(game, "03-space-combat.png", game.space)
    game.space.pirates.clear()

    # Navigation charts.
    game.sysmap.open(game.system, return_state=game.space)
    game.sysmap.sel = game.sysmap._points()[0] if game.sysmap._points() else None
    save(game, "04-system-chart.png", game.sysmap)
    game.map.sel = game.galaxy.wormhole_node
    save(game, "05-galaxy-map.png", game.map)

    # Station and inventory interfaces, composited exactly as the main loop does.
    if game.system.stations:
        station = game.system.stations[0]
        save(game, "06-station-services.png", game.space,
             menus.station_menu(game, station))
    save(game, "07-ship-and-cargo.png", game.space, menus.inventory_menu(game))

    # Pick an actual landable home-system world and reveal its first site.
    planet = next(p for p in game.system.planets if p.landable)
    game.planet.enter(planet)
    struct = game.planet.structs[0]
    struct["found"] = True
    planet.locs_found = max(planet.locs_found, 1)
    game.planet.px = (struct["x"] - 220) % game.planet.WORLD if hasattr(game.planet, "WORLD") else (struct["x"] - 220) % 6000
    game.planet.py = struct["y"]
    dx = (struct["x"] - game.planet.px + 3000) % 6000 - 3000
    dy = (struct["y"] - game.planet.py + 3000) % 6000 - 3000
    game.planet.heading = math.degrees(math.atan2(dy, dx))
    game.planet.target_struct = struct
    save(game, "08-planet-surface.png", game.planet)

    # Real generated on-foot zone for the same site.
    game.zone.enter(struct, planet, game.system.node.danger,
                    lighting=dict(day=0.72, dusk=0.28, sun_dir=(0.8, -0.25)))
    game.zone.aim_x = game.zone.px + 100
    game.zone.aim_y = game.zone.py - 40
    save(game, "09-on-foot-zone.png", game.zone)

    # The player's procedural ship interior.
    game.deck.enter(game.space)
    save(game, "10-ship-interior.png", game.deck)

    pygame.quit()
    print(f"10 deterministic captures written to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
