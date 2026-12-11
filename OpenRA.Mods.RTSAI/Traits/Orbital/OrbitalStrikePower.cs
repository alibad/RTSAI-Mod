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

using System.Collections.Immutable;
using OpenRA.Mods.Common.Traits;
using OpenRA.Traits;

namespace OpenRA.Mods.RTSAI.Traits
{
	[Desc("A support power without a target, for the orbital layer prototype.",
		"It can cost cash (a hotline call) and can knock out enemy orbital powers (an anti-satellite strike resets their charge).",
		"Pair it with OrbitalTensionOnSupportPower to move the shared escalation meter and debris.")]
	public class OrbitalStrikePowerInfo : SupportPowerInfo
	{
		[Desc("Cash taken when fired. The power refuses to fire without it.")]
		public readonly int Cost = 0;

		[Desc("OrderNames of enemy support powers whose charge is reset to empty when this fires.")]
		public readonly ImmutableArray<string> ResetEnemyPowers = [];

		[Desc("Also empty every enemy orbital interceptor (OrbitalInterceptor).")]
		public readonly bool DrainEnemyInterceptors = false;

		[Desc("Line shown to the firing player.")]
		public readonly string FiredText = null;

		[Desc("Line shown to enemies whose powers were reset.")]
		public readonly string EnemyText = null;

		public override object Create(ActorInitializer init) { return new OrbitalStrikePower(init.Self, this); }
	}

	public class OrbitalStrikePower : SupportPower
	{
		readonly OrbitalStrikePowerInfo info;

		public OrbitalStrikePower(Actor self, OrbitalStrikePowerInfo info)
			: base(self, info)
		{
			this.info = info;
		}

		public override void SelectTarget(Actor self, string order, SupportPowerManager manager)
		{
			var resources = self.Owner.PlayerActor.Trait<PlayerResources>();
			if (info.Cost > 0 && resources.GetCashAndResources() < info.Cost)
			{
				TextNotificationsManager.AddMissionLine("Orbit", $"Not enough funds: this costs ${info.Cost}.", Primitives.Color.Orange);
				return;
			}

			self.World.IssueOrder(new Order(order, manager.Self, false));
		}

		public override void Activate(Actor self, Order order, SupportPowerManager manager)
		{
			if (info.Cost > 0 && !self.Owner.PlayerActor.Trait<PlayerResources>().TakeCash(info.Cost))
				return;

			base.Activate(self, order, manager);
			PlayLaunchSounds();

			if (!string.IsNullOrEmpty(info.FiredText) && self.Owner == self.World.LocalPlayer)
				TextNotificationsManager.AddMissionLine("Orbit", info.FiredText, self.Owner.Color);

			if (info.DrainEnemyInterceptors)
				foreach (var i in self.World.ActorsWithTrait<OrbitalInterceptor>())
					if (self.Owner.RelationshipWith(i.Actor.Owner) == PlayerRelationship.Enemy)
						i.Trait.Drain();

			if (info.ResetEnemyPowers.IsEmpty)
				return;

			foreach (var p in self.World.Players)
			{
				if (p.NonCombatant || !p.IsBot && p.Spectating || self.Owner.RelationshipWith(p) != PlayerRelationship.Enemy)
					continue;

				var spm = p.PlayerActor.TraitOrDefault<SupportPowerManager>();
				if (spm == null)
					continue;

				var hit = false;
				foreach (var power in spm.Powers.Values)
				{
					if (power.Info == null || !info.ResetEnemyPowers.Contains(power.Info.OrderName))
						continue;

					power.ResetTimer();
					hit = true;
				}

				if (hit && !string.IsNullOrEmpty(info.EnemyText) && p == self.World.LocalPlayer)
					TextNotificationsManager.AddMissionLine("Orbit", info.EnemyText, self.Owner.Color);
			}
		}
	}
}
