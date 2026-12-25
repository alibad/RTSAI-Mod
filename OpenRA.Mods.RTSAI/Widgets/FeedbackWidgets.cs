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
using System.Numerics;
using OpenRA.Graphics;
using OpenRA.Mods.Common.Widgets;
using OpenRA.Mods.RTSAI.Feedback;
using OpenRA.Primitives;
using OpenRA.Widgets;

namespace OpenRA.Mods.RTSAI.Widgets
{
	/// <summary>
	/// The Feedback button, on every screen of every game: menus, lobbies, settings, matches, replays and the editor.
	/// It belongs to no layout. It keeps itself on top of whatever the game shows, like the web game's one launcher.
	/// </summary>
	public sealed class FeedbackLauncherWidget : ButtonWidget
	{
		const int ButtonWidth = 124, ButtonHeight = 28;

		// In a match and in the editor the right-hand 250 pixels are the sidebar.
		const int SidebarWidth = 262;

		readonly ModData modData;
		bool capturing;

		FeedbackLauncherWidget(ModData modData)
			: base(modData)
		{
			this.modData = modData;
			Id = "RTSAI_FEEDBACK_BUTTON";
			GetText = () => "Feedback";
			OnClick = Open;
			IsVisible = () => !capturing && !FeedbackDialog.IsOpen;
		}

		/// <summary>Called when a game starts or the player switches games.</summary>
		public static void Attach(ModData modData)
		{
			if (Game.IsHeadless || !FeedbackSite.Load(modData).Configured)
				return;

			var launcher = new FeedbackLauncherWidget(modData);
			FeedbackDialog.Reset();
			launcher.StayOnTop();

			// Screen checks (docs/feedback.md) open the dialog without a click.
			if (int.TryParse(Environment.GetEnvironmentVariable("RTSAI_TEST_FEEDBACK"), out var seconds))
				Game.RunAfterDelay(seconds * 1000, launcher.Open);
		}

		void StayOnTop()
		{
			if (Game.ModData != modData)
				return;

			// Loading a map or a menu clears every widget, and new windows are added above the older ones.
			Raise(this);
			FeedbackDialog.Raise();
			Game.RunAfterDelay(200, StayOnTop);
		}

		internal static void Raise(Widget widget)
		{
			var screen = Ui.Root.Children;
			if (screen.Count > 0 && (screen[^1] == widget || (widget is FeedbackLauncherWidget && FeedbackDialog.IsOpen && screen.Contains(widget))))
				return;

			screen.Remove(widget);
			Ui.Root.AddChild(widget);
		}

		public override Rectangle RenderBounds
		{
			get
			{
				var screen = Game.Renderer.Resolution;
				var world = Game.OrderManager?.World;
				var inMatch = world != null && world.Type != WorldType.Shellmap;
				Bounds = new WidgetBounds(screen.Width - ButtonWidth - (inMatch ? SidebarWidth : 12), 8, ButtonWidth, ButtonHeight);
				return Bounds.ToRectangle();
			}
		}

		void Open()
		{
			if (capturing || FeedbackDialog.IsOpen)
				return;

			// A frame without this button, so the picture shows what the player saw.
			capturing = true;
			Game.RunAfterDelay(120, () =>
			{
				FeedbackPicture picture = null;
				try
				{
					picture = FeedbackPicture.Capture();
				}
				catch (Exception e)
				{
					// The report is still worth sending without its picture.
					Log.Write("debug", "The feedback screenshot failed: " + e);
				}

				capturing = false;
				FeedbackDialog.Open(modData, picture);
			});
		}

