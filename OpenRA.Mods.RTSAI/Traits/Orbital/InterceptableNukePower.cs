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

using System;
using System.Linq;
using OpenRA.Effects;
using OpenRA.Mods.Common.Effects;
using OpenRA.Mods.Common.Projectiles;
using OpenRA.Mods.Common.Traits;
using OpenRA.Primitives;
using OpenRA.Traits;

namespace OpenRA.Mods.RTSAI.Traits
{
	[Desc("A NukePower that the target side's orbital interceptors (OrbitalInterceptor) can stop.",
		"An interception spends one of the defender's charges and rolls its chance; a stopped strike bursts high above the target.")]
	public class InterceptableNukePowerInfo : NukePowerInfo
	{
		[Desc("Explosion image for a strike stopped in flight.")]
		public readonly string InterceptImage = "explosion";

		[SequenceReference(nameof(InterceptImage), allowNullImage: true)]
		public readonly string InterceptSequence = "large_explosion";

		[PaletteReference]
		public readonly string InterceptPalette = "effect";

		[Desc("Height of the burst above the target.")]
		public readonly WDist InterceptAltitude = new(5120);

		public override object Create(ActorInitializer init) { return new InterceptableNukePower(init.Self, this); }
	}

	// NukePower is sealed in the engine, so this re-implements its launch (same projectile, camera and beacon).
	public class InterceptableNukePower : SupportPower
	{
		readonly InterceptableNukePowerInfo info;
		BodyOrientation body;

		public InterceptableNukePower(Actor self, InterceptableNukePowerInfo info)
			: base(self, info)
		{
			this.info = info;
		}

		protected override void Created(Actor self)
		{
			body = self.TraitOrDefault<BodyOrientation>();
			base.Created(self);
		}

		public override void SelectTarget(Actor self, string order, SupportPowerManager manager)
		{
			self.World.OrderGenerator = new SelectNukePowerTarget(order, manager, info);
		}

		public override void Activate(Actor self, Order order, SupportPowerManager manager)
		{
			// Radar ping and INotifySupportPower (so the strike still moves the meter, stopped or not).
			base.Activate(self, order, manager);
			PlayLaunchSounds();

			var target = order.Target.CenterPosition;
			var layer = self.World.WorldActor.TraitOrDefault<OrbitalLayer>();
			var skyClosed = layer != null && layer.SkyClosed;

			var interceptor = skyClosed ? default : self.World.ActorsWithTrait<OrbitalInterceptor>()
				.Where(x => x.Actor.Owner.RelationshipWith(self.Owner) == PlayerRelationship.Enemy && x.Trait.Covers(x.Actor, target))
				.OrderBy(x => x.Actor.ActorID)
				.FirstOrDefault();

			if (interceptor.Actor == null)
			{
				Launch(self, target);
				return;
			}

			var defender = interceptor.Actor.Owner;
			if (!interceptor.Trait.Fire(interceptor.Actor))
			{
				TextNotificationsManager.AddMissionLine("Orbit", $"{defender.ResolvedPlayerName}'s interceptor missed. The strike is coming down.", defender.Color);
				Launch(self, target);
				return;
			}

			TextNotificationsManager.AddMissionLine("Orbit", $"{defender.ResolvedPlayerName}'s interceptor stopped {self.Owner.ResolvedPlayerName}'s glide strike.", defender.Color);
			var burst = target + new WVec(0, 0, info.InterceptAltitude.Length);
			var delay = Math.Max(1, info.FlightDelay / 2);
			self.World.AddFrameEndTask(w => w.Add(new DelayedAction(delay, () =>
				w.Add(new SpriteEffect(burst, w, info.InterceptImage, info.InterceptSequence, info.InterceptPalette)))));
		}

		void Launch(Actor self, WPos targetPosition)
		{
			var palette = info.IsPlayerPalette ? info.MissilePalette + self.Owner.InternalName : info.MissilePalette;
			var skipAscent = info.SkipAscent || body == null;
			var launchPos = skipAscent ? WPos.Zero : self.CenterPosition + body.LocalToWorld(info.SpawnOffset);

			var missile = new NukeLaunch(self.Owner, info.MissileImage, info.WeaponInfo, palette, info.MissileUp, info.MissileDown,
				launchPos,
				targetPosition, info.DetonationAltitude, info.RemoveMissileOnDetonation,
				info.FlightVelocity, info.MissileDelay, info.FlightDelay, skipAscent,
				info.TrailImage, info.TrailSequences, info.TrailPalette, info.TrailUsePlayerPalette, info.TrailDelay, info.TrailInterval);

			self.World.AddFrameEndTask(w => w.Add(missile));

			if (info.CameraRange != WDist.Zero)
			{
				var type = info.RevealGeneratedShroud ? Shroud.SourceType.Visibility : Shroud.SourceType.PassiveVisibility;
				self.World.AddFrameEndTask(w => w.Add(new RevealShroudEffect(targetPosition, info.CameraRange, type, self.Owner, info.CameraRelationships,
					info.FlightDelay - info.CameraSpawnAdvance, info.CameraSpawnAdvance + info.CameraRemoveDelay)));
			}

			if (info.DisplayBeacon)
			{
				var beacon = new Beacon(self.Owner, targetPosition, info.BeaconPaletteIsPlayerPalette, info.BeaconPalette,
					info.BeaconImage, info.BeaconPoster, info.BeaconPosterPalette, info.BeaconSequence, info.ArrowSequence,
					info.CircleSequence, info.ClockSequence, () => missile.FractionComplete, info.BeaconDelay,
					info.FlightDelay - info.BeaconRemoveAdvance);
				self.World.AddFrameEndTask(w => w.Add(beacon));
			}
		}
	}
}
