# Fika Headless Lite

Run a [Fika](https://github.com/project-fika) headless client for SPT 5.0 on a weaker PC, for example an older office laptop.

| | What it is for | Guide |
|---|---|---|
| **GKken-FikaHeadlessLite** | a mod for the headless client: far less CPU load, less memory | [Setup, settings, help, tested hardware](src/GKken-FikaHeadlessLite/README.md) |
| **Small game copy** | a tool that builds a copy of about 16 GB from your own 85 GB game folder | [Guide step by step](tools/small-game-copy/README.md) |

**Tested on a ThinkPad L14** (Core i5-1135G7, 16 GB memory, Windows 11): Streets of Tarkov with 40 to 45 bots at a steady 40 frames per second.

## Where to start

1. Set up a normal headless client with [Fika's guide](https://wiki.project-fika.com/advanced-features/headless-client) and play one raid.
2. Download the mod from the [releases](https://github.com/GK-k3n/fika-headless-lite/releases) and follow [its guide](src/GKken-FikaHeadlessLite/README.md).
3. Optional: build the [small game copy](tools/small-game-copy/README.md).

Problems or questions: [open an issue](https://github.com/GK-k3n/fika-headless-lite/issues).

## Building the mod

You need the .NET 10 SDK and an SPT 5.0 installation with Fika that has been started once with BepInEx.

```
dotnet build src/GKken-FikaHeadlessLite -c Release -p:SPT="C:\path\to\SPT"
```

`SPT` is the folder that contains `BepInEx`. Game and Fika files are only referenced and never included here.

## Licence

[MIT](LICENSE). The code was written with AI assistance (Claude) and contains no Fika code. Not affiliated with Project Fika, the SPT team or Battlestate Games.