		public override void Draw()
		{
			var r = RenderBounds;
			var hover = Ui.MouseOverWidget == this;
			var renderer = Game.Renderer.RgbaColorRenderer;
			renderer.FillRect(new Vector3(r.Left, r.Top, 0), new Vector3(r.Right, r.Bottom, 0), Color.FromArgb(hover ? 255 : 225, 15, 21, 24));
			renderer.DrawRect(new Vector3(r.Left, r.Top, 0), new Vector3(r.Right, r.Bottom, 0), 1, hover ? LibrarySurfaceWidget.Amber : LibrarySurfaceWidget.LineColor);

			// A speech bubble.
			var color = hover ? LibrarySurfaceWidget.Amber : LibrarySurfaceWidget.Cream;
			renderer.FillRect(new Vector3(r.Left + 10, r.Top + 8, 0), new Vector3(r.Left + 24, r.Top + 17, 0), color);
			renderer.FillRect(new Vector3(r.Left + 13, r.Top + 17, 0), new Vector3(r.Left + 18, r.Top + 17, 0),
				new Vector3(r.Left + 13, r.Top + 21, 0), new Vector3(r.Left + 13, r.Top + 21, 0), color);

			var font = Game.Renderer.Fonts["FrontlineMenu16"];
			var text = GetText();
			font.DrawText(text, new Vector2(r.Left + 32, r.Top + (r.Height - font.Measure(text).Y) / 2), color);
		}
	}

	public enum FeedbackIcon { None, Cross, Star, Camera, Microphone, Clip, Chevron }

	/// <summary>The form's button: the Library's look with a drawn icon.</summary>
	public sealed class FeedbackActionWidget(ModData modData) : ButtonWidget(modData)
	{
		public LibrarySurfaceWidget Surface;
		public FeedbackIcon Icon;
		public bool Flat, Dashed;
		public int TextSize = 24;

		public override void Draw()
		{
			var r = RenderBounds;
			var renderer = Game.Renderer.RgbaColorRenderer;
			var disabled = IsDisabled();
			var hover = !disabled && Ui.MouseOverWidget == this;
			var color = disabled ? LibrarySurfaceWidget.Muted : hover || IsHighlighted() ? LibrarySurfaceWidget.Amber : LibrarySurfaceWidget.Cream;
			if (!Flat)
			{
				renderer.FillRect(new Vector3(r.Left, r.Top, 0), new Vector3(r.Right, r.Bottom, 0), Color.FromArgb(255, 15, 21, 24));
				var border = hover || IsHighlighted() ? LibrarySurfaceWidget.Amber : LibrarySurfaceWidget.LineColor;
				if (Dashed)
					DrawDashes(r, border);
				else
					renderer.DrawRect(new Vector3(r.Left, r.Top, 0), new Vector3(r.Right, r.Bottom, 0), 1, border);
			}

			var font = Surface.FontFor(TextSize);
			var text = GetText();
			var size = text == "" ? new int2(0, font.Measure("Ag").Y) : font.Measure(text);
			var icon = Icon == FeedbackIcon.None ? 0 : 24 * Surface.Scale;
			var gap = icon > 0 && size.X > 0 ? 12 * Surface.Scale : 0;
			var middle = r.Top + r.Height / 2f;

			// The arrow of a list sits at its right edge.
			if (Icon == FeedbackIcon.Chevron)
			{
				font.DrawText(text, new Vector2(r.Left + 16 * Surface.Scale, middle - size.Y / 2f), color);
				DrawIcon(new Vector2(r.Right - 26 * Surface.Scale, middle), icon / 24, color);
				return;
			}

			var left = r.Left + (r.Width - icon - gap - size.X) / 2f;
			if (icon > 0)
				DrawIcon(new Vector2(left + icon / 2, middle), icon / 24, color);

			if (size.X > 0)
				font.DrawText(text, new Vector2(left + icon + gap, middle - size.Y / 2f), color);
		}

