using System;
using System.Collections.Generic;
using System.Runtime.CompilerServices;
using BepInEx.Configuration;
using Comfort.Common;
using EFT;
using Fika.Core.Main.Components;
using Fika.Core.Main.Players;
using UnityEngine;

namespace GKken.RaidHostOptimizer;

/// <summary>
/// Optional, off by default. Bots far away from every human keep walking, thinking, seeing and shooting, but their skeleton
/// and weapon pose are no longer calculated every frame. Player.VisualPass is skipped except for MouseLook.
/// If this part fails, the game repairs everything itself: every VisualPass sets the animators back to AlwaysAnimate.
/// </summary>
internal static class DistantBots
{
    private const float CheckSeconds = 0.25f, FightSeconds = 5f, SeenSeconds = 8f, RefreshSeconds = 5f;

    private sealed class Bot
    {
        public FikaPlayer Player;
        public IntPtr Pointer, Hands;
        public string Profile;
        public int Id;
        public bool IsBtr, Far, Skip, Frozen, Prone, Sprinting, Aiming, Moving, HasPosition;
        public float NextCheck, NextRefresh, CalculateUntil, NearUntil, Pose, Tilt;
        public Vector3 Position;
    }

    private static readonly Dictionary<IntPtr, Bot> _bots = new();
    private static readonly Dictionary<string, Bot> _byProfile = new();
    private static readonly HashSet<IntPtr> _frozen = new(); // the only thing the patch itself looks at
    private static readonly HashSet<IntPtr> _alive = new();
    private static readonly List<IntPtr> _gone = new();
    private static readonly List<Vector3> _humans = new();
    private static bool _on;
    private static float _far2, _near2, _nextList, _nextHumans;
    private static IntPtr _world;
    private static long _calls, _skipped;

    internal static void Setup(ConfigFile config)
    {
        bool wanted = config.Bind("DistantBots", "Enabled", false, "Bots far away from every human: skeleton and weapon pose are not calculated every frame. Saves a lot, but intervenes more deeply. Try it if your PC does not keep up.").Value;
        float far = config.Bind("DistantBots", "FromMeters", 150f, new ConfigDescription("From this distance to the nearest human on, a bot counts as distant.", new AcceptableValueRange<float>(50f, 2000f))).Value;
        float near = config.Bind("DistantBots", "BackBelowMeters", 120f, new ConfigDescription("Below this distance it is calculated fully again. At most FromMeters.", new AcceptableValueRange<float>(30f, 2000f))).Value;
        if (!wanted) return;
        near = Math.Min(near, far);
        _far2 = far * far;
        _near2 = near * near;
        _on = Plugin.Patch(typeof(Player), nameof(Player.VisualPass), typeof(DistantBots), nameof(BeforeVisualPass));
        if (_on) Plugin.Logger.LogInfo($"Distant bots: from {far} m, back below {near} m");
    }

    private static bool BeforeVisualPass(Player __instance)
    {
        if (!_on) return true;
        try
        {
            _calls++;
            if (!_frozen.Contains(__instance.Pointer)) return true;
            _skipped++;
            // The weapon is not a child of the player. MouseLook moves it along in every frame; without it, the bot
            // would see and shoot from its old position.
            if (!__instance.CustomAnimationsAreProcessing) __instance.MouseLook(false);
            return false;
        }
        catch (Exception e) { SwitchOff(e); return true; }
    }

    private static void SwitchOff(Exception e)
    {
        _on = false;
        _frozen.Clear();
        Plugin.Logger.LogError($"Distant bots switched off: {e}");
    }

    internal static void Tick()
    {
        if (!_on) return;
        try { Step(); }
        catch (Exception e) { ThawAll(); SwitchOff(e); }
    }

    internal static string Status()
    {
        if (!_on || _calls == 0) return "";
        int distant = 0;
        foreach (var bot in _bots.Values) if (bot.Skip) distant++;
        string text = $", {distant} distant, {100f * _skipped / _calls:F0} % of the poses skipped";
        _calls = _skipped = 0;
        return text;
    }

    private static void ThawAll()
    {
        foreach (var bot in _bots.Values)
            try { Thaw(bot); bot.Skip = false; } catch { /* the bot is gone */ }
        _frozen.Clear();
    }

