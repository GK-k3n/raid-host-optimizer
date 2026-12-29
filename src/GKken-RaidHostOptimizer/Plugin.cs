using System;
using System.Reflection;
using BepInEx;
using BepInEx.Configuration;
using BepInEx.Logging;
using BepInEx.Unity.IL2CPP;
using Comfort.Common;
using EFT;
using HarmonyLib;
using UnityEngine;

namespace GKken.RaidHostOptimizer;

/// <summary>
/// For the PC that hosts raids as a headless client. Skips work that nobody can see or hear on a machine without picture and sound,
/// and runs a few expensive bot checks less often. On a normal game client the mod does nothing.
/// </summary>
[BepInPlugin(Id, "GKken-RaidHostOptimizer", "0.9.1")]
[BepInProcess("EscapeFromTarkov.exe")]
[BepInDependency("com.fika.headless", BepInDependency.DependencyFlags.SoftDependency)]
[BepInIncompatibility("com.gkken.fikaheadlesslite")] // the name of this mod up to 0.9.0, both together would patch everything twice
public sealed class Plugin : BasePlugin
{
    internal const string Id = "com.gkken.raidhostoptimizer";
    internal static ManualLogSource Logger;
    private static Harmony _harmony;
    private static int _patched, _wanted;

    public override void Load()
    {
        Logger = Log;
        if (AccessTools.TypeByName("Fika.Headless.FikaHeadlessPlugin") == null)
        {
            Logger.LogInfo("No headless client (Fika.Headless) found here, so there is nothing to do");
            return;
        }
        if (!Config.Bind("General", "Enabled", true, "Off = same behaviour as without this mod. All settings are read once at start.").Value)
        {
            Logger.LogInfo("Switched off in the config file");
            return;
        }
        _harmony = new Harmony(Id);
        Pacing.Setup(Config);
        BotChecks.Setup(Config);
        ColliderSync.Setup(Config);
        RaidUi.Setup(Config);
        Memory.Setup(Config);
        KolontayFixes.Setup(Config);
        DistantBots.Setup(Config);
        RaidStatus.Setup(Config);
        AddComponent<Ticker>();
        Logger.LogInfo($"Ready, {_patched} of {_wanted} patches applied");
    }

    /// <summary>Applies one patch. If the game method is missing, only this part stays off.</summary>
    internal static bool Patch(Type type, string method, Type owner, string prefix = null, string postfix = null, params Type[] arguments)
    {
        _wanted++;
        try
        {
            MethodBase target = (arguments.Length > 0 ? AccessTools.Method(type, method, arguments) : AccessTools.Method(type, method))
                ?? throw new MissingMethodException(type?.Name, method);
            _harmony.Patch(target, prefix == null ? null : new HarmonyMethod(owner, prefix), postfix == null ? null : new HarmonyMethod(owner, postfix));
            _patched++;
            return true;
        }
        catch (Exception e)
        {
            Logger.LogWarning($"{type?.Name}.{method} not patched: {e.Message}");
            return false;
        }
    }

    internal static bool RaidRunning
    {
        get
        {
            if (!Singleton<AbstractGame>.Instantiated) return false;
            var game = Singleton<AbstractGame>.Instance;
            return game != null && game.Status == GameStatus.Started;
        }
    }
}

/// <summary>Calls the parts once per frame. Each part catches its own errors and switches only itself off.</summary>
public sealed class Ticker : MonoBehaviour
{
    public Ticker(IntPtr pointer) : base(pointer) { }

    public void Update()
    {
        ColliderSync.Tick();
        DistantBots.Tick();
        Pacing.Tick();
        RaidUi.Tick();
        Memory.Tick();
        RaidStatus.Tick();
    }
}
