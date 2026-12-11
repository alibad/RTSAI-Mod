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
using System.Numerics;
using OpenRA.Mods.Common.Traits;
using OpenRA.Mods.Common.Widgets;
using OpenRA.Mods.RTSAI.Traits;
using OpenRA.Primitives;
using OpenRA.Traits;
using OpenRA.Widgets;

namespace OpenRA.Mods.RTSAI.Widgets
{
	/// <summary>
	/// The orbital layer prototype's one panel: the shared escalation meter (five named states, the last one the
	/// brink), the debris in orbit (past the line the sky is closed for everyone), when the enemy's next satellite
	/// pass is due, and the last thing that moved the meter. Hidden unless the lobby switched the layer on.
	/// </summary>
	public class OrbitalStatusWidget : Widget
	{
		public string Font = "Bold";
		public string SmallFont = "TinyBold";
		public string PassOrderName = "OrbitalPass";

		readonly World world;
		readonly OrbitalLayer layer;

		[ObjectCreator.UseCtor]
		public OrbitalStatusWidget(World world)
		{
			this.world = world;
			layer = world.WorldActor.TraitOrDefault<OrbitalLayer>();
			IsVisible = () => layer != null && layer.Enabled;
		}

		protected OrbitalStatusWidget(OrbitalStatusWidget other)
			: base(other)
		{
			world = other.world;
			layer = other.layer;
			Font = other.Font;
			SmallFont = other.SmallFont;
			PassOrderName = other.PassOrderName;
		}

		public override Widget Clone() { return new OrbitalStatusWidget(this); }

		static readonly Color Panel = Color.FromArgb(215, 12, 16, 22);
		static readonly Color Edge = Color.FromArgb(255, 60, 72, 88);
		static readonly Color Track = Color.FromArgb(255, 30, 36, 44);
		static readonly Color Muted = Color.FromArgb(255, 150, 160, 172);

