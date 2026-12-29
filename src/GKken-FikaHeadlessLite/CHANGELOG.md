# Changelog

## 0.9.0

First public version, for a Fika 3.0.0 headless client.

- Fewer collider syncs while bots move. This is the biggest saving.
- Two bot checks run less often, and picture and sound leftovers are stopped.
- 40 frames per second in the raid, faster loading.
- Less memory: unused mesh filters are removed, room acoustics are not loaded, the garbage collector stays on.
- Two fixes for Kolontay and his guards.
- Optional and off by default: simplified bots far away from every human.
- One log line per minute with bots, frames per second and slowest frame.