    private static void Clear()
    {
        _bots.Clear();
        _byProfile.Clear();
        _frozen.Clear();
        _humans.Clear();
    }

    [MethodImpl(MethodImplOptions.NoInlining)]
    private static void Step()
    {
        var world = Singleton<GameWorld>.Instantiated ? Singleton<GameWorld>.Instance : null;
        if (world == null || !Plugin.RaidRunning) { if (_bots.Count > 0) { ThawAll(); Clear(); } return; }
        if (_world != world.Pointer) { Clear(); _world = world.Pointer; _nextList = _nextHumans = 0f; }

        float now = Time.time;
        if (now >= _nextList) { _nextList = now + 1f; UpdateList(); }
        if (now >= _nextHumans) { _nextHumans = now + CheckSeconds; CollectHumans(_humans); }
        foreach (var bot in _bots.Values)
        {
            if (now >= bot.NextCheck) { bot.NextCheck = now + CheckSeconds; Check(bot, now); }
            if (!bot.Skip) { Thaw(bot); continue; }
            if (bot.Frozen && now >= bot.NextRefresh) bot.CalculateUntil = now + 0.1f;
            if (now < bot.CalculateUntil) Thaw(bot);
            else if (!bot.Frozen) Freeze(bot, now);
        }
    }

    private static void UpdateList()
    {
        if (!CoopHandler.TryGetCoopHandler(out var handler) || handler?.Players == null) return;
        _alive.Clear();
        foreach (var player in handler.Players.Values)
        {
            if (player == null || player is not FikaBot || player.HealthController is not { IsAlive: true }) continue;
            var pointer = player.Pointer;
            _alive.Add(pointer);
            if (_bots.ContainsKey(pointer)) continue;
            var bot = new Bot
            {
                Player = player, Pointer = pointer, Id = player.PlayerId, Profile = player.ProfileId ?? "",
                IsBtr = player.Profile?.Info?.Settings?.Role == WildSpawnType.shooterBTR,
                NextCheck = Time.time + _bots.Count % 10 * 0.025f, // not all in the same frame
            };
            _bots[pointer] = bot;
            _byProfile[bot.Profile] = bot;
        }
        _gone.Clear();
        foreach (var pointer in _bots.Keys) if (!_alive.Contains(pointer)) _gone.Add(pointer);
        foreach (var pointer in _gone) { _byProfile.Remove(_bots[pointer].Profile); _bots.Remove(pointer); _frozen.Remove(pointer); }
    }

    // Living humans only. The dead and extracted just watch: their own PC draws the bots from the data it receives.
    private static void CollectHumans(List<Vector3> humans)
    {
        humans.Clear();
        if (!CoopHandler.TryGetCoopHandler(out var handler) || handler?.HumanPlayers == null) return;
        foreach (var human in handler.HumanPlayers)
            if (human != null && !human.IsYourPlayer && !human.IsAI && human.HealthController is { IsAlive: true }) humans.Add(human.Position);
    }

    private static bool IsFar(Bot bot)
    {
        if (_humans.Count == 0) return false;
        float nearest = float.MaxValue;
        foreach (var human in _humans) nearest = Math.Min(nearest, (human - bot.Position).sqrMagnitude);
        return nearest > (bot.Far ? _near2 : _far2);
    }

    private static void Check(Bot bot, float now)
    {
        var player = bot.Player;
        if (player == null || player.HealthController is not { IsAlive: true }) { bot.Skip = false; return; }
        var position = player.Position;
        bot.Moving = bot.HasPosition && (position - bot.Position).magnitude > 0.1f;
        bot.Position = position;
        bot.HasPosition = true;
        bot.Far = IsFar(bot);
        CheckFight(bot, now);
        if (!bot.Far || now < bot.NearUntil || bot.IsBtr) { bot.Skip = false; return; }

        var firearm = player.HandsController?.TryCast<Player.FirearmController>();
        if (firearm != null && firearm.IsTriggerPressed) { bot.NearUntil = now + FightSeconds; bot.Skip = false; return; }
        if (firearm == null || NeedsBones(player)) { bot.Skip = false; return; }
        bot.Skip = true;
        CheckPose(bot, firearm, now);
        // At a wall the weapon may stay turned away while the bot stands, but not once it walks on
        if (bot.Frozen && bot.Moving && player.ObservedOverlap > 0f) ClearOverlap(player);
    }

