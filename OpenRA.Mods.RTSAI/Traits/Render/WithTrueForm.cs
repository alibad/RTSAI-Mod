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
using OpenRA.Graphics;
using OpenRA.Mods.Common.Graphics;
using OpenRA.Mods.Common.Traits;
using OpenRA.Mods.Common.Traits.Render;
using OpenRA.Primitives;
using OpenRA.Traits;

namespace OpenRA.Mods.RTSAI.Traits.Render
{
	[Desc("Shows a disguised vehicle's own sprites to its owner, allies and spectators. Everyone else keeps seeing the actor's normal body.",
		"Drawing only: it depends on who is looking, so it must never touch the simulation.")]
	public class WithTrueFormInfo : TraitInfo, Requires<RenderSpritesInfo>, Requires<BodyOrientationInfo>, Requires<TurretedInfo>
	{
		[FieldLoader.Require]
		[Desc("Image with the true form's sequences.")]
		public readonly string Image = null;

		[SequenceReference(nameof(Image))]
		public readonly string IdleSequence = "idle";

		[SequenceReference(nameof(Image))]
		public readonly string MoveSequence = "move";

		[SequenceReference(nameof(Image))]
		public readonly string TurretSequence = "turret";

		[PaletteReference(true)]
		[FieldLoader.Require]
		[Desc("Player palette base name of the true form.")]
		public readonly string PlayerPalette = null;

		[Desc("The true form's turret ring, relative to the actor's centre.")]
		public readonly WVec TurretOffset = WVec.Zero;

		public override object Create(ActorInitializer init) { return new WithTrueForm(init.Self, this); }
	}

	public class WithTrueForm : ITick, IRenderModifier
	{
		readonly WithTrueFormInfo info;
		readonly string disguisePalette;
		readonly Animation body;
		readonly IMove move;

		public WithTrueForm(Actor self, WithTrueFormInfo info)
		{
			this.info = info;
			move = self.TraitOrDefault<IMove>();
			var rs = self.Trait<RenderSprites>();
			var orientation = self.Trait<BodyOrientation>();
			var turreted = self.Trait<Turreted>();
			disguisePalette = rs.Info.Palette ?? rs.Info.PlayerPalette;

			body = new Animation(self.World, info.Image, RenderSprites.MakeFacingFunc(self));
			body.PlayRepeating(info.IdleSequence);
			rs.Add(new AnimationWithOffset(body, null, () => !SeesTrueForm(self)), info.PlayerPalette, true);

			var turret = new Animation(self.World, info.Image, () => turreted.WorldOrientation.Yaw);
			turret.PlayRepeating(info.TurretSequence);
			rs.Add(new AnimationWithOffset(turret,
				() => orientation.LocalToWorld(info.TurretOffset.Rotate(orientation.QuantizeOrientation(self.Orientation))),
				() => !SeesTrueForm(self),
				p => RenderUtils.ZOffsetFromCenter(self, p, 1)), info.PlayerPalette, true);
		}

		static bool SeesTrueForm(Actor self)
		{
			var viewer = self.World.RenderPlayer;
			return viewer == null || self.Owner.IsAlliedWith(viewer);
		}

		void ITick.Tick(Actor self)
		{
			var moving = move != null && move.CurrentMovementTypes.HasMovementType(MovementType.Horizontal);
			var wanted = moving ? info.MoveSequence : info.IdleSequence;
			if (body.CurrentSequence.Name != wanted)
				body.PlayRepeating(wanted);
		}

		IEnumerable<IRenderable> IRenderModifier.ModifyRender(Actor self, WorldRenderer wr, IEnumerable<IRenderable> r)
		{
			return SeesTrueForm(self) ? WithoutDisguise(self, r) : r;
		}

		// The disguise is the voxel model or the sprites in the actor's own palette; smoke, muzzle flashes and the like stay.
		IEnumerable<IRenderable> WithoutDisguise(Actor self, IEnumerable<IRenderable> renderables)
		{
			var player = disguisePalette + self.Owner.InternalName;
			foreach (var r in renderables)
			{
				if (r is IPalettedRenderable p && (r is not SpriteRenderable || p.Palette?.Name == player || p.Palette?.Name == disguisePalette))
					continue;

				yield return r;
			}
		}

		IEnumerable<Rectangle> IRenderModifier.ModifyScreenBounds(Actor self, WorldRenderer wr, IEnumerable<Rectangle> bounds)
		{
			return bounds;
		}
	}
}
