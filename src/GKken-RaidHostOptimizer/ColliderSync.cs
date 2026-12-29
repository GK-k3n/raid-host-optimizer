using System;
using System.Collections.Generic;
using BepInEx.Configuration;
using EFT;
using UnityEngine;

namespace GKken.RaidHostOptimizer;

/// <summary>
/// The biggest saving. With Physics.autoSyncTransforms, Unity hands all moved colliders to the physics engine before every
/// single ray or sphere query. While bots move, that happens several times per bot and frame. This part switches it off
/// only while a character runs its LateUpdate and its head-in-wall check. Everywhere else it stays as in the game.
/// </summary>
internal static class ColliderSync
{
    private static bool _wanted, _muzzles, _active, _tested, _raid;
    private static int _depth, _muzzleSearches;
    private static float _next;
    private static readonly List<MuzzleSystem> _stopped = new();

    internal static void Setup(ConfigFile config)
    {
        _wanted = config.Bind("Bots", "FewerColliderSyncs", true, "Moved colliders are not handed to the physics engine again and again while a bot moves. This is the biggest saving.").Value;
        _muzzles = config.Bind("Bots", "StopMuzzleEffects", true, "Stops light, smoke and flames at the muzzle from being calculated.").Value;
        if (!_wanted) return;
        _wanted = Plugin.Patch(typeof(Player), nameof(Player.LateUpdate), typeof(ColliderSync), nameof(BeforeBot), nameof(After));
        Plugin.Patch(typeof(ColliderExtrusion), nameof(ColliderExtrusion.CalculateThroughMotion), typeof(ColliderSync), nameof(BeforeHead), nameof(After));
    }

    // LateUpdate is never nested in another pause. If one is still open here, the game method before it ended with an error.
    private static void BeforeBot(ref bool __state)
    {
        __state = false;
        if (!_active) return;
        try { _depth = 0; __state = Pause(); }
        catch (Exception e) { SwitchOff(e); }
    }

    private static void BeforeHead(ref bool __state)
    {
        __state = false;
        if (!_active) return;
        try { __state = Pause(); }
        catch (Exception e) { SwitchOff(e); }
    }

    private static void After(bool __state)
    {
        if (!__state) return;
        try { if (_depth > 0 && --_depth == 0) Physics.autoSyncTransforms = true; }
        catch (Exception e) { SwitchOff(e); }
    }

    private static bool Pause()
    {
        if (_depth++ == 0) Physics.autoSyncTransforms = false;
        return true;
    }

    private static void SwitchOff(Exception e)
    {
        _wanted = _active = false;
        _depth = 0;
        try { Physics.autoSyncTransforms = true; } catch { /* nothing more can be done here */ }
        Plugin.Logger.LogError($"Collider syncs are back to the game's behaviour: {e}");
    }

    internal static void Tick()
    {
        try
        {
            // Left open by an error inside the game: close it before the next frame
            if (_active && _depth != 0) { _depth = 0; Physics.autoSyncTransforms = true; }
            if (Time.unscaledTime < _next) return;
            _next = Time.unscaledTime + 2f;
            bool raid = Plugin.RaidRunning;
            if (raid != _raid) { _raid = raid; _muzzleSearches = 0; }
            SetActive(raid && _wanted);
        }
        catch (Exception e) { SwitchOff(e); }

        try { if (_raid && _muzzles) StopMuzzles(); else RestoreMuzzles(); }
        catch (Exception e) { _muzzles = false; Plugin.Logger.LogError($"Muzzle effects stay on: {e}"); }
    }

    private static void SetActive(bool on)
    {
        if (on == _active) return;
        if (on && !_tested)
        {
            _tested = true;
            if (!Physics.autoSyncTransforms)
            {
                _wanted = false;
                Plugin.Logger.LogInfo("Automatic collider syncs are already off, nothing to do");
                return;
            }
            Physics.autoSyncTransforms = false;
            bool works = !Physics.autoSyncTransforms;
            Physics.autoSyncTransforms = true;
            if (!works || !Physics.autoSyncTransforms)
            {
                _wanted = false;
                Plugin.Logger.LogWarning("Automatic collider syncs cannot be switched, left as in the game");
                return;
            }
        }
        _depth = 0;
        _active = on;
        Physics.SyncTransforms();
        Physics.autoSyncTransforms = true;
        Plugin.Logger.LogInfo($"Fewer collider syncs: {(on ? "on" : "off")}");
    }

    private static void StopMuzzles()
    {
        if (_stopped.Count > 0 || _muzzleSearches >= 5) return;
        _muzzleSearches++;
        foreach (var system in Resources.FindObjectsOfTypeAll<MuzzleSystem>())
            if (system != null && system.enabled) { system.enabled = false; _stopped.Add(system); }
    }

    private static void RestoreMuzzles()
    {
        if (_stopped.Count == 0) return;
        foreach (var system in _stopped) if (system != null) system.enabled = true;
        _stopped.Clear();
    }
}
