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

using OpenRA.Traits;

namespace OpenRA.Mods.RTSAI.Traits
{
	[Desc("Grants a condition while the shared orbital state matches: the sky is closed by debris,",
		"and/or the escalation meter is at or above a named state.")]
	public class GrantConditionOnOrbitalStateInfo : TraitInfo
	{
		[FieldLoader.Require]
		[GrantedConditionReference]
		public readonly string Condition = null;

		[Desc("Grant while debris has closed the sky.")]
		public readonly bool WhileSkyClosed = false;

		[Desc("Grant while escalation is at or above this state index (0 = calm). -1 ignores escalation.")]
		public readonly int MinEscalationState = -1;

		[Desc("Only grant when the actor's owner is a bot (for AI restraint rules).")]
		public readonly bool BotsOnly = false;

		public override object Create(ActorInitializer init) { return new GrantConditionOnOrbitalState(this); }
	}

	public class GrantConditionOnOrbitalState : ITick, INotifyCreated
	{
		readonly GrantConditionOnOrbitalStateInfo info;
		OrbitalLayer layer;
		int token = Actor.InvalidConditionToken;

		public GrantConditionOnOrbitalState(GrantConditionOnOrbitalStateInfo info)
		{
			this.info = info;
		}

		void INotifyCreated.Created(Actor self)
		{
			layer = self.World.WorldActor.TraitOrDefault<OrbitalLayer>();
		}

		void ITick.Tick(Actor self)
		{
			if (layer == null)
				return;

			var want = false;
			if (info.BotsOnly && !self.Owner.IsBot)
			{
				if (token != Actor.InvalidConditionToken)
					token = self.RevokeCondition(token);

				return;
			}

			if (info.WhileSkyClosed && layer.SkyClosed)
				want = true;

			if (info.MinEscalationState >= 0 && layer.State >= info.MinEscalationState)
				want = true;

			if (want && token == Actor.InvalidConditionToken)
				token = self.GrantCondition(info.Condition);
			else if (!want && token != Actor.InvalidConditionToken)
				token = self.RevokeCondition(token);
		}
	}
}