		static void DrawDashes(Rectangle r, Color color)
		{
			const int Dash = 7, Gap = 5;
			var renderer = Game.Renderer.RgbaColorRenderer;
			for (var x = r.Left; x < r.Right; x += Dash + Gap)
			{
				var end = Math.Min(x + Dash, r.Right);
				renderer.FillRect(new Vector3(x, r.Top, 0), new Vector3(end, r.Top + 1, 0), color);
				renderer.FillRect(new Vector3(x, r.Bottom - 1, 0), new Vector3(end, r.Bottom, 0), color);
			}

			for (var y = r.Top; y < r.Bottom; y += Dash + Gap)
			{
				var end = Math.Min(y + Dash, r.Bottom);
				renderer.FillRect(new Vector3(r.Left, y, 0), new Vector3(r.Left + 1, end, 0), color);
				renderer.FillRect(new Vector3(r.Right - 1, y, 0), new Vector3(r.Right, end, 0), color);
			}
		}

		/// <summary>Icons are lines on a 24-pixel square around the middle.</summary>
		void DrawIcon(Vector2 middle, float scale, Color color)
		{
			var renderer = Game.Renderer.RgbaColorRenderer;
			var width = Math.Max(1.5f, 2 * scale);
			void Line(bool closed, params ReadOnlySpan<Vector2> points)
			{
				var path = new List<Vector3>();
				foreach (var p in points)
					path.Add(new Vector3(middle.X + p.X * scale, middle.Y + p.Y * scale, 0));

				if (closed)
					path.Add(path[0]);

				renderer.DrawLine(path, width, color, true);
			}

			switch (Icon)
			{
				case FeedbackIcon.Cross:
					Line(false, new(-6, -6), new(6, 6));
					Line(false, new(6, -6), new(-6, 6));
					break;
				case FeedbackIcon.Star:
					var points = new Vector2[10];
					for (var i = 0; i < 10; i++)
					{
						var (sin, cos) = MathF.SinCos(i * MathF.PI / 5);
						points[i] = new Vector2(sin, -cos) * (i % 2 == 0 ? 12 : 5.2f);
					}

					if (IsHighlighted())
						for (var i = 0; i < 10; i += 2)
						{
							Vector3 At(Vector2 p) => new(middle.X + p.X * scale, middle.Y + p.Y * scale, 0);
							renderer.FillRect(At(points[i]), At(points[i + 1]), At(Vector2.Zero), At(points[(i + 9) % 10]), color);
						}

					Line(true, points);
					break;
				case FeedbackIcon.Camera:
					Line(true, new(-11, -6), new(-5, -6), new(-3, -9), new(3, -9), new(5, -6), new(11, -6), new(11, 8), new(-11, 8));
					Line(true, new(-4, 1), new(-2, -3), new(2, -3), new(4, 1), new(2, 5), new(-2, 5));
					break;
				case FeedbackIcon.Microphone:
					Line(true, new(-3, -11), new(3, -11), new(3, 2), new(-3, 2));
					Line(false, new(-7, -2), new(-7, 3), new(-4, 6), new(4, 6), new(7, 3), new(7, -2));
					Line(false, new(0, 6), new(0, 11));
					break;
				case FeedbackIcon.Clip:
					Line(false, new(7, -4), new(-2, 6), new(-6, 6), new(-7, 2), new(3, -9), new(8, -9), new(10, -5), new(-1, 8));
					break;
				case FeedbackIcon.Chevron:
					Line(false, new(-6, -3), new(0, 3), new(6, -3));
					break;
			}
		}
	}

	/// <summary>A picture of the report. Dragging on it draws a line; a thumbnail is clicked to choose it.</summary>
	public sealed class FeedbackPictureWidget : Widget
	{
		public readonly FeedbackPicture Picture;
		public Action OnSelect;
		public Func<bool> IsSelected = () => false;
		readonly Sprite sprite;
		List<Vector2> stroke;

		public FeedbackPictureWidget(FeedbackPicture picture)
		{
			Picture = picture;
			sprite = picture.CreateSprite();
		}

