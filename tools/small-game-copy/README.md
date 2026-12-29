# Small game copy for a headless client

A headless client normally needs the full game, about 85 GB. This tool builds a copy of about 16 GB from **your own** game folder. Your folder is only read, never changed. This is an independent tool, not affiliated with Battlestate Games, Project Fika or the SPT team.

There are no game files in this download. The finished copy consists of Battlestate Games' files, so it is only for your own PCs: **do not share it.**

**Contents:** 1. What you need · 2. Build the copy · 3. Before the first start · 4. Start and check · 5. If something does not work · 6. What becomes smaller · 7. Tested with · 8. Good to know

## 1. What you need

- A **working headless client** (SPT 5.0 with Fika 3.0.0 and its headless client 2.0.0). It must have hosted at least one raid. If you do not have one yet, start with the [guide of the Fika team](https://wiki.project-fika.com/advanced-features/headless-client).
- 25 GB of free space for the copy. The finished copy has about 16 GB.
- The original game, installed with its official launcher on the PC that runs the headless client. That guide requires this, and the small copy does not replace it.
- [Python](https://www.python.org/downloads/) 3.10 or newer. If the Windows installer shows the box "Add python.exe to PATH", tick it. Python is only needed on the PC where you build the copy.

You can build the copy on a fast PC and use it on a weak one.

## 2. Build the copy

1. Close the game, the headless client and `SPT.Server.exe`.
2. Download this project: on the [main page](https://github.com/GK-k3n/raid-host-optimizer) click the green button "Code", then "Download ZIP". Extract the ZIP.
3. Open the folder `tools\small-game-copy` in the Windows Explorer, click into the address bar, type `cmd` and press Enter. A black window opens. (If you install Python later, close this window and open a new one.)
4. Install the two packages that the tool needs:

       python -m pip install numpy lz4

5. Start the tool. The first path is your headless folder, the one that contains `EscapeFromTarkov.exe`. The second one is a new folder with a short path:

       python make_small_copy.py "C:\SPT-headless" "D:\SPT-small"

6. Wait for the line with `Done:`. It should look about like this:

       [  102 s] Done: 87.9 GB -> 16.1 GB, 8201 files shrunk and checked, 0 kept in full size

This took one to two minutes on my desktop PC with a fast SSD. An older PC needs much longer.

On Linux the steps are the same; use `python3` and your own paths.

## 3. Before the first start

**Your profiles.** The copy contains everything from your folder, so also the SPT server and the profiles as they are now, if they are in that folder. From now on there are two of them. Decide which server you use and only ever start that one. Otherwise your progress ends up in two different places.

| Your setup | What to do |
|---|---|
| **A.** Server and headless client stay on the same PC, the server keeps running from the old folder | Nothing to change. Never start `SPT.Server.exe` in the copy, and **keep the old folder**. |
| **B.** Server and headless client ran from **the same folder** until now, and both should run from the copy | From now on only start `SPT.Server.exe` in the copy. Check that your profile is at its latest state there before you play. If your server ran from a different folder than the headless client, this does not work: the profiles in the copy would be old. Use A then. |
| **C.** The copy goes to another PC, the server stays where it is | Follow the steps below. This is how my laptop runs. Never start `SPT.Server.exe` in the copy. |

Steps for C:

1. Prepare the other PC: it needs the original game (see section 1) and the .NET runtimes that SPT needs. The [SPT Installer](https://sp-mod.com/installer) shows what is missing.
2. Copy the whole new folder to the other PC, for example with a USB drive or over the network.
3. There, follow steps 1 to 8 in [section 3 of the mod's guide](../../src/GKken-RaidHostOptimizer/README.md#3-headless-client-and-spt-server-on-different-pcs): address of the server, `Force IP`, firewall, sleep mode. Skip the paragraph that starts with "First". If the headless client already has a profile on this server, skip steps 1 and 2 too, keep the `HeadlessConfig.json` you have and only change `BackendUrl`.
4. Do not run the old and the new headless client at the same time. They use the same profile.

## 4. Start and check

1. Start the headless client from the new folder as before, with `FikaHeadlessManager.exe`.
2. Host a raid on Factory with `Use Headless Host`. Walk around, open a container, shoot a bot.
3. If everything works, you can delete the old **headless** folder to save space. **Do not delete** a folder from which you still start `SPT.Server.exe`, or the folder you play from. The profiles are in `SPT_Runtime\user\profiles`; make a backup of that folder first. After an SPT or game update you need a full headless folder again to build a new copy.

## 5. If something does not work

| What you see | What to do |
|---|---|
| `python` is not recognized, or the Microsoft Store opens | Open a new black window and try `py` instead of `python` in both commands. If that does not work either, install Python again from python.org. |
| `No module named 'numpy'` or `'lz4'` | Repeat step 4 of section 2. |
| `No game found in …` | The first path must be the folder that contains `EscapeFromTarkov.exe`. |
| `… is not empty` | Choose a new folder or delete the old copy. |
| `Not enough free space` | The tool needs 25 GB while it is working. |
| `Stopped: …`, or the copy contains the file `UNFINISHED - delete this folder.txt` | The copy is not complete. Delete it and start again. |
| `kept in full size: …` | The tool did not trust its own result for this file and used the original. The copy works, it is just a little bigger. |
| The headless client stops after `Selected the PVE profile` | A known problem of the headless client, see [section 4 of the mod's guide](../../src/GKken-RaidHostOptimizer/README.md#4-if-something-does-not-work). |
| `invalid seek position` in the log | Comes from the silent sounds. Harmless in all test raids. |

Other problems: please [report them](https://github.com/GK-k3n/raid-host-optimizer/issues) with the text from the black window.

## 6. What becomes smaller

| Part | In the small copy |
|---|---|
| Textures | almost all only 4 × 4 pixels |
| Sounds | uncompressed and lightly compressed (ADPCM) sounds become silent; in the scene files one tiny sound replaces all |
| Meshes that only the graphics card needs | without triangles |
| Videos in the scene files | the shortest one of the file replaces all |
| Folders `Culling_Data`, `AudioBakeData`, `Grass`, `Intro`, `Ranks`, `Video`, `Acoustics` | left out |
| Built-in browser, DLSS and BSG launcher | left out |
| Asset bundles | compressed |

Collision, bots, animations, loot, doors and quests stay as they are. After writing, the tool reads every changed file again and compares it with the original. If something does not fit, it uses the original file and tells you.

## 7. Tested with

- **Game:** SPT 5.0.0 (game version 1.3.5.48982), Fika 3.0.0 and its headless client 2.0.0
- **Windows 11:** My ThinkPad L14 (Core i5-1135G7, 16 GB memory) runs from such a small copy, including real raids with one player. That copy came from an earlier version of this tool; more than 99.9 % of the game data files are identical to those from the current version.
- **Linux with Proton:** A copy from the current version hosted test raids without human players on Factory, Streets and Woods at 40 frames per second. The earlier copy loaded all 11 maps.
- **The build itself** has run on Linux so far. It uses nothing that only exists there. If it stops on Windows, please report it.

## 8. Good to know

- **Only for a headless client.** You cannot play with this copy: almost all pictures and most sounds are missing.
- After every game or SPT update, build the copy again from the updated full folder.
- The copy contains your mods and settings. Mods can be changed in the copy as usual.
- The mod [Raid Host Optimizer](../../src/GKken-RaidHostOptimizer/README.md) lowers the CPU load and memory use. It works with and without the small copy, and the small copy works with and without the mod.

MIT licence, see `LICENSE` in the main folder. Written with AI assistance (Claude).
