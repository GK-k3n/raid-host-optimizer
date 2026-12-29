using System;
using System.Collections.Generic;
using System.Diagnostics;
using BepInEx.Configuration;
using Comfort.Common;
using EFT;
using Fika.Core.Main.Utils;
using HarmonyLib;
using Il2CppInterop.Runtime;
using JsonType;
using UnityEngine;
using UnityEngine.Scripting;

namespace GKken.RaidHostOptimizer;

/// <summary>Leaves out data that only matters for picture and sound, and lets go of the last raid's data.</summary>
internal static class Memory
{
    private static bool _meshes, _acoustics, _release, _acousticsLogged;

    internal static void Setup(ConfigFile config)
    {
        bool collector = config.Bind("Memory", "KeepGarbageCollectorOn", true, "The headless client can leave the game's garbage collector switched off during a raid. This keeps it on, so memory grows more slowly.").Value;
        _meshes = config.Bind("Memory", "RemoveUnusedMeshFilters", true, "Removes mesh filters without a renderer before the loot is loaded. Colliders stay.").Value;
        _acoustics = config.Bind("Memory", "SkipRoomAcoustics", true, "Does not load the room acoustics (Meta XR) of the map.").Value;
        _release = config.Bind("Memory", "ReleaseAfterRaid", true, "Empties the loot list after the raid and runs the garbage collectors.").Value;

        var headless = AccessTools.TypeByName("Fika.Headless.FikaHeadlessPlugin");
        var game = AccessTools.TypeByName("Fika.Headless.Classes.GameMode.HeadlessGame");
        if (collector) Plugin.Patch(headless, "Tick", typeof(Memory), postfix: nameof(AfterHeadlessTick));
        if (_acoustics) Plugin.Patch(typeof(MetaXRAcousticMap), "Start", typeof(Memory), nameof(BeforeAcousticMap));
        if (_meshes) Plugin.Patch(game, "Init", typeof(Memory), nameof(BeforeGameInit));
        if (_release) _release = Plugin.Patch(game, "LoadLoot", typeof(Memory), nameof(BeforeLoadLoot));
    }

    private static void AfterHeadlessTick()
    {
        if (Singleton<GameWorld>.Instantiated && GarbageCollector.GCMode == GarbageCollector.Mode.Disabled) GarbageCollector.GCMode = GarbageCollector.Mode.Enabled;
    }

    // Only Start loads the acoustic map. Without it all handles stay 0, which is also their normal state before loading.
    private static bool BeforeAcousticMap()
    {
        if (!_acousticsLogged) { _acousticsLogged = true; Plugin.Logger.LogInfo("Room acoustics are not loaded"); }
        return false;
    }

    // These components, and everything below them, read or replace their mesh while the game is running
    private static readonly string[] KeepBelow =
    {
        "HighLightMesh", "MuzzleJet", "CustomItem", "AbsolutDecals.DecalProjector", "AbsolutDecals.DecalSystem", "EFT.Interactive.WindowBreaker", "Shard",
        "TracersLight", "TOD_Sky", "RainFallDrops", "SnowFlakes", "RoadSplineGenerator", "RoadSolidMarkGenerator", "RoadMarksGenerator",
        "BSG.Unity.Wires.WireGenerator", "BSG.Unity.Wires.WireSplineGenerator", "StencilShadow", "HairRenderer", "CollimatorSight", "EFT.CameraControl.OpticSight",
        "EFT.SynchronizableObjects.TripwireProceduralMesh", "RenderStackStructure.PrecipitationOcclusionStructure.PrecipitationObstacle",
        "RenderStackStructure.PrecipitationOcclusionStructure.PrecipitationObstacleGroup", "TMPro.TMP_Text", "TMPro.TMP_SubMesh", "EFT.AssetsManager.AssetPoolObject",
    };

    /// <summary>The headless client unloads unused assets itself right after this, which then frees the meshes.</summary>
    private static void BeforeGameInit()
    {
        if (!_meshes) return;
        try
        {
            var watch = Stopwatch.StartNew();
            var keep = new HashSet<int>();
            foreach (string name in KeepBelow)
            {
                var type = AccessTools.TypeByName(name);
                if (type == null) { Plugin.Logger.LogWarning($"Mesh filters: component {name} does not exist"); continue; }
                foreach (var found in Resources.FindObjectsOfTypeAll(Il2CppType.From(type)))
                {
                    var component = found?.TryCast<Component>();
                    if (component == null) continue;
                    foreach (var filter in component.GetComponentsInChildren<MeshFilter>(true)) keep.Add(filter.GetInstanceID());
                }
            }

            int removed = 0, kept = 0;
            var isMap = new Dictionary<ulong, bool>();
            foreach (var filter in Resources.FindObjectsOfTypeAll<MeshFilter>())
            {
                if (filter == null) continue;
                var holder = filter.gameObject;
                var scene = holder.scene;
                ulong id = scene.handle.GetRawData();
                if (!isMap.TryGetValue(id, out bool map)) isMap[id] = map = scene.IsValid() && scene.name != "DontDestroyOnLoad";
                if (!map || keep.Contains(filter.GetInstanceID()) || holder.GetComponent<Renderer>() != null) { kept++; continue; }
                UnityEngine.Object.DestroyImmediate(filter);
                removed++;
            }
            Plugin.Logger.LogInfo($"Mesh filters: {removed} removed, {kept} kept, {watch.ElapsedMilliseconds} ms");
        }
        catch (Exception e)
        {
            _meshes = false;
            Plugin.Logger.LogError($"Mesh filters stay: {e}");
        }
    }

    private static LocationSettings.Location _location;
    private static bool _hadRaid;
    private static float _next, _left = -1f;
    private static int _step;

    private static void BeforeLoadLoot(LocationSettings.Location location)
    {
        try
        {
            // The last raid was not released yet, for example after a transit
            if (_location != null && location != null && _location.Pointer != location.Pointer) _location.Loot = new LootData();
        }
        catch (Exception e) { Plugin.Logger.LogWarning($"Old loot list stays: {e.Message}"); }
        _location = location;
    }

    internal static void Tick()
    {
        if (!_release || Time.unscaledTime < _next) return;
        _next = Time.unscaledTime + 1f;
        try { ReleaseStep(); }
        catch (Exception e) { _release = false; Plugin.Logger.LogError($"Release after the raid switched off: {e}"); }
    }

    // Starts 15 s after the raid, when the headless client has finished its own work, and spreads the steps over several seconds.
    // The .NET collector runs first, because every .NET wrapper keeps its game object alive.
    private static void ReleaseStep()
    {
        if (Singleton<GameWorld>.Instantiated) { if (_location != null) _hadRaid = true; _left = -1f; _step = 0; return; }
        if (!_hadRaid || FikaBackendUtils.IsTransit) return;
        if (_left < 0f) _left = Time.unscaledTime;
        if (Time.unscaledTime - _left < 15f + _step * 4f) return;
        switch (_step++)
        {
            case 0:
                if (_location != null) _location.Loot = new LootData();
                _location = null;
                if (GarbageCollector.GCMode == GarbageCollector.Mode.Disabled) GarbageCollector.GCMode = GarbageCollector.Mode.Enabled;
                GC.Collect();
                break;
            case 2:
                Resources.UnloadUnusedAssets();
                break;
            case 1:
            case 3:
                Il2CppSystem.GC.Collect();
                GC.Collect();
                break;
            default:
                Il2CppSystem.GC.Collect();
                _hadRaid = false;
                Plugin.Logger.LogInfo("Data of the last raid released");
                break;
        }
    }
}
