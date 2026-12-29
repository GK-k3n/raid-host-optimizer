# Raid Host Optimizer

Host your SPT 5.0 co-op raids on a weaker PC, for example an office laptop. For a second PC that runs the game as a headless client, so without a picture.

**Requires** Fika 3.0.0 and its headless client 2.0.0. This is an independent project, not affiliated with Project Fika, the SPT team or Battlestate Games.

| | What it is for | Guide |
|---|---|---|
| **Raid Host Optimizer** | a mod for the headless client: far less CPU load, less memory | [Setup, settings, help, tested hardware](src/GKken-RaidHostOptimizer/README.md) |
| **Small game copy** | a tool that builds a copy of about 16 GB from your own 85 GB game folder | [Guide step by step](tools/small-game-copy/README.md) |

**Tested on a ThinkPad L14** (Core i5-1135G7, 16 GB memory, Windows 11): in test raids without human players, Streets with 40 to 45 bots ran at a steady 40 frames per second (measured with version 0.9.0).

## Where to start

1. Set up a normal headless client with the [guide of the Fika team](https://wiki.project-fika.com/advanced-features/headless-client) and play one raid.
2. Download the mod from the [releases](https://github.com/GK-k3n/raid-host-optimizer/releases) and follow [its guide](src/GKken-RaidHostOptimizer/README.md).
3. Optional: build the [small game copy](tools/small-game-copy/README.md).

Problems or questions: [open an issue](https://github.com/GK-k3n/raid-host-optimizer/issues).

## Building the mod

You need the .NET 10 SDK and an SPT 5.0 installation with Fika that has been started once with BepInEx.

```
dotnet build src/GKken-RaidHostOptimizer -c Release -p:SPT="C:\path\to\SPT"
```

`SPT` is the folder that contains `BepInEx`. The files of the game and of Fika are only referenced and never included here.

## Licence

[MIT](LICENSE). The code was written with AI assistance (Claude) and contains no code from Fika or the game.
