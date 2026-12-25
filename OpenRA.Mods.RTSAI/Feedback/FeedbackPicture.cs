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
using System.IO;
using System.Numerics;
using OpenRA.FileFormats;
using OpenRA.Graphics;
using OpenRA.Primitives;

namespace OpenRA.Mods.RTSAI.Feedback
{
	/// <summary>The screenshot of a report and the lines the player drew on it, in the picture's own pixels.</summary>
	public sealed class FeedbackPicture
	{
		const int MaxWidth = 1280, MaxHeight = 720;
		public const float PenWidth = 5;
		public static readonly Color Pen = Color.FromArgb(255, 255, 59, 48);

		readonly byte[] pixels;
		public readonly int Width, Height;
		public readonly List<List<Vector2>> Strokes = [];

		FeedbackPicture(byte[] pixels, int width, int height)
		{
			this.pixels = pixels;
			Width = width;
			Height = height;
		}

		/// <summary>The screen as last drawn. Game thread only.</summary>
		public static FeedbackPicture Capture() =>
			From(Game.Renderer.CaptureScreenshot(out _, out _, int.MaxValue, int.MaxValue));

		/// <summary>A picture to draw on, no larger than the inbox needs. Throws InvalidDataException for a PNG the game can't read.</summary>
		public static FeedbackPicture From(byte[] file)
		{
			var full = new Png(new MemoryStream(file));
			if (full.Type != SpriteFrameType.Rgba32 && full.Type != SpriteFrameType.Rgb24)
				throw new InvalidDataException("Not a full-color PNG.");

			var width = full.Width;
			var height = full.Height;
			var stride = full.PixelStride;
			var scale = Math.Min(1f, Math.Min((float)MaxWidth / width, (float)MaxHeight / height));
			var w = Math.Max(1, (int)(width * scale));
			var h = Math.Max(1, (int)(height * scale));

			// Averages the pixels each one stands for, so small interface text stays readable.
			var pixels = new byte[4 * w * h];
			for (var y = 0; y < h; y++)
			{
				var top = y * height / h;
				var bottom = Math.Max(top + 1, (y + 1) * height / h);
				for (var x = 0; x < w; x++)
				{
					var left = x * width / w;
					var right = Math.Max(left + 1, (x + 1) * width / w);
					var count = (bottom - top) * (right - left);
					for (var c = 0; c < 3; c++)
					{
						var sum = 0;
						for (var sy = top; sy < bottom; sy++)
							for (var sx = left; sx < right; sx++)
								sum += full.Data[stride * (sy * width + sx) + c];

						// Without the two lowest bits, which nobody sees, the PNG is much smaller.
						pixels[4 * (y * w + x) + c] = (byte)(sum / count & 0xFC);
					}

					pixels[4 * (y * w + x) + 3] = 255;
				}
			}

			return new FeedbackPicture(pixels, w, h);
		}

		public Sprite CreateSprite()
		{
			var sheet = new Sheet(SheetType.BGRA, new Size(Width, Height).NextPowerOf2());
			var sprite = new Sprite(sheet, new Rectangle(0, 0, Width, Height), TextureChannel.RGBA);
			OpenRA.Graphics.Util.FastCopyIntoSprite(sprite, new Png(pixels, SpriteFrameType.Rgba32, Width, Height));
			sheet.CommitBufferedData(sprite.Bounds);
			return sprite;
		}

		/// <summary>The picture with its lines, as a PNG.</summary>
		public byte[] Encode()
		{
			var marked = (byte[])pixels.Clone();
			foreach (var stroke in Strokes)
				for (var i = 0; i < stroke.Count; i++)
					DrawSegment(marked, stroke[Math.Max(0, i - 1)], stroke[i]);

			return new Png(marked, SpriteFrameType.Rgba32, Width, Height).Save();
		}

		void DrawSegment(byte[] target, Vector2 from, Vector2 to)
		{
			const float Radius = PenWidth / 2;
			var x0 = Math.Max(0, (int)(Math.Min(from.X, to.X) - Radius));
			var x1 = Math.Min(Width - 1, (int)(Math.Max(from.X, to.X) + Radius));
			var y0 = Math.Max(0, (int)(Math.Min(from.Y, to.Y) - Radius));
			var y1 = Math.Min(Height - 1, (int)(Math.Max(from.Y, to.Y) + Radius));
			var line = to - from;
			var length = line.LengthSquared();
			for (var y = y0; y <= y1; y++)
			{
				for (var x = x0; x <= x1; x++)
				{
					var p = new Vector2(x, y);
					var t = length == 0 ? 0 : Math.Clamp(Vector2.Dot(p - from, line) / length, 0, 1);
					if (Vector2.DistanceSquared(p, from + t * line) > Radius * Radius)
						continue;

					var i = 4 * (y * Width + x);
					target[i] = Pen.R;
					target[i + 1] = Pen.G;
					target[i + 2] = Pen.B;
				}
			}
		}
	}
}
