#region Copyright & License Information
/*
 * Copyright (c) The OpenRA Developers and Contributors
 * This file is part of OpenRA, which is free software. It is made
 * available to you under the terms of the GNU General Public License
 * as published by the Free Software Foundation, either version 3 of
 * the License, or (at your option) any later version. For more
 * information, see COPYING.
 */
#endregion

using System.Collections.Frozen;
using System.Collections.Generic;
using System.Collections.Immutable;
using System.Linq;
using OpenRA.Mods.Common;
using OpenRA.Mods.Common.Traits;
using OpenRA.Traits;

namespace OpenRA.Mods.RTSAI.Traits
{
	[TraitLocation(SystemActors.Player)]
	[Desc("Sends engineers to take orbital launch pads that this bot's side does not hold, and trains them when it has none.",
		"The upstream CaptureManagerBotModule picks a random player and its dearest buildings and never asks for an engineer,",
		"so it would rarely go for a neutral pad. Does nothing while the orbital layer is off.",
		"Keep EngineerTypes out of the squads (ExcludeFromSquadsTypes), or squad orders will pull them off the capture.")]
	public class OrbitalPadBotModuleInfo : ConditionalTraitInfo
	{
		[ActorReference]
		[Desc("Actors that can capture a pad. The first one is trained when none is available.")]
		public readonly ImmutableArray<string> EngineerTypes = [];

		[ActorReference]
		public readonly FrozenSet<string> PadTypes = FrozenSet<string>.Empty;

		[Desc("Ticks between looks at the pads.")]
		public readonly int ScanInterval = 75;

		[Desc("Do not train an engineer before this tick: the opening economy comes first.")]
		public readonly int FirstRequestTick = 3000;

		[ActorReference]
		[Desc("Only train engineers for a pad once the bot owns one of these (any time if empty). An engineer holds up the",
			"barracks for half a minute, which lost bots the opening fight over a pad they could not use yet.")]
		public readonly FrozenSet<string> RequestAfterTypes = FrozenSet<string>.Empty;

		[Desc("Ticks from training one engineer to asking for the next.")]
		public readonly int RequestInterval = 1500;

		[Desc("Hold back while visible enemies within this range of a pad are worth more than our own units there.")]
		public readonly WDist DangerRange = WDist.FromCells(8);

		[Desc("Enemy value near a pad that never holds an engineer back.")]
		public readonly int IgnoredDanger = 600;

		public override object Create(ActorInitializer init) { return new OrbitalPadBotModule(init.Self, this); }
	}

	public class OrbitalPadBotModule : ConditionalTrait<OrbitalPadBotModuleInfo>, IBotTick
	{
		readonly World world;
		readonly Player player;

		// Which engineer is on its way to which pad.
		readonly Dictionary<Actor, Actor> assignments = [];
		readonly HashSet<Actor> held = [];

		OrbitalLayer layer;
		IBotRequestUnitProduction[] unitProduction;
		int scanTicks;
		int nextRequestTick;

		public OrbitalPadBotModule(Actor self, OrbitalPadBotModuleInfo info)
			: base(info)
		{
			world = self.World;
			player = self.Owner;
		}

		protected override void Created(Actor self)
		{
			base.Created(self);
			layer = world.WorldActor.TraitOrDefault<OrbitalLayer>();
			unitProduction = self.TraitsImplementing<IBotRequestUnitProduction>().ToArray();
		}

		protected override void TraitEnabled(Actor self)
		{
			// Bots do not all look on the same tick.
			scanTicks = world.LocalRandom.Next(0, Info.ScanInterval);
			nextRequestTick = Info.FirstRequestTick;
		}

		void IBotTick.BotTick(IBot bot)
		{
			if (layer == null || !layer.Enabled || --scanTicks > 0)
				return;

			scanTicks = Info.ScanInterval;

			var pads = world.Actors.Where(a => Info.PadTypes.Contains(a.Info.Name) && !a.IsDead && a.IsInWorld).ToList();
			LogChanges(pads);

			foreach (var engineer in assignments.Where(kv => !IsOurs(kv.Key) || kv.Key.IsIdle || !IsWanted(kv.Value)).Select(kv => kv.Key).ToList())
				assignments.Remove(engineer);

			var targets = pads.Where(p => IsWanted(p) && !assignments.ContainsValue(p) && !IsTooDangerous(p)).ToList();
			if (targets.Count == 0)
				return;

			var free = world.ActorsHavingTrait<Captures>()
				.Where(a => IsOurs(a) && Info.EngineerTypes.Contains(a.Info.Name) && !assignments.ContainsKey(a))
				.ToList();

			foreach (var engineer in free)
			{
				var pad = targets.ClosestToWithPathFrom(engineer);
				if (pad == null)
					continue;

				bot.QueueOrder(new Order("CaptureActor", engineer, Target.FromActor(pad), false));
				assignments[engineer] = pad;
				targets.Remove(pad);
				DoctrineLog.Write(player, $"orbital pad: {engineer} sent to {pad} ({pad.Owner.InternalName})");
				if (targets.Count == 0)
					return;
			}

			RequestEngineer(bot);
		}

		void RequestEngineer(IBot bot)
		{
			if (world.WorldTick < nextRequestTick)
				return;

			if (Info.RequestAfterTypes.Count > 0 && !world.Actors.Any(a => IsOurs(a) && Info.RequestAfterTypes.Contains(a.Info.Name)))
				return;

			var type = Info.EngineerTypes[0];
			var builder = unitProduction.FirstOrDefault(Exts.IsTraitEnabled);
			if (builder == null || builder.RequestedProductionCount(bot, type) > 0)
				return;

			var underWay = AIUtils.FindQueuesByCategory(player).SelectMany(q => q)
				.Any(q => q.AllQueued().Any(i => Info.EngineerTypes.Contains(i.Item)));
			// The builder drops a request when the queue is busy, so the interval only starts once one is being trained.
			if (underWay)
				nextRequestTick = world.WorldTick + Info.RequestInterval;
			else
				builder.RequestUnitProduction(bot, type);
		}

		bool IsOurs(Actor a) => a.Owner == player && !a.IsDead && a.IsInWorld;

		bool IsWanted(Actor pad) => !pad.IsDead && pad.IsInWorld && !player.IsAlliedWith(pad.Owner);

		bool IsTooDangerous(Actor pad)
		{
			var enemy = 0;
			var own = 0;
			foreach (var a in world.FindActorsInCircle(pad.CenterPosition, Info.DangerRange))
			{
				if (a.IsDead || a.Owner.NonCombatant || !a.Info.HasTraitInfo<AttackBaseInfo>())
					continue;

				var cost = a.Info.TraitInfoOrDefault<ValuedInfo>()?.Cost ?? 0;
				if (player.IsAlliedWith(a.Owner))
					own += cost;
				else if (a.CanBeViewedByPlayer(player))
					enemy += cost;
			}

			return enemy > Info.IgnoredDanger && enemy > own;
		}

		void LogChanges(List<Actor> pads)
		{
			foreach (var pad in pads)
				if (pad.Owner == player ? held.Add(pad) : held.Remove(pad))
					DoctrineLog.Write(player, $"orbital pad: {(pad.Owner == player ? "holds" : "lost")} {pad}");
		}
	}
}
