using System;
using BepInEx.Configuration;
using Comfort.Common;
using EFT;
using UnityEngine;

namespace GKken.RaidHostOptimizer;

/// <summary>One log line per minute, so that you can see whether the PC keeps up.</summary>
internal static class RaidStatus
{
    private static bool _on;
    private static int _frames, _minute;
    private static float _start = -1f, _slowest;

    internal static void Setup(ConfigFile config) =>
        _on = config.Bind("General", "LogStatus", true, "Writes one line per minute to the log during the raid: living bots, frames per second and the slowest frame.").Value;

    internal static void Tick()
    {
        if (!_on) return;
        try
        {
            float now = Time.realtimeSinceStartup;
            if (!Plugin.RaidRunning) { _start = -1f; return; }
            if (_start < 0f) { _minute = 0; Reset(now); return; }
            _frames++;
            _slowest = Math.Max(_slowest, Time.unscaledDeltaTime);
            float seconds = now - _start;
            if (seconds < 60f) return;

            int bots = 0;
            foreach (var player in Singleton<GameWorld>.Instance.AllAlivePlayersList) if (player != null && player.IsAI) bots++;
            Plugin.Logger.LogInfo(FormattableString.Invariant($"Raid minute {++_minute}: {bots} bots, {_frames / seconds:F1} frames per second, slowest frame {_slowest * 1000f:F0} ms{DistantBots.Status()}"));
            Reset(now);
        }
        catch (Exception e) { _on = false; Plugin.Logger.LogWarning($"Status lines switched off: {e.Message}"); }
    }

    private static void Reset(float now) { _start = now; _frames = 0; _slowest = 0f; }
}
