using System;
using BepInEx.Configuration;
using Comfort.Common;
using Diz.Jobs;
using EFT;
using Fika.Core.Networking;
using HarmonyLib;
using UnityEngine;

namespace GKken.RaidHostOptimizer;

/// <summary>Frame rate while loading and in the raid, and how often the network thread sends.</summary>
internal static class Pacing
{
    private static int _raidRate, _loadingRate, _networkMs, _current;
    private static System.Reflection.PropertyInfo _ownRate;
    private static bool _networkDone, _broken;
    private static float _next;

    internal static void Setup(ConfigFile config)
    {
        _raidRate = config.Bind("Pacing", "RaidFrameRate", 40, new ConfigDescription("Frames per second while the raid is running. 0 = keep the 'Update Rate' of the headless client. A host needs more than 30 at all times, so leave some reserve.", new AcceptableValueRange<int>(0, 120))).Value;
        _loadingRate = config.Bind("Pacing", "LoadingFrameRate", 120, new ConfigDescription("Frames per second while the map is loading. Higher values load faster. 0 = keep the setting of the headless client.", new AcceptableValueRange<int>(0, 240))).Value;
        _networkMs = config.Bind("Pacing", "NetworkThreadMs", 15, new ConfigDescription("Pause of the network thread between two rounds of sending. 0 = keep the original value.", new AcceptableValueRange<int>(0, 50))).Value;
        _ownRate = AccessTools.Property(AccessTools.TypeByName("Fika.Headless.FikaHeadlessPlugin"), "UpdateRate");
    }

    internal static void Tick()
    {
        if (_broken || Time.unscaledTime < _next) return;
        _next = Time.unscaledTime + 2f;
        try { Apply(); }
        catch (Exception e) { _broken = true; Plugin.Logger.LogError($"Pacing switched off: {e}"); }
    }

    private static void Apply()
    {
        // Outside of raids the headless client runs at its own very low rate, which is fine
        if (!Singleton<GameWorld>.Instantiated) { _current = 0; _networkDone = false; return; }

        bool raid = Plugin.RaidRunning;
        int rate = raid ? _raidRate : _loadingRate;
        // RaidFrameRate = 0: the headless client sets its own rate only before loading, so the loading rate has to be undone here
        if (raid && rate == 0 && _loadingRate > 0) rate = (_ownRate?.GetValue(null) as ConfigEntry<int>)?.Value ?? 0;
        // The headless client sets its own rate when a raid starts, so compare with the real value too
        if (rate > 0 && (rate != _current || Application.targetFrameRate != rate))
        {
            _current = rate;
            QualitySettings.vSyncCount = 0;
            Application.targetFrameRate = rate;
            if (Singleton<JobScheduler>.Instantiated) Singleton<JobScheduler>.Instance.SetTargetFrameRate(rate);
            Plugin.Logger.LogInfo($"Frame rate {rate} ({(raid ? "raid" : "loading")})");
        }

        if (_networkDone || _networkMs <= 0 || !Singleton<FikaServer>.Instantiated) return;
        var server = Singleton<FikaServer>.Instance?.NetServer;
        if (server == null) return;
        Plugin.Logger.LogInfo($"Network thread pause {server.UpdateTime} -> {_networkMs} ms");
        server.UpdateTime = _networkMs;
        _networkDone = true;
    }
}
