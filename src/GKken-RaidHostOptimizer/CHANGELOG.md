# Changelog

## 0.9.1

New name: Raid Host Optimizer. The mod works as before, only names and texts have changed.

- Files, folder, plugin ID and settings file have new names.
- Coming from 0.9.0: delete the old folder `GKken-FikaHeadlessLite` first. As long as it is there, the new version does not start. To keep your settings, rename the settings file `com.gkken.fikaheadlesslite.cfg` to `com.gkken.raidhostoptimizer.cfg` before the first start of the new version.
- Requires SPT 5.0.0 or 5.0.1 and Fika 3.0.0 with its headless client 2.0.0, as before.

## 0.9.0

First public version, for a headless client.

- Fewer collider syncs while bots move. This is the biggest saving.
- Two bot checks run less often, and picture and sound leftovers are stopped.
- 40 frames per second in the raid, faster loading.
- Less memory: unused mesh filters are removed, room acoustics are not loaded, the garbage collector stays on.
- Two fixes for Kolontay and his guards.
- Optional and off by default: simplified bots far away from every human.
- One log line per minute with bots, frames per second and slowest frame.