		public override void Draw()
		{
			if (layer == null)
				return;

			var rb = RenderBounds;
			var font = Game.Renderer.Fonts[Font];
			var small = Game.Renderer.Fonts[SmallFont];

			WidgetUtils.FillRectWithColor(rb, Panel);
			WidgetUtils.FillRectWithColor(new Rectangle(rb.X, rb.Y, rb.Width, 1), Edge);
			WidgetUtils.FillRectWithColor(new Rectangle(rb.X, rb.Bottom - 1, rb.Width, 1), Edge);
			WidgetUtils.FillRectWithColor(new Rectangle(rb.X, rb.Y, 1, rb.Height), Edge);
			WidgetUtils.FillRectWithColor(new Rectangle(rb.Right - 1, rb.Y, 1, rb.Height), Edge);

			var pad = 8;
			var x = rb.X + pad;
			var w = rb.Width - 2 * pad;

			// Row 1: title, state name.
			var state = layer.State;
			var stateColor = OrbitalLayer.StateColor(state);
			small.DrawTextWithShadow("ORBIT  ·  ESCALATION", new Vector2(x, rb.Y + 5), Muted, Color.Black, 1);
			var stateText = layer.StateName;
			var sw = font.Measure(stateText).X;
			font.DrawTextWithShadow(stateText, new Vector2(rb.Right - pad - sw, rb.Y + 2), stateColor, Color.Black, 1);

			// Row 2: the five-state meter.
			var barY = rb.Y + 22;
			var barH = 12;
			var thresholds = layer.Info.StateThresholds;
			var max = layer.Info.MaxEscalation;
			var prev = 0;
			for (var i = 0; i <= thresholds.Length; i++)
			{
				var lo = prev;
				var hi = i < thresholds.Length ? thresholds[i] : max;
				var x0 = x + w * lo / max;
				var x1 = x + w * hi / max;
				var c = OrbitalLayer.StateColor(i);
				var dim = Color.FromArgb(70, c.R, c.G, c.B);
				WidgetUtils.FillRectWithColor(new Rectangle(x0, barY, x1 - x0 - 1, barH), dim);

				var filled = layer.Escalation.Clamp(lo, hi);
				if (filled > lo)
				{
					var xf = x + w * filled / max;
					WidgetUtils.FillRectWithColor(new Rectangle(x0, barY, xf - x0 - (filled == hi ? 1 : 0), barH), c);
				}

				prev = hi;
			}

			var mx = x + w * layer.Escalation / max;
			WidgetUtils.FillRectWithColor(new Rectangle(mx - 1, barY - 3, 3, barH + 6), Color.White);

			// Row 3: debris.
			var dY = barY + barH + 8;
			var closed = layer.SkyClosed;
			small.DrawTextWithShadow("DEBRIS", new Vector2(x, dY), Muted, Color.Black, 1);
			var dx = x + 52;
			var dw = w - 52 - 92;
			WidgetUtils.FillRectWithColor(new Rectangle(dx, dY + 2, dw, 9), Track);
			var dFill = dw * layer.Debris / layer.Info.MaxDebris;
			var debrisColor = closed ? Color.FromArgb(255, 200, 200, 200) : Color.FromArgb(255, 120, 126, 134);
			if (dFill > 0)
			{
				WidgetUtils.FillRectWithColor(new Rectangle(dx, dY + 2, dFill, 9), debrisColor);

				// Speckle: a grey field of fragments, deterministic per pixel column so it does not flicker.
				for (var px = 2; px < dFill - 2; px += 5)
				{
					var py = (px * 7 + 3) % 7;
					WidgetUtils.FillRectWithColor(new Rectangle(dx + px, dY + 3 + py, 2, 2), Color.FromArgb(255, 60, 64, 70));
				}
			}

			var lineX = dx + dw * layer.Info.ClosedThreshold / layer.Info.MaxDebris;
			WidgetUtils.FillRectWithColor(new Rectangle(lineX, dY, 1, 13), Color.FromArgb(255, 230, 90, 60));
			var skyText = closed ? "SKY CLOSED" : "SKY OPEN";
			var skyColor = closed ? Color.FromArgb(255, 230, 90, 60) : Color.FromArgb(255, 110, 200, 230);
			var skyW = small.Measure(skyText).X;
			small.DrawTextWithShadow(skyText, new Vector2(rb.Right - pad - skyW, dY), skyColor, Color.Black, 1);

			// Row 4: the enemy's next satellite pass, and the last event.
			var rY = dY + 18;
			var passText = EnemyPassText();
			small.DrawTextWithShadow(passText, new Vector2(x, rY), Color.FromArgb(255, 110, 200, 230), Color.Black, 1);

			if (world.WorldTick - layer.LastEventTick < 25 * 20 && !string.IsNullOrEmpty(layer.LastEvent))
			{
				var ew = small.Measure(layer.LastEvent).X;
				small.DrawTextWithShadow(layer.LastEvent, new Vector2(rb.Right - pad - ew, rY), layer.LastEventColor, Color.Black, 1);
			}

			// Row 5: interceptors held by each side (launch pads), and who holds the pads.
			var iY = rY + 16;
			var shield = ShieldCounts();
			var ours = shield.Mine == 0 && shield.MinePads == 0 ? "Interceptors: none (take a launch pad)"
				: $"Interceptors: {shield.Mine} ready ({shield.MinePads} pad{(shield.MinePads == 1 ? "" : "s")})";
			var oursColor = shield.Mine > 0 && !closed ? Color.FromArgb(255, 120, 220, 140) : Muted;
			small.DrawTextWithShadow(ours, new Vector2(x, iY), oursColor, Color.Black, 1);
			var theirs = $"Enemy: {shield.Enemy} ready";
			var tw = small.Measure(theirs).X;
			small.DrawTextWithShadow(theirs, new Vector2(rb.Right - pad - tw, iY), shield.Enemy > 0 && !closed ? Color.FromArgb(255, 230, 150, 90) : Muted, Color.Black, 1);
		}

		(int Mine, int MinePads, int Enemy) ShieldCounts()
		{
			var viewer = world.RenderPlayer ?? world.LocalPlayer;
			int mine = 0, pads = 0, enemy = 0;
			if (viewer == null)
				return (0, 0, 0);

			foreach (var a in world.ActorsWithTrait<OrbitalInterceptor>())
			{
				if (a.Actor.IsDead || !a.Actor.IsInWorld || a.Trait.IsTraitDisabled)
					continue;

				var rel = viewer.RelationshipWith(a.Actor.Owner);
				if (rel == PlayerRelationship.Ally)
				{
					pads++;
					mine += a.Trait.Charges;
				}
				else if (rel == PlayerRelationship.Enemy)
					enemy += a.Trait.Charges;
			}

			return (mine, pads, enemy);
		}

		string EnemyPassText()
		{
			var viewer = world.RenderPlayer ?? world.LocalPlayer;
			int? best = null;
			foreach (var p in world.Players)
			{
				if (p.NonCombatant || viewer == null || viewer.RelationshipWith(p) != PlayerRelationship.Enemy)
					continue;

				var spm = p.PlayerActor.TraitOrDefault<SupportPowerManager>();
				if (spm == null)
					continue;

				foreach (var power in spm.Powers.Values)
				{
					if (!power.Active || power.Info == null || !power.Info.OrderName.StartsWith(PassOrderName, StringComparison.Ordinal))
						continue;

					if (best == null || power.RemainingTicks < best)
						best = power.RemainingTicks;
				}
			}

			if (best == null)
				return "No enemy satellites overhead";

			if (best == 0)
				return "Enemy satellite pass: READY";

			return "Enemy satellite pass in " + WidgetUtils.FormatTime(best.Value, world.Timestep);
		}
	}
}