		/// <summary>Where the picture is drawn: as large as fits, in its own shape.</summary>
		Rectangle Frame
		{
			get
			{
				var r = RenderBounds;
				var scale = Math.Min((float)r.Width / Picture.Width, (float)r.Height / Picture.Height);
				var width = (int)(Picture.Width * scale);
				var height = (int)(Picture.Height * scale);
				return new Rectangle(r.X + (r.Width - width) / 2, r.Y + (r.Height - height) / 2, width, height);
			}
		}

		public override string GetCursor(int2 pos) => Frame.Contains(pos) ? "default" : null;

		public override bool HandleMouseInput(MouseInput mi)
		{
			var frame = Frame;
			if (OnSelect != null)
			{
				if (mi.Event != MouseInputEvent.Down || mi.Button != MouseButton.Left || !frame.Contains(mi.Location))
					return false;

				// The choice rebuilds the form, so not while the form is handling this click.
				Game.RunAfterTick(OnSelect);
				return true;
			}

			if (mi.Event == MouseInputEvent.Down && mi.Button == MouseButton.Left && frame.Contains(mi.Location) && TakeMouseFocus(mi))
				Picture.Strokes.Add(stroke = []);
			else if (!HasMouseFocus)
				return false;

			if (stroke != null)
			{
				var point = new Vector2(
					Math.Clamp((mi.Location.X - frame.X) * (float)Picture.Width / frame.Width, 0, Picture.Width - 1),
					Math.Clamp((mi.Location.Y - frame.Y) * (float)Picture.Height / frame.Height, 0, Picture.Height - 1));
				if (stroke.Count == 0 || stroke[^1] != point)
					stroke.Add(point);
			}

			if (mi.Event == MouseInputEvent.Up)
			{
				stroke = null;
				YieldMouseFocus(mi);
			}

			return true;
		}

		public override void Draw()
		{
			var frame = Frame;
			Game.Renderer.EnableAntialiasingFilter();
			WidgetUtils.DrawSprite(sprite, new Vector2(frame.X, frame.Y), new Vector2(frame.Width, frame.Height));
			Game.Renderer.DisableAntialiasingFilter();

			var scale = (float)frame.Width / Picture.Width;
			foreach (var line in Picture.Strokes)
				if (line.Count > 1)
					Game.Renderer.RgbaColorRenderer.DrawLine(line.Select(p => new Vector3(frame.X + p.X * scale, frame.Y + p.Y * scale, 0)),
						Math.Max(OnSelect == null ? 2 : 1, FeedbackPicture.PenWidth * scale), FeedbackPicture.Pen);

			if (OnSelect != null)
				Game.Renderer.RgbaColorRenderer.DrawRect(new Vector3(frame.Left, frame.Top, 0), new Vector3(frame.Right, frame.Bottom, 0), IsSelected() ? 2 : 1,
					IsSelected() ? LibrarySurfaceWidget.Amber : LibrarySurfaceWidget.LineColor);
		}

		public void DisposeSprite() => sprite.Sheet.Dispose();
	}

	/// <summary>A text box with several lines; the engine's own holds one.</summary>
	public sealed class FeedbackTextWidget : InputWidget
	{
		readonly LibrarySurfaceWidget surface;
		public string Text { get; private set; }
		public string Placeholder = "";
		public int MaxLength = 4000;
		public int TextSize = 24;
		public Action OnTextEdited = () => { };
		public Action OnEscape = () => { };

		/// <summary>Paste with no text on the clipboard: maybe a picture or files.</summary>
		public Action OnPasteFiles = () => { };
		int cursor, firstLine;
		int blink;

		public FeedbackTextWidget(LibrarySurfaceWidget surface, string text)
		{
			this.surface = surface;
			Text = text;
			cursor = text.Length;
		}

		int Margin => Math.Max(6, (int)(16 * surface.Scale));
		SpriteFont Font => surface.FontFor(TextSize);
		int LineHeight => Font.Measure("Ag").Y + Math.Max(2, (int)(6 * surface.Scale));
		int VisibleLines => Math.Max(1, (RenderBounds.Height - 2 * Margin) / LineHeight);

