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

using OpenRA.Mods.Common.Traits;
using OpenRA.Traits;

namespace OpenRA.Mods.RTSAI.Traits
{
	[Desc("An interceptor shell in orbit, controlled from this actor: it can stop an incoming strategic strike",
		"(InterceptableNukePower) aimed at its owner. Charges regenerate slowly; a saturating salvo gets through.",
		"Offline while debris has closed the sky.")]
	public class OrbitalInterceptorInfo : ConditionalTraitInfo
	{
		[Desc("Interceptions held at once.")]
		public readonly int MaxCharges = 1;

		[Desc("Ticks to regain one charge.")]
		public readonly int ChargeDelay = 2250;

		[Desc("Chance (percent) that one interception stops the strike.")]
		public readonly int InterceptChance = 75;

		[Desc("Covers strikes landing within this distance of the actor. Zero covers the whole map.")]
		public readonly WDist Range = WDist.Zero;

		public override object Create(ActorInitializer init) { return new OrbitalInterceptor(this); }
	}

	public class OrbitalInterceptor : ConditionalTrait<OrbitalInterceptorInfo>, ITick, ISync
	{
		[VerifySync]
		public int Charges;

		int ticks;

		public OrbitalInterceptor(OrbitalInterceptorInfo info)
			: base(info)
		{
			Charges = info.MaxCharges;
		}

		public bool Covers(Actor self, WPos target)
		{
			if (IsTraitDisabled || Charges <= 0 || !self.IsInWorld || self.IsDead)
				return false;

			return Info.Range == WDist.Zero || (self.CenterPosition - target).HorizontalLengthSquared <= Info.Range.LengthSquared;
		}

		public bool Fire(Actor self)
		{
			Charges--;
			ticks = 0;
			return self.World.SharedRandom.Next(100) < Info.InterceptChance;
		}

		public void Drain()
		{
			Charges = 0;
			ticks = 0;
		}

		void ITick.Tick(Actor self)
		{
			if (IsTraitDisabled || Charges >= Info.MaxCharges)
				return;

			if (++ticks >= Info.ChargeDelay)
			{
				ticks = 0;
				Charges++;
			}
		}
	}
}
