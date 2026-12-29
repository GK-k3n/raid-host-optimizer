using System;
using System.Collections.Generic;
using BepInEx.Configuration;
using EFT;
using Il2CppInterop.Runtime;
using UnityEngine;

namespace GKken.RaidHostOptimizer;

/// <summary>
/// If one of Kolontay's guards leads the group, the guards search for their boss in every frame and log an error each time,
/// and a change of target can end in an exception. Both cost time on the host. After an error in here the game runs as usual.
/// </summary>
internal static class KolontayFixes
{
    private static float _searchSeconds;
    private static bool _broken;
    private static readonly Dictionary<IntPtr, long> _nextSearch = new();
    private static readonly Dictionary<(IntPtr Class, string Field), int> _offsets = new();

    internal static void Setup(ConfigFile config)
    {
        _searchSeconds = config.Bind("Fixes", "KolontayBossSearchSeconds", 10f, new ConfigDescription("Kolontay's guards without a boss search for him only this often. 0 = every frame, like the game.", new AcceptableValueRange<float>(0f, 60f))).Value;
        bool target = config.Bind("Fixes", "KolontayTargetFix", true, "Prevents an exception when Kolontay changes his target but is not registered as the boss of his group.").Value;
        if (_searchSeconds > 0f)
        {
            // KolontayAssaultProtectLayer derives from FollowerKolontayFightProtectLayer
            Plugin.Patch(typeof(FollowerKolontayFightProtectLayer), "ShallUseNow", typeof(KolontayFixes), nameof(BeforeSearch));
            Plugin.Patch(typeof(KolontayAssaultProtectLayer), "ShallUseNow", typeof(KolontayFixes), nameof(BeforeSearch));
        }
        if (target) Plugin.Patch(typeof(BossKolontayFightLayer), "OnGoalEnemyChanged", typeof(KolontayFixes), nameof(BeforeTargetChange), null, typeof(BotOwner));
    }

    // Without a boss the game always answers "no" here, so only the search itself is left out
    private static bool BeforeSearch(FollowerKolontayFightProtectLayer __instance, ref bool __result)
    {
        if (_broken) return true;
        try
        {
            var finder = ReadPointer(__instance.Pointer, "_boss");
            if (finder == IntPtr.Zero || HasBossLogic(finder)) return true;
            long now = Environment.TickCount64;
            if (_nextSearch.TryGetValue(finder, out long next) && now < next) { __result = false; return false; }
            if (_nextSearch.Count > 200) _nextSearch.Clear();
            _nextSearch[finder] = now + (long)(_searchSeconds * 1000f);
            return true;
        }
        catch (Exception e) { return SwitchOff(e); }
    }

    // Same as the original, only without writing to the missing boss logic
    private static bool BeforeTargetChange(BossKolontayFightLayer __instance, BotOwner __0)
    {
        if (_broken) return true;
        try
        {
            var finder = ReadPointer(__instance.Pointer, "_bossLogic");
            if (finder != IntPtr.Zero && HasBossLogic(finder)) return true;
            if (__0 == null || Time.time > __instance._canStopClose) __instance._doCloseAttack = false;
            return false;
        }
        catch (Exception e) { return SwitchOff(e); }
    }

    private static bool HasBossLogic(IntPtr finder) => ReadPointer(finder, "<BossLogic>k__BackingField") != IntPtr.Zero;

    private static bool SwitchOff(Exception e)
    {
        _broken = true;
        Plugin.Logger.LogError($"Kolontay fixes switched off: {e}");
        return true;
    }

    private static unsafe IntPtr ReadPointer(IntPtr instance, string field)
    {
        var type = IL2CPP.il2cpp_object_get_class(instance);
        if (!_offsets.TryGetValue((type, field), out int offset))
        {
            var info = IL2CPP.il2cpp_class_get_field_from_name(type, field);
            if (info == IntPtr.Zero) throw new MissingFieldException(field);
            offset = (int)IL2CPP.il2cpp_field_get_offset(info);
            if (offset < 16) throw new InvalidOperationException($"{field}: unexpected offset {offset}");
            _offsets[(type, field)] = offset;
        }
        return *(IntPtr*)(instance + offset);
    }
}
