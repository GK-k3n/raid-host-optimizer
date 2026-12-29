using System;
using System.Collections.Generic;
using BepInEx.Configuration;
using EFT;
using UnityEngine;

namespace GKken.RaidHostOptimizer;

/// <summary>Runs two bot checks less often and stops a few effects that need a picture or sound.</summary>
internal static class BotChecks
{
    private static int _overlapEvery;
    private static float _hostilitySeconds;
    private static readonly Dictionary<IntPtr, float> _nextHostility = new();

    internal static void Setup(ConfigFile config)
    {
        _overlapEvery = config.Bind("Bots", "WeaponInWallEveryNthFrame", 4, new ConfigDescription("Bots check only every n-th frame whether their barrel is stuck in a wall. 1 = like the game.", new AcceptableValueRange<int>(1, 10))).Value;
        _hostilitySeconds = config.Bind("Bots", "HostilitySeconds", 0.5f, new ConfigDescription("How often each bot group checks who is an enemy. 0 = every frame, like the game.", new AcceptableValueRange<float>(0f, 2f))).Value;
        bool effects = config.Bind("Bots", "StopLeftoverEffects", true, "Stops ammo belts, tracer lights and room acoustics from being calculated every frame.").Value;

        if (_overlapEvery > 1) Plugin.Patch(typeof(Player.FirearmController), nameof(Player.FirearmController.WeaponOverlapping), typeof(BotChecks), nameof(BeforeOverlap));
        if (_hostilitySeconds > 0f) Plugin.Patch(typeof(BotGroupHostility), nameof(BotGroupHostility.UpdateHostilityStatusForAllPlayers), typeof(BotChecks), nameof(BeforeHostility));
        if (!effects) return;
        Plugin.Patch(typeof(MgBelt), "LateUpdate", typeof(BotChecks), nameof(StopComponent));
        Plugin.Patch(typeof(MetaXRAcousticGeometry), "LateUpdate", typeof(BotChecks), nameof(StopComponent));
        Plugin.Patch(typeof(TracersLight), "Update", typeof(BotChecks), nameof(StopComponent));
    }

    // Spread over the frames by player id, so that not all bots check in the same frame
    private static bool BeforeOverlap(Player.FirearmController __instance)
    {
        var player = __instance._player;
        return player == null || !player.IsAI || (Time.frameCount + player.PlayerId) % _overlapEvery == 0;
    }

    private static bool BeforeHostility(BotGroupHostility __instance)
    {
        float now = Time.time;
        var group = __instance.Pointer;
        if (_nextHostility.TryGetValue(group, out float next) && now < next && next - now <= _hostilitySeconds) return false;
        if (_nextHostility.Count > 500) _nextHostility.Clear();
        _nextHostility[group] = now + _hostilitySeconds;
        return true;
    }

    private static bool StopComponent(MonoBehaviour __instance)
    {
        __instance.enabled = false;
        return false;
    }
}
