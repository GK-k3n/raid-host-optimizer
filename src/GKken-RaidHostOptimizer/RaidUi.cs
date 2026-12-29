using System;
using System.Collections.Generic;
using BepInEx.Configuration;
using UnityEngine;
using UnityEngine.EventSystems;

namespace GKken.RaidHostOptimizer;

/// <summary>Menus, mouse picking and input are not calculated during the raid and come back afterwards.</summary>
internal static class RaidUi
{
    private const float DelaySeconds = 10f; // so that nothing is missing while the raid starts
    private static bool _wanted, _off;
    private static float _next, _since = -1f;
    private static readonly List<Canvas> _canvases = new();
    private static readonly List<(Camera Camera, int Mask)> _cameras = new();
    private static readonly List<BaseInputModule> _inputs = new();

    internal static void Setup(ConfigFile config) =>
        _wanted = config.Bind("Interface", "StopInterfaceInRaid", true, "Menus, mouse picking and input are not calculated during the raid. They come back after the raid.").Value;

    internal static void Tick()
    {
        if (Time.unscaledTime < _next) return;
        _next = Time.unscaledTime + 2f;
        try
        {
            if (!Plugin.RaidRunning) { _since = -1f; if (_off) Restore(); return; }
            if (_since < 0f) _since = Time.unscaledTime;
            if (!_wanted) { if (_off) Restore(); return; }
            if (!_off && Time.unscaledTime - _since >= DelaySeconds) Stop();
        }
        catch (Exception e)
        {
            if (_wanted) Plugin.Logger.LogError($"Interface part switched off: {e}");
            _wanted = false;
        }
    }

    private static void Stop()
    {
        _off = true;
        foreach (var canvas in Resources.FindObjectsOfTypeAll<Canvas>())
            if (canvas != null && canvas.enabled && canvas.gameObject.scene.IsValid()) { canvas.enabled = false; _canvases.Add(canvas); }
        foreach (var camera in Camera.allCameras)
            if (camera != null) { _cameras.Add((camera, camera.eventMask)); camera.eventMask = 0; }
        foreach (var input in Resources.FindObjectsOfTypeAll<BaseInputModule>())
            if (input != null && input.enabled && input.gameObject.scene.IsValid()) { input.enabled = false; _inputs.Add(input); }
        Plugin.Logger.LogInfo($"Interface stopped: {_canvases.Count} canvases, {_cameras.Count} cameras, {_inputs.Count} input modules");
    }

    private static void Restore()
    {
        foreach (var canvas in _canvases) if (canvas != null) canvas.enabled = true;
        foreach (var (camera, mask) in _cameras) if (camera != null) camera.eventMask = mask;
        foreach (var input in _inputs) if (input != null) input.enabled = true;
        _canvases.Clear();
        _cameras.Clear();
        _inputs.Clear();
        _off = false; // last, so that a failed attempt is repeated
        Plugin.Logger.LogInfo("Interface restored");
    }
}
