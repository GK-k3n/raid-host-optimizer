# Raid Host Optimizer

Lets a weaker PC host your co-op raids.

**Requires:** SPT 5.0.0 or 5.0.1, and Fika 3.0.0 with its headless client 2.0.0. The mod is compatible with these versions, but it is an independent add-on, not made by the Fika team.

The files and folders of this mod are called `GKken-RaidHostOptimizer`. Up to version 0.9.0 the mod had a different name, see "Update" in section 9.

The mod is for a headless client. That is a second copy of the game without a picture. It hosts the raid and calculates the bots, so your gaming PC has less to do. Normally it needs a strong PC and the full game. This project makes it lighter in two independent ways:

| Part | What you gain | Needed? |
|---|---|---|
| **This mod** | far less CPU load, about 1 GB less memory on my laptop | yes |
| **[Small game copy](https://github.com/GK-k3n/raid-host-optimizer/tree/main/tools/small-game-copy)**, a tool | about 16 GB instead of 85 GB of disk space | optional |

**Result on an office laptop** (ThinkPad L14, Core i5-1135G7, 16 GB memory, Windows 11), test raids without human players on Streets with 40 to 45 bots: a steady 40 frames per second with 71-74 % load on the main thread. Without the mod the main thread is at 96-98 %, its limit.

**Contents:** 1. What you need · 2. Setup step by step · 3. Headless client and SPT server on different PCs · 4. If something does not work · 5. Settings · 6. What the mod does · 7. Tested hardware and measurements · 8. Known limits · 9. Update, uninstall, privacy, source code

## 1. What you need

- SPT 5.0.0 or 5.0.1
- Fika 3.0.0 with its headless client 2.0.0. They are not included here.
- For the headless client: a PC with 4 cores and 16 GB of memory, like the laptop above. Slower processors may be too slow, see "Known limits".
- An SSD. The full game folder needs about 85 GB, the small game copy about 16 GB.
- **The original game.** The guide for the headless client requires that the game is installed with its official launcher on the PC that runs the headless client, to make sure that you own it. This project does not change that, so plan the space for it too. The guide recommends about 120 GB of free space for the first setup; afterwards you can delete part of the original game again.
- A network cable. Wi-Fi is not recommended.

The mod goes **only on the headless client**. Players do not install it, and the SPT server does not need it either.

## 2. Setup step by step

**Step 1: Get a normal headless client running first.** Follow the official guide of the Fika team: [Headless Client](https://wiki.project-fika.com/advanced-features/headless-client). Choose "Headless Client on a Separate PC" there; server and headless client then run together on the second PC. Play one short raid with it (Factory is enough). This mod does not set up the headless client for you, and problems are much easier to find in this order.

**Step 2: Install the mod.**

1. Close the headless client.
2. Download `GKken-RaidHostOptimizer-0.9.1.zip` and open it.
3. Copy the `BepInEx` folder from the archive into the folder of the **headless client**, the one that contains `EscapeFromTarkov.exe`.
4. Check that this file exists: `BepInEx\plugins\GKken-RaidHostOptimizer\GKken-RaidHostOptimizer.dll`

**Step 3: Remove what the headless client does not need.** In `BepInEx\plugins` keep `Fika`, `sptushonka`, `GKken-RaidHostOptimizer` and only those mods that the official guide allows on a headless client. Every extra mod costs time.

**Step 4: Start and check.** Start the headless client as usual with `FikaHeadlessManager.exe`. Then open `BepInEx\LogOutput.log` in the headless folder and look for this line:

    Ready, 14 of 14 patches applied

With `DistantBots` switched on it says 15 of 15. What matters is that both numbers are the same.

**Step 5: Play a raid.** In the game choose `Host Raid`, tick `Use Headless Host` and start. During the raid the log gets one line per minute:

    Raid minute 1: 15 bots, 39.9 frames per second, slowest frame 87 ms

If the value stays close to 40, your PC keeps up. A host needs more than 30.

**Step 6 (optional): Save disk space.** When everything works, build the [small game copy](https://github.com/GK-k3n/raid-host-optimizer/tree/main/tools/small-game-copy) from your headless folder. The guide there explains each step, also how to move it to another PC.

## 3. Headless client and SPT server on different PCs

The official guide puts both on the same PC. That is the simplest way, and then you can skip this section. My laptop runs only the headless client, with the server on another PC. In the examples the server PC has the address `192.168.1.10` and the headless PC `192.168.1.20`. You see your own address with the command `ipconfig` in a black window (press the Windows key, type `cmd`, press Enter).

**First**, on a new installation, finish section 2 with server and headless client on the headless PC. Use that only for testing: progress made there stays there and is not moved to the server PC. Then close both.

**On the server PC** (SPT and Fika are installed there and work):

1. Open `SPT_Runtime\user\mods\fika-server\assets\configs\fika.jsonc` and set `amount` under `headless`, `profiles` to `1`.
2. Restart `SPT.Server.exe`. It now creates a headless profile and a folder with a long ID as its name in `SPT_Runtime\user\mods\fika-server\assets\scripts`. It contains the file `HeadlessConfig.json`.
3. Allow incoming TCP port 6969 in the firewall. Open a black window as administrator (right-click, "Run as administrator") and enter:

       netsh advfirewall firewall add rule name="SPT server" dir=in action=allow protocol=TCP localport=6969

**On the headless PC:**

4. Copy that `HeadlessConfig.json` into the headless folder, next to `EscapeFromTarkov.exe`, and replace the old one. Open it and set `BackendUrl` to the address of the server PC, for example `https://192.168.1.10:6969`. Leave `ProfileId` as it is.
5. Open `BepInEx\config\com.fika.core.cfg` and set `Force IP` to the address of the **headless PC**, for example `Force IP = 192.168.1.20`. The players' games connect to this address during the raid. This value is right for players in your home network; for players from outside see below.
6. Allow incoming UDP port 25565 in the firewall, also in a black window as administrator:

       netsh advfirewall firewall add rule name="Headless client" dir=in action=allow protocol=UDP localport=25565

7. Switch off sleep mode, on a laptop at least while it is plugged in.
8. Start the server on the server PC first, then `FikaHeadlessManager.exe` on the headless PC. Do **not** start `SPT.Server.exe` on the headless PC any more.

Give both PCs a fixed address in your router, otherwise the settings stop working when the address changes.

**Players from outside your home network** need one of these two:

| Way | Ports or program | `Force IP` on the headless PC |
|---|---|---|
| [VPN](https://wiki.project-fika.com/hosting-a-fika-server/host-using-a-vpn) | the same VPN on both PCs and on every player's PC | the headless PC's address in the VPN. The guide recommends the same address in `Force Bind IP`. |
| [Port forwarding](https://wiki.project-fika.com/hosting-a-fika-server/host-using-port-forwarding) | in the router: UDP 25565 to the headless PC, TCP 6969 to the server PC | leave it empty, then your public address is found automatically |

I use a VPN. I have not tested port forwarding with this setup.

## 4. If something does not work

| What you see | What to do |
|---|---|
| No line with `GKken-RaidHostOptimizer` in the log | The folder is in the wrong place. Repeat step 2. |
| The log says `No headless client (Fika.Headless) found here` | The mod is on a normal game client. It does nothing there and can be deleted. |
| The two numbers in `Ready, … patches applied` differ | Fika or SPT has a different version. The mod still works in part; please report it with the log. |
| The headless client stops after `Selected the PVE profile` and never becomes available | A [known problem](https://github.com/project-fika/Fika-Headless/issues/93) of the headless client 2.0.0 on a new installation, not caused by this mod. Close the headless client, open `SPT_Runtime\user\sptRegistry\registry.json` in the headless folder and add `"seasons_intro_shown":1`, so that it reads for example `{"seasons_intro_shown":1}`. If there are other entries, separate them with a comma. |
| `Use Headless Host` is greyed out | The headless client is not ready yet or cannot reach the server. Wait until it has loaded, then check `BackendUrl`. |
| Players cannot join the raid | Check `Force IP` and UDP port 25565, see section 3. Also look in the Windows firewall under "Inbound Rules": if there are entries for `EscapeFromTarkov.exe` that block, delete them. Windows creates them when you click "Cancel" in its question at the first start, and they win over every permission. |
| Bots move in jumps, although the log shows about 40 frames per second | Usually the connection between player and headless PC. Use a cable and test in your home network. |
| Less than 35 frames per second for long | Remove other mods, use fewer bots, or try `DistantBots` (section 5). |
| Memory runs short | Let the headless client restart after each raid: `restartAfterAmountOfRaids` to `1` in `fika.jsonc`. |
| Errors about shaders, video or `PlayerPrefs` at the start | The headless client writes them without this mod too. Ignore them. |

To find out whether this mod is the cause, set `Enabled = false` in its settings file and test again. Please report problems with this mod [here](https://github.com/GK-k3n/raid-host-optimizer/issues) and not to the Fika team. Their guide advises against performance mods on a headless client in general, so always test without this mod before you ask them for help.

## 5. Settings

The file `BepInEx/config/com.gkken.raidhostoptimizer.cfg` is created on the first start. Changes apply after a restart of the headless client.

| Section | Key | Default | Meaning |
|---|---|---|---|
| General | Enabled | true | `false` = same behaviour as without this mod |
| General | LogStatus | true | one log line per minute during the raid |
| Pacing | RaidFrameRate | 40 | frames per second in the raid, 0 = keep the headless client's own `Update Rate` |
| Pacing | LoadingFrameRate | 120 | frames per second while loading, 0 = keep the original value |
| Pacing | NetworkThreadMs | 15 | pause of the network thread, 0 = keep the original value |
| Bots | FewerColliderSyncs | true | the biggest saving |
| Bots | StopMuzzleEffects | true | no light, smoke and flames at the muzzle |
| Bots | StopLeftoverEffects | true | no ammo belts, tracer lights and room acoustics |
| Bots | WeaponInWallEveryNthFrame | 4 | 1 = like the game |
| Bots | HostilitySeconds | 0.5 | 0 = every frame, like the game |
| DistantBots | Enabled | false | simplify bots far away from every human |
| DistantBots | FromMeters | 150 | distance from which a bot counts as distant |
| DistantBots | BackBelowMeters | 120 | below this it is calculated fully again |
| Interface | StopInterfaceInRaid | true | no menus and mouse picking during the raid |
| Memory | KeepGarbageCollectorOn | true | memory grows more slowly |
| Memory | RemoveUnusedMeshFilters | true | removes mesh data that only the graphics card would need |
| Memory | SkipRoomAcoustics | true | does not load the map's echo data |
| Memory | ReleaseAfterRaid | true | frees the data of the last raid |
| Fixes | KolontayBossSearchSeconds | 10 | 0 = every frame, like the game |
| Fixes | KolontayTargetFix | true | prevents an exception when Kolontay changes his target |

## 6. What the mod does

A headless client still calculates many things that only matter for picture and sound. This mod leaves them out, and runs a few expensive bot checks less often:

- **Fewer collider syncs.** While a character moves, Unity hands all moved colliders to the physics engine again before every single ray query. The mod pauses that during the character's own update. This is the biggest saving.
- **Bot checks.** "Is my barrel stuck in a wall?" runs every 4th frame, and "who is an enemy?" twice per second, instead of every frame.
- **Picture and sound leftovers.** Muzzle effects, ammo belts, tracer lights, room acoustics, menus and mouse picking are stopped during the raid.
- **Memory.** Removes mesh filters that no renderer uses (colliders stay), keeps the garbage collector on and releases the last raid's data.
- **Frame rate.** 40 frames per second in the raid instead of the default of 60, and up to 120 while loading. The network thread checks for new data every 15 instead of 50 milliseconds.
- **Kolontay.** His guards can search for a missing boss in every frame. Now they do it every 10 seconds.
- **Distant bots (optional, off by default).** Bots more than 150 m away from every human keep walking, thinking and shooting, but their skeleton is not calculated every frame. Bots in a fight are always calculated fully.

Nearly every part can be switched off on its own. The larger parts also switch themselves off if they run into an error.

## 7. Tested hardware and measurements

### Hardware

**Lenovo ThinkPad L14 Gen 2** (office laptop), headless client only, the SPT server ran on another PC:

| Part | |
|---|---|
| CPU | Intel Core i5-1135G7, 4 cores / 8 threads, 2.4 GHz base, up to 4.2 GHz |
| Memory | 16 GB DDR4 (2 × 8 GB, running at 2667 MHz) |
| Graphics | Intel Iris Xe, not used by the headless client |
| Drive | 256 GB NVMe SSD (Toshiba KXG6) |
| Network | 1 Gbit/s by cable |
| System | Windows 11 Pro 24H2, power plan "Balanced" |
| Used for | test raids and real raids with one player, from the small game copy |

**Desktop PC** for comparison: AMD Ryzen 7 7800X3D, 61 GB memory, CachyOS Linux with Proton.

### Results

Test raids without human players, a fixed number of bots, no bosses except the BTR gunner, two times 30 seconds (L14) or 25 seconds (desktop) per raid. "Main thread" is the share of one CPU core used by the game's main thread. It is what limits a headless client: at 100 % the frame rate drops.

**ThinkPad L14, Streets, 40 to 45 bots** (one raid each, two with the mod)

| | Frames per second | Main thread | All cores together | Memory |
|---|---|---|---|---|
| Without mod, default (60) | 40-41 (does not reach 60) | 98 % | 3.1-3.2 cores | 9.1-9.2 GB |
| Without mod, `Update Rate` 40 | 38 | 96 % | 3.0-3.1 cores | 9.2 GB |
| **With mod** | 40 | 71-74 % | 2.2-2.6 cores | 8.1-8.2 GB |
| With mod and `DistantBots` | 40 | 62-64 % | 1.9-2.2 cores | 8.2-8.3 GB |

Other maps on the L14 with the mod: Customs with 30 bots ran at 40 frames per second with 57 % main thread load and 6.8 GB of memory. Factory with 15 to 19 bots ran at 39-40 frames per second with 37-38 % and 4.3-4.4 GB. One raid each.

**Desktop PC, Streets, 40 to 45 bots** (two raids each, one with `DistantBots`)

| | Frames per second | Main thread | All cores together | Memory |
|---|---|---|---|---|
| Without mod, default (60) | 58-60 | 92-96 % | 2.9-3.0 cores | 9.3-9.5 GB |
| Without mod, `Update Rate` 40 | 40 | 64-67 % | 2.0-2.1 cores | 9.3-9.7 GB |
| **With mod** | 40 | 35-41 % | 1.0-1.1 cores | 8.6-8.9 GB |
| With mod and `DistantBots` | 40 | 27-31 % | 0.7-0.8 cores | 8.8 GB |

Part of the difference to the default comes simply from 40 instead of 60 frames per second. The rows with `Update Rate` 40 show what the rest of the mod saves at the same frame rate.

Memory was read a few minutes after the raid had started. It grows during a raid, so plan for 16 GB in the PC.

The tables were measured on SPT 5.0.0 with version 0.9.0. Version 0.9.1 works the same; only names and texts have changed. On both SPT 5.0.0 and 5.0.1 the mod also ran two raids in a row without a restart (Factory, then Streets), on the desktop PC with a small game copy. On Streets the mod caused no new errors in the log compared with the raids without it. For the other maps there was no such comparison.

The tables come from the full game. With the small game copy the main thread needed about the same on the L14 and less on the desktop PC (with the mod 29-32 % instead of 35-41 %).

## 8. Known limits

- **Real raids with this exact version are still to come.** The numbers above are from raids without human players. An earlier private version with the same core, including `DistantBots`, ran several real raids with one player on the L14 with the small game copy, among them 31 minutes of Streets with up to 31 bots at once: about 40 frames per second, main thread 54 % on average in the first 8 minutes.
- Not tested: two or more human players, other mods on the headless client, headless clients in Docker.
- `DistantBots` was measured with an imaginary player who walks along with one bot. In one real raid, the first one or two shots at a very distant bot may not have registered. The cause is not known, so the option is off by default.
- 40 instead of 60 frames per second means that the host sends bot positions a little less often. If your PC has enough headroom, set `RaidFrameRate` to 60 or to 0.
- An older server CPU can still be too slow: on a virtual machine with a Xeon E5-2673 v4, the earlier version with `DistantBots` only reached 28-36 frames per second on Streets with 43 to 45 bots.

## 9. Update, uninstall, privacy, source code

**Update from 0.9.0 (old name):** close the headless client and delete the old folder `BepInEx\plugins\GKken-FikaHeadlessLite`. As long as it is there, the new version does not start. To keep your settings, now rename `com.gkken.fikaheadlesslite.cfg` in `BepInEx\config` to `com.gkken.raidhostoptimizer.cfg`, before you start the headless client again. Then install this version as in section 2.

**Later updates:** close the headless client and replace the folder `BepInEx\plugins\GKken-RaidHostOptimizer`. Your settings stay. After an SPT or Fika update, check here first whether the mod supports the new version.

**Uninstall:** close the headless client, then delete the folder `BepInEx\plugins\GKken-RaidHostOptimizer` and the file `BepInEx\config\com.gkken.raidhostoptimizer.cfg`. The mod does not change profiles.

**Privacy:** no network access of its own and no data collection. The only file of its own is the config file above; its log lines go to the normal BepInEx log.

**Building from source:** you need the .NET 10 SDK and an SPT install with Fika that has been started once, so that `BepInEx/interop` exists. In the source folder run:

    dotnet build -c Release -p:SPT="C:\SPT"

`SPT` is the path to the folder that contains `BepInEx`. The result is `bin/Release/net10.0/GKken-RaidHostOptimizer.dll`. No files of the game or of Fika are copied.

**Licence and credits:** MIT, see `LICENSE`. The code was written with AI assistance (Claude) and contains no code from Fika or the game. The mod needs the headless client made by the Fika team, thanks to them for their work. This is an independent project, not affiliated with Project Fika, the SPT team or Battlestate Games.
