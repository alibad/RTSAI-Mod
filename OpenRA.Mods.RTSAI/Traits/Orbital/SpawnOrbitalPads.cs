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
using System.Collections.Generic;
using System.Linq;
using OpenRA.Graphics;
using OpenRA.Mods.Common;
using OpenRA.Mods.Common.Traits;
using OpenRA.Primitives;
using OpenRA.Traits;

namespace OpenRA.Mods.RTSAI.Traits
{
	[TraitLocation(SystemActors.World)]
	[Desc("Places neutral orbital launch pads on any map when the orbital layer is on, on ground that every player can reach",
		"and that is about as far from one player as from another. A map (or its script) that already has a pad keeps its own.")]
	public class SpawnOrbitalPadsInfo : TraitInfo, Requires<OrbitalLayerInfo>, Requires<PathFinderInfo>, Requires<LocomotorInfo>
	{
		[ActorReference]
		public readonly string Actor = "orbpad";

		[Desc("Matches with at least this many players get a second pad.")]
		public readonly int SecondPadPlayers = 4;

		[Desc("Closest a pad may stand to a player's start, in cells.")]
		public readonly int MinHomeDistance = 14;

		[Desc("Closest two pads may stand to each other, in cells.")]
		public readonly int MinPadDistance = 24;

		[Desc("Clear cells kept around the pad's footprint.")]
		public readonly int Margin = 1;

		[LocomotorReference]
		[Desc("Players must be able to reach the pad with this locomotor (the engineer's).")]
		public readonly string Locomotor = "foot";

		[Desc("Cells around a pad that every player has explored from the start, so everyone knows where it is.")]
		public readonly int ExploreRange = 4;

		public override object Create(ActorInitializer init) { return new SpawnOrbitalPads(this); }
	}

	public class SpawnOrbitalPads : IWorldLoaded
	{
		readonly SpawnOrbitalPadsInfo info;

		public SpawnOrbitalPads(SpawnOrbitalPadsInfo info)
		{
			this.info = info;
		}

		void IWorldLoaded.WorldLoaded(World w, WorldRenderer wr)
		{
			if (w.Type != WorldType.Regular)
				return;

			// At the end of the first frame: every map actor, starting unit and scripted actor is in place by then.
			w.AddFrameEndTask(Place);
		}

		void Place(World w)
		{
			var layer = w.WorldActor.Trait<OrbitalLayer>();
			if (!layer.Enabled || w.Actors.Any(a => a.Info.Name == info.Actor))
				return;

			var homes = w.Players.Where(p => p.Playable && !p.NonCombatant && !p.Spectating).Select(p => p.HomeLocation).ToArray();
			if (homes.Length == 0)
				return;

			var actorInfo = w.Map.Rules.Actors[info.Actor];
			var building = actorInfo.TraitInfo<BuildingInfo>();
			var locomotor = w.WorldActor.TraitsImplementing<Locomotor>().First(l => l.Info.Name == info.Locomotor);
			var pathFinder = w.WorldActor.Trait<IPathFinder>();
			var resources = w.WorldActor.TraitOrDefault<IResourceLayer>();
			var dimensions = building.Dimensions;
			var middle = new CVec(dimensions.X / 2, dimensions.Y / 2);

			// Fairest first: the gap between the nearest and the farthest player counts double the distance itself.
			var candidates = w.Map.AllCells
				.Select(cell => (Cell: cell, Distances: homes.Select(h => (cell + middle - h).Length).ToArray()))
				.Where(c => c.Distances.Min() >= info.MinHomeDistance)
				.OrderBy(c => 2 * (c.Distances.Max() - c.Distances.Min()) + c.Distances.Max())
				.ThenBy(c => c.Cell.X)
				.ThenBy(c => c.Cell.Y)
				.Select(c => c.Cell);

			var wanted = homes.Length >= info.SecondPadPlayers ? 2 : 1;
			var placed = new List<CPos>();
			foreach (var cell in candidates)
			{
				if (placed.Any(p => (p - cell).LengthSquared < info.MinPadDistance * info.MinPadDistance))
					continue;

				if (!IsClear(w, cell, dimensions, actorInfo, building, resources))
					continue;

				// The cell just off the pad's corner is part of the clear margin, so an engineer can stand there.
				var approach = cell - new CVec(1, 1);
				if (!homes.All(h => pathFinder.PathExistsForLocomotor(locomotor, h, approach)))
					continue;

				placed.Add(cell);
				if (placed.Count == wanted)
					break;
			}

			foreach (var cell in placed)
			{
				w.CreateActor(info.Actor,
				[
					new LocationInit(cell),
					new OwnerInit(w.WorldActor.Owner),
					new SkipMakeAnimsInit()
				]);

				var around = Shroud.ProjectedCellsInRange(w.Map, cell + middle, WDist.FromCells(info.ExploreRange)).ToList();
				foreach (var p in w.Players)
					p.Shroud.ExploreProjectedCells(around);
			}

			if (placed.Count > 0)
				TextNotificationsManager.AddMissionLine("Orbit", placed.Count == 1
					? "A launch pad stands between the armies. Take it with an engineer."
					: "Launch pads stand between the armies. Take them with engineers.", Color.LightGray);
			else
				Log.Write("debug", $"Orbital layer: no fair, reachable place for a launch pad on {w.Map.Title}.");
		}

		bool IsClear(World w, CPos cell, CVec dimensions, ActorInfo actorInfo, BuildingInfo building, IResourceLayer resources)
		{
			for (var x = -info.Margin; x < dimensions.X + info.Margin; x++)
			{
				for (var y = -info.Margin; y < dimensions.Y + info.Margin; y++)
				{
					var c = cell + new CVec(x, y);
					if (!w.IsCellBuildable(c, actorInfo, building) || (resources != null && resources.GetResource(c).Type != null))
						return false;
				}
			}

			return true;
		}
	}
}
