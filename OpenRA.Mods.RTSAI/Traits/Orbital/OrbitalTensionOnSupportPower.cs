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

using System.Collections.Generic;
using OpenRA.Mods.Common.Traits;
using OpenRA.Traits;

namespace OpenRA.Mods.RTSAI.Traits
{
	[Desc("Moves the shared orbital escalation meter and debris when this actor fires a support power.",
		"Keys are support power OrderNames.")]
	public class OrbitalTensionOnSupportPowerInfo : TraitInfo, Requires<SupportPowerInfo>
	{
		[Desc("Escalation added per OrderName (negative lowers it).")]
		public readonly Dictionary<string, int> Escalation = [];

		[Desc("Debris added per OrderName.")]
		public readonly Dictionary<string, int> Debris = [];

		[Desc("Short label shown on the orbital panel per OrderName.")]
		public readonly Dictionary<string, string> Labels = [];

		public override object Create(ActorInitializer init) { return new OrbitalTensionOnSupportPower(this); }
	}

	public class OrbitalTensionOnSupportPower : INotifySupportPower
	{
		readonly OrbitalTensionOnSupportPowerInfo info;

		public OrbitalTensionOnSupportPower(OrbitalTensionOnSupportPowerInfo info)
		{
			this.info = info;
		}

		void INotifySupportPower.Charged(Actor self) { }

		void INotifySupportPower.Activated(Actor self, string orderName)
		{
			var layer = self.World.WorldActor.TraitOrDefault<OrbitalLayer>();
			if (layer == null)
				return;

			info.Escalation.TryGetValue(orderName, out var e);
			info.Debris.TryGetValue(orderName, out var d);
			info.Labels.TryGetValue(orderName, out var label);
			if (e != 0 || d != 0)
				layer.AddTension(self.Owner, e, d, label != null ? $"{self.Owner.ResolvedPlayerName}: {label}" : null);
		}
	}
}
