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
using OpenRA.Graphics;
using OpenRA.Mods.Common.Traits;
using OpenRA.Primitives;
using OpenRA.Traits;

namespace OpenRA.Mods.RTSAI.Traits
{
	// Prototype of the orbital layer (RTSAI design proposal "The Orbital Layer", December 2026).
	// One shared state for the whole match: how much debris is in orbit (enough of it closes the sky for everyone)
	// and how close the match is to the brink (a shared escalation meter that ends the match as a mutual loss).
	[TraitLocation(SystemActors.World)]
	[Desc("Shared orbital state: debris and the escalation meter. Active when the lobby option is on.")]
	public class OrbitalLayerInfo : TraitInfo
	{
		[Desc("ID of the LobbyPrerequisiteCheckbox (on the player actor) that switches the layer on.")]
		public readonly string LobbyOptionID = "orbital";

		[Desc("Escalation the match starts at (for test maps and scenarios).")]
		public readonly int StartEscalation = 0;

		[Desc("Escalation at which the match ends in a mutual loss.")]
		public readonly int MaxEscalation = 100;

		[Desc("A bot's acts never raise the meter above this, so only a human player can end the match in a mutual loss.")]
		public readonly int BotCeiling = 90;

		[Desc("Lower bounds of the named escalation states after the first. The last state is the brink.")]
		public readonly int[] StateThresholds = [20, 40, 60, 80];

		[Desc("Names of the escalation states, one more than StateThresholds.")]
		public readonly string[] StateNames = ["CALM", "WATCH", "ALERT", "CRISIS", "BRINK"];

		[Desc("Ticks for escalation to fall by one point in a two-player match. More players act more often, so it falls",
			"faster in step with the number of players still fighting: four players halve it.")]
		public readonly int EscalationDecayInterval = 200;

		[Desc("Most debris orbit can hold.")]
		public readonly int MaxDebris = 100;

		[Desc("Debris at or above this closes the sky: orbital powers stop for every player.")]
		public readonly int ClosedThreshold = 40;

		[Desc("Ticks for debris to fall by one point.")]
		public readonly int DebrisDecayInterval = 40;

		[Desc("Line shown to every player when the meter reaches the top.")]
		public readonly string MutualLossText = "The meter hit the top. Nobody won tonight.";

		public override object Create(ActorInitializer init) { return new OrbitalLayer(init.Self, this); }
	}

	public class OrbitalLayer : ITick, IWorldLoaded, ISync
	{
		public readonly OrbitalLayerInfo Info;
		readonly World world;

		[VerifySync]
		public int Escalation;

		[VerifySync]
		public int Debris;

		public bool Enabled { get; private set; }
		public bool MatchEnded { get; private set; }

		// The last thing that moved the meter, for the panel.
		public string LastEvent { get; private set; } = "";
		public Color LastEventColor { get; private set; } = Color.White;
		public int LastEventTick { get; private set; } = -10000;

		int escalationTicks;
		int debrisTicks;

		public OrbitalLayer(Actor self, OrbitalLayerInfo info)
		{
			Info = info;
			world = self.World;
		}

		void IWorldLoaded.WorldLoaded(World w, WorldRenderer wr)
		{
			var checkbox = w.Map.Rules.Actors[SystemActors.Player].TraitInfos<LobbyPrerequisiteCheckboxInfo>()
				.FirstOrDefault(c => c.ID == Info.LobbyOptionID);
			var byDefault = checkbox != null && checkbox.Enabled;
			Enabled = w.LobbyInfo.GlobalSettings.OptionOrDefault(Info.LobbyOptionID, byDefault);
			if (Enabled)
				Escalation = Info.StartEscalation.Clamp(0, Info.MaxEscalation - 1);
		}

		public int State
		{
			get
			{
				var s = 0;
				for (var i = 0; i < Info.StateThresholds.Length; i++)
					if (Escalation >= Info.StateThresholds[i])
						s = i + 1;
				return s;
			}
		}

		public string StateName => Info.StateNames[State.Clamp(0, Info.StateNames.Length - 1)];
		public bool SkyClosed => Debris >= Info.ClosedThreshold;

		public void AddTension(Player by, int escalation, int debris, string label)
		{
			if (!Enabled || MatchEnded)
				return;

			var wasClosed = SkyClosed;
			var oldState = State;
			var ceiling = by != null && by.IsBot ? Math.Max(Escalation, Info.BotCeiling) : Info.MaxEscalation;
			Escalation = (Escalation + escalation).Clamp(0, ceiling);
			Debris = (Debris + debris).Clamp(0, Info.MaxDebris);
			if (by != null)
				DoctrineLog.Write(by, $"orbital: {label}; escalation {Escalation} {StateName}, debris {Debris}{(SkyClosed ? " closed" : "")}");

			if (!string.IsNullOrEmpty(label))
			{
				LastEvent = label;
				LastEventColor = by != null ? by.Color : Color.White;
				LastEventTick = world.WorldTick;
			}

			if (!wasClosed && SkyClosed)
				TextNotificationsManager.AddMissionLine("Orbit", "Debris has closed the sky. Every side's satellites are blind until it clears.", Color.LightGray);

			if (State > oldState && Escalation < Info.MaxEscalation)
				TextNotificationsManager.AddMissionLine("Orbit", $"Escalation is now {StateName}.", StateColor(State));

			if (Escalation >= Info.MaxEscalation)
				EndInMutualLoss();
		}

		public static Color StateColor(int state)
		{
			switch (state)
			{
				case 0: return Color.FromArgb(0x4C, 0xAF, 0x7A);
				case 1: return Color.FromArgb(0xB8, 0xC2, 0x4A);
				case 2: return Color.FromArgb(0xE8, 0xB0, 0x3A);
				case 3: return Color.FromArgb(0xE8, 0x6A, 0x2E);
				default: return Color.FromArgb(0xD6, 0x2E, 0x2E);
			}
		}

		void EndInMutualLoss()
		{
			if (MatchEnded)
				return;

			MatchEnded = true;
			TextNotificationsManager.AddMissionLine("Orbit", Info.MutualLossText, StateColor(4));
			foreach (var p in world.Players)
			{
				if (p.NonCombatant || p.Spectating || p.WinState != WinState.Undefined)
					continue;

				var mo = p.PlayerActor.TraitOrDefault<MissionObjectives>();
				mo?.ForceDefeat(p);
			}
		}

		int PlayersStillFighting()
		{
			var count = 0;
			foreach (var p in world.Players)
				if (p.Playable && !p.NonCombatant && !p.Spectating && p.WinState == WinState.Undefined)
					count++;

			return count;
		}

		void ITick.Tick(Actor self)
		{
			if (!Enabled || MatchEnded)
				return;

			if (Escalation > 0)
			{
				// Counted in player-ticks, so the meter means the same in a duel and in an eight-player match.
				escalationTicks += Math.Max(2, PlayersStillFighting());
				if (escalationTicks >= 2 * Info.EscalationDecayInterval)
				{
					escalationTicks = 0;
					Escalation--;
				}
			}

			if (Debris > 0 && ++debrisTicks >= Info.DebrisDecayInterval)
			{
				debrisTicks = 0;
				var wasClosed = SkyClosed;
				Debris--;
				if (wasClosed && !SkyClosed)
					TextNotificationsManager.AddMissionLine("Orbit", "The debris has thinned. The sky is open again.", Color.LightGray);
			}
		}
	}
}