		/// <summary>Where each displayed line starts and ends in the text.</summary>
		List<(int Start, int End)> Lines()
		{
			var width = RenderBounds.Width - 2 * Margin;
			var lines = new List<(int, int)>();
			var start = 0;
			while (true)
			{
				var newline = Text.IndexOf('\n', start);
				var end = newline < 0 ? Text.Length : newline;
				while (Font.Measure(Text[start..end]).X > width)
				{
					// The longest part that fits, back to its last space when it has one.
					int low = 1, high = end - start;
					while (low < high)
					{
						var middle = (low + high + 1) / 2;
						if (Font.Measure(Text.Substring(start, middle)).X <= width)
							low = middle;
						else
							high = middle - 1;
					}

					var space = Text.LastIndexOf(' ', start + low - 1, low);
					var cut = space > start ? space + 1 : start + low;
					lines.Add((start, cut));
					start = cut;
				}

				lines.Add((start, end));
				if (newline < 0)
					return lines;

				start = newline + 1;
			}
		}

		int CursorLine(List<(int Start, int End)> lines) => lines.FindLastIndex(l => l.Start <= cursor);

		int At(List<(int Start, int End)> lines, int line, int x)
		{
			var (start, end) = lines[Math.Clamp(line, 0, lines.Count - 1)];
			var best = start;
			for (var i = start; i <= end; i++)
				if (Math.Abs(Font.Measure(Text[start..i]).X - x) < Math.Abs(Font.Measure(Text[start..best]).X - x))
					best = i;

			// The end of a wrapped line is the start of the next one.
			return line < lines.Count - 1 && best == lines[line + 1].Start ? best - 1 : best;
		}

		public override string GetCursor(int2 pos) => "default";

		public override bool HandleMouseInput(MouseInput mi)
		{
			if (mi.Event == MouseInputEvent.Scroll)
			{
				firstLine = Math.Clamp(firstLine - Math.Sign(mi.Delta.Y), 0, Math.Max(0, Lines().Count - VisibleLines));
				return true;
			}

			if (mi.Event != MouseInputEvent.Down || IsDisabled() || !TakeKeyboardFocus())
				return mi.Event == MouseInputEvent.Down;

			var lines = Lines();
			var line = Math.Clamp(firstLine + (mi.Location.Y - RenderBounds.Y - Margin) / LineHeight, 0, lines.Count - 1);
			cursor = At(lines, line, mi.Location.X - RenderBounds.X - Margin);
			blink = 0;
			return true;
		}

		public override bool HandleTextInput(string text)
		{
			if (!HasKeyboardFocus || IsDisabled())
				return false;

			Insert(text);
			return true;
		}

		void Insert(string text)
		{
			text = new string(text.Replace("\r\n", "\n").Replace('\t', ' ').Where(c => c == '\n' || !char.IsControl(c)).ToArray());
			text = text[..Math.Min(text.Length, MaxLength - Text.Length)];
			Text = Text.Insert(cursor, text);
			cursor += text.Length;
			Edited();
		}

		void Remove(int from, int to)
		{
			if (from >= to)
				return;

			Text = Text.Remove(from, to - from);
			cursor = from;
			Edited();
		}

		void Edited()
		{
			ShowCursor();
			OnTextEdited();
		}

		void ShowCursor()
		{
			blink = 0;
			var lines = Lines();
			firstLine = Math.Clamp(firstLine, Math.Max(0, CursorLine(lines) - VisibleLines + 1), CursorLine(lines));
		}

		int WordStart()
		{
			var i = cursor;
			while (i > 0 && char.IsWhiteSpace(Text[i - 1]))
				i--;
			while (i > 0 && !char.IsWhiteSpace(Text[i - 1]))
				i--;
			return i;
		}

		int WordEnd()
		{
			var i = cursor;
			while (i < Text.Length && char.IsWhiteSpace(Text[i]))
				i++;
			while (i < Text.Length && !char.IsWhiteSpace(Text[i]))
				i++;
			return i;
		}