    // Whoever fights is calculated fully, and so is the target: hit zones, eyes and muzzle depend on the bones
    private static void CheckFight(Bot bot, float now)
    {
        var memory = bot.Player.AIData?.BotOwner?.Memory;
        if (memory == null) return;
        var enemy = memory.GoalEnemy;
        var target = enemy?.Person;
        if (target != null && !target.IsAI) { bot.NearUntil = now + FightSeconds; return; }
        if (target != null && (enemy.IsVisible || enemy.CanShoot || now - enemy.PersonalLastSeenTime < SeenSeconds))
        {
            bot.NearUntil = now + FightSeconds;
            if (_byProfile.TryGetValue(target.ProfileId ?? "", out var other)) other.NearUntil = now + FightSeconds;
        }
        else if (memory.IsUnderFire) bot.NearUntil = now + FightSeconds;
    }

    // Mounted weapons, the BTR and special animations need the bones. So do melee, throwing and healing (no firearm in hand).
    private static bool NeedsBones(FikaPlayer player)
    {
        var movement = player.MovementContext;
        return player.AIData?.BotOwner == null || player.CustomAnimationsAreProcessing || movement.IsStationaryWeaponInHands || movement.IsInMountedState || player.BtrState != EPlayerBtrState.Outside;
    }

    // Like the game's own PlayableAnimatorCuller: after a change of pose, the bot is calculated again for a moment
    private static void CheckPose(Bot bot, Player.FirearmController firearm, float now)
    {
        var player = bot.Player;
        var hands = firearm.Pointer;
        float pose = player.PoseLevel, tilt = player.MovementContext.Tilt;
        bool aiming = firearm.IsAiming, prone = player.IsInPronePose, sprinting = player.IsSprintEnabled;
        float seconds = 0f;
        if (prone != bot.Prone) seconds = 2f;
        else if (hands != bot.Hands) seconds = 1.5f;
        else if (Math.Abs(pose - bot.Pose) > 0.1f || Math.Abs(tilt - bot.Tilt) > 1f || sprinting != bot.Sprinting || aiming != bot.Aiming) seconds = 0.8f;
        if (seconds <= 0f) return;
        bot.CalculateUntil = Math.Max(bot.CalculateUntil, now + seconds);
        bot.Pose = pose;
        bot.Tilt = tilt;
        bot.Prone = prone;
        bot.Sprinting = sprinting;
        bot.Aiming = aiming;
        bot.Hands = hands;
    }

    private static void Freeze(Bot bot, float now)
    {
        var player = bot.Player;
        bot.Frozen = true;
        bot.NextRefresh = now + RefreshSeconds + bot.Id % 10 * 0.1f;
        player.ResetHeightInterpolation();
        if (bot.Moving) ClearOverlap(player);
        SetCulling(player, AnimatorCullingMode.CullUpdateTransforms);
        _frozen.Add(bot.Pointer);
    }

    private static void Thaw(Bot bot)
    {
        if (!bot.Frozen) return;
        bot.Frozen = false;
        _frozen.Remove(bot.Pointer);
        var player = bot.Player;
        if (player == null || player.HealthController is not { IsAlive: true }) return;
        player.ResetHeightInterpolation();
        SetCulling(player, AnimatorCullingMode.AlwaysAnimate);
    }

    // A value left over from before would be sent to the players and show a weapon turned away
    private static void ClearOverlap(FikaPlayer player)
    {
        player.HandsController?.TryCast<Player.FirearmController>()?.SetWeaponOverlapValue(0f);
        player.ObservedOverlap = 0f;
    }

    private static void SetCulling(Player player, AnimatorCullingMode mode)
    {
        var body = player.BodyAnimatorCommon;
        if (body != null) body.cullingMode = mode;
        var arms = player.ArmsAnimatorCommon;
        if (arms != null) arms.cullingMode = mode;
    }
}