		public override bool HandleKeyPress(KeyInput e)
		{
			if (!HasKeyboardFocus)
				return false;

			if (e.Event == KeyInputEvent.Up)
				return true;

			if (e.Key == Keycode.ESCAPE)
			{
				OnEscape();
				return true;
			}

			if (IsDisabled())
				return true;

			var mac = Platform.CurrentPlatform == PlatformType.OSX;
			var command = e.Modifiers.HasModifier(mac ? Modifiers.Meta : Modifiers.Ctrl);
			var byWord = e.Modifiers.HasModifier(mac ? Modifiers.Alt : Modifiers.Ctrl);
			var lines = Lines();
			var line = CursorLine(lines);
			var x = Font.Measure(Text[lines[line].Start..cursor]).X;
			switch (e.Key)
			{
				case Keycode.RETURN:
				case Keycode.KP_ENTER:
					Insert("\n");
					break;
				case Keycode.BACKSPACE:
					Remove(byWord ? WordStart() : Math.Max(0, cursor - 1), cursor);
					break;
				case Keycode.DELETE:
					Remove(cursor, byWord ? WordEnd() : Math.Min(Text.Length, cursor + 1));
					break;
				case Keycode.LEFT:
					cursor = byWord ? WordStart() : Math.Max(0, cursor - 1);
					ShowCursor();
					break;
				case Keycode.RIGHT:
					cursor = byWord ? WordEnd() : Math.Min(Text.Length, cursor + 1);
					ShowCursor();
					break;
				case Keycode.UP:
					cursor = line == 0 ? 0 : At(lines, line - 1, x);
					ShowCursor();
					break;
				case Keycode.DOWN:
					cursor = line == lines.Count - 1 ? Text.Length : At(lines, line + 1, x);
					ShowCursor();
					break;
				case Keycode.HOME:
					cursor = lines[line].Start;
					ShowCursor();
					break;
				case Keycode.END:
					cursor = At(lines, line, int.MaxValue / 2);
					ShowCursor();
					break;
				case Keycode.V when command:
					if (Game.Renderer.GetClipboardText() is { Length: > 0 } pasted)
						Insert(pasted);
					else
						OnPasteFiles();

					break;
			}

			return true;
		}

		public override void Tick() => blink = (blink + 1) % 20;

		public override void Draw()
		{
			var r = RenderBounds;
			var renderer = Game.Renderer.RgbaColorRenderer;
			renderer.FillRect(new Vector3(r.Left, r.Top, 0), new Vector3(r.Right, r.Bottom, 0), LibrarySurfaceWidget.Ink);
			renderer.DrawRect(new Vector3(r.Left, r.Top, 0), new Vector3(r.Right, r.Bottom, 0), 1,
				HasKeyboardFocus ? LibrarySurfaceWidget.Amber : LibrarySurfaceWidget.LineColor);

			if (Text.Length == 0)
				Font.DrawText(WidgetUtils.WrapText(Placeholder, r.Width - 2 * Margin, Font), new Vector2(r.X + Margin, r.Y + Margin), LibrarySurfaceWidget.Muted);

			var lines = Lines();
			var cursorLine = CursorLine(lines);
			for (var i = firstLine; i < Math.Min(lines.Count, firstLine + VisibleLines); i++)
			{
				var y = r.Y + Margin + (i - firstLine) * LineHeight;
				Font.DrawText(Text[lines[i].Start..lines[i].End], new Vector2(r.X + Margin, y), LibrarySurfaceWidget.Cream);
				if (i == cursorLine && HasKeyboardFocus && blink < 10)
				{
					var x = r.X + Margin + Font.Measure(Text[lines[i].Start..cursor]).X + 1;
					renderer.FillRect(new Vector3(x, y, 0), new Vector3(x + 2, y + LineHeight - 4, 0), LibrarySurfaceWidget.Cream);
				}
			}
		}
	}
}
