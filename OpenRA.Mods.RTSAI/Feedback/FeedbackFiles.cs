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
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using OpenRA.FileFormats;
using OpenRA.Graphics;

namespace OpenRA.Mods.RTSAI.Feedback
{
	/// <summary>A file the player added. Images, video, audio and plain text, like the web game's.</summary>
	public sealed record FeedbackFile(byte[] Bytes, string Name, string ContentType)
	{
		public const int MaxBytes = 10 * 1024 * 1024;

		// RTSAI-Web lib/feedback.ts and firestore.rules hold the full list; one type for each extension is enough here.
		static readonly Dictionary<string, string> Types = new(StringComparer.OrdinalIgnoreCase)
		{
			{ "png", "image/png" }, { "jpg", "image/jpeg" }, { "jpeg", "image/jpeg" }, { "webp", "image/webp" }, { "gif", "image/gif" },
			{ "webm", "video/webm" }, { "mp4", "video/mp4" }, { "m4v", "video/mp4" }, { "mov", "video/quicktime" },
			{ "ogg", "audio/ogg" }, { "oga", "audio/ogg" }, { "opus", "audio/ogg" }, { "mp3", "audio/mpeg" }, { "m4a", "audio/mp4" },
			{ "aac", "audio/aac" }, { "wav", "audio/wav" },
			{ "txt", "text/plain" }, { "log", "text/plain" }, { "md", "text/markdown" }, { "csv", "text/csv" }, { "json", "application/json" },
		};

		public static IEnumerable<string> Extensions => Types.Keys;

		public string Size => Bytes.Length < 1024 * 1024 ? $"{Math.Max(1, Bytes.Length / 1024)} KB" : $"{Bytes.Length / (1024 * 1024f):0.0} MB";

		/// <summary>Reads a file, or says in the player's words why it can't come along.</summary>
		public static FeedbackFile Read(string path)
		{
			var name = Path.GetFileName(path);
			if (!Types.TryGetValue(Path.GetExtension(name).TrimStart('.'), out var type))
				throw new FeedbackException($"{Short(name)} can't be attached: images, video, audio and text files only.");

			try
			{
				var info = new FileInfo(path);
				if (info.Length > MaxBytes)
					throw new FeedbackException($"{Short(name)} is over 10 MB.");

				if (info.Length == 0)
					throw new FeedbackException($"{Short(name)} is empty.");

				if (name.Length > 120)
					name = name[..80] + Path.GetExtension(name);

				return new FeedbackFile(File.ReadAllBytes(path), name, type);
			}
			catch (Exception e) when (e is IOException or UnauthorizedAccessException)
			{
				throw new FeedbackException($"{Short(name)} couldn't be read.", e);
			}
		}

		static string Short(string name) => name.Length <= 40 ? name : name[..39] + "…";
	}

	/// <summary>The ways files get in: the system's file window, a drop on the game's window, and the clipboard.</summary>
	public static class FeedbackFiles
	{
		const uint DropFileEvent = 0x1000;

		// Finder puts one item on the clipboard for each copied file.
		const string MacCopiedFiles = "ObjC.import('AppKit');"
			+ "$.NSPasteboard.generalPasteboard.pasteboardItems.js.map(i => i.stringForType('public.file-url')).filter(u => !u.isNil())"
			+ ".map(u => $.NSURL.URLWithString(u).filePathURL.path.js).join('\\n')";

		[UnmanagedFunctionPointer(CallingConvention.Cdecl)]
		delegate int EventWatch(IntPtr userData, IntPtr sdlEvent);

		[DllImport("SDL2", CallingConvention = CallingConvention.Cdecl)]
		static extern void SDL_AddEventWatch(EventWatch watch, IntPtr userData);

		[DllImport("SDL2", CallingConvention = CallingConvention.Cdecl)]
		static extern byte SDL_EventState(uint type, int state);

		static readonly ConcurrentQueue<string> Drops = new();

		// Kept here because the library holds on to it for as long as the game runs.
		static EventWatch watch;

		/// <summary>The engine's window ignores dropped files, so the feedback form listens for them itself.</summary>
		public static void ListenForDrops()
		{
			Drops.Clear();
			if (watch != null)
				return;

			watch = (_, sdlEvent) =>
			{
				if ((uint)Marshal.ReadInt32(sdlEvent) == DropFileEvent && Marshal.ReadIntPtr(sdlEvent, 8) is var file && file != IntPtr.Zero)
					Drops.Enqueue(Marshal.PtrToStringUTF8(file));

				return 0;
			};

			SDL_EventState(DropFileEvent, 1);
			SDL_AddEventWatch(watch, IntPtr.Zero);
		}

		public static bool TryTakeDrop(out string path) => Drops.TryDequeue(out path);

		/// <summary>The system's own window for choosing files. Empty when the player cancels, null when there is none.</summary>
		public static Task<string[]> Choose()
		{
			if (OperatingSystem.IsWindows())
				return ChooseOnWindows(GetActiveWindow());

			return Task.Run(() =>
			{
				if (OperatingSystem.IsMacOS())
					return Lines(Run("/usr/bin/osascript", "-e", "tell me to activate",
						"-e", "set picked to choose file with prompt \"Attach to your report\" of type " +
						"{\"public.image\", \"public.movie\", \"public.audio\", \"public.text\", \"public.json\"} with multiple selections allowed",
						"-e", "set paths to \"\"", "-e", "repeat with f in picked", "-e", "set paths to paths & POSIX path of f & linefeed", "-e", "end repeat", "-e", "paths"));

				return Lines(Run("zenity", "--file-selection", "--multiple", "--separator=\n", "--title=Attach to your report")
					?? Run("kdialog", "--multiple", "--separate-output", "--getopenfilename", "."));
			});
		}

		/// <summary>
		/// Files or a picture on the clipboard. When there is text as well, only copied files count: Finder adds their names as
		/// text, while a word processor adds a picture of the text.
		/// </summary>
		public static Task<(string[] Paths, byte[] Png)> Paste(bool hasText)
		{
			if (hasText && !OperatingSystem.IsMacOS())
				return Task.FromResult<(string[], byte[])>(([], null));

			if (OperatingSystem.IsWindows())
				return Task.FromResult(PasteOnWindows());

			return Task.Run(() =>
			{
				if (!OperatingSystem.IsMacOS())
					return ([], RunForBytes("wl-paste", "--type", "image/png") ?? RunForBytes("xclip", "-selection", "clipboard", "-t", "image/png", "-o"));

				if (Lines(Run("/usr/bin/osascript", "-l", "JavaScript", "-e", MacCopiedFiles)) is { Length: > 0 } files)
					return (files, null);

				if (hasText)
					return ([], null);

				var file = Path.Combine(Path.GetTempPath(), $"rtsai-paste-{Guid.NewGuid():N}.png");
				try
				{
					Run("/usr/bin/osascript", "-e", "set pic to the clipboard as «class PNGf»",
						"-e", $"set f to open for access POSIX file \"{file}\" with write permission", "-e", "write pic to f", "-e", "close access f");
					return (Array.Empty<string>(), File.Exists(file) ? File.ReadAllBytes(file) : null);
				}
				finally
				{
					File.Delete(file);
				}
			});
		}

		static string[] Lines(string output) => output?.Split('\n', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries);

		static string Run(string program, params string[] arguments) =>
			RunForBytes(program, arguments) is { } output ? Encoding.UTF8.GetString(output) : null;

		/// <summary>What a program printed; null when it is not installed.</summary>
		static byte[] RunForBytes(string program, params string[] arguments)
		{
			try
			{
				using var process = Process.Start(new ProcessStartInfo(program, arguments) { UseShellExecute = false, RedirectStandardOutput = true });
				using var output = new MemoryStream();
				process.StandardOutput.BaseStream.CopyTo(output);
				process.WaitForExit();
				return output.ToArray();
			}
			catch (Exception e) when (e is System.ComponentModel.Win32Exception or IOException)
			{
				return null;
			}
		}

		[StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
		struct OpenFileName
		{
			public int StructSize;
			public IntPtr Owner, Instance;
			public string Filter;
			public IntPtr CustomFilter;
			public int CustomFilterSize, FilterIndex;
			public IntPtr File;
			public int FileSize;
			public IntPtr FileTitle;
			public int FileTitleSize;
			public string InitialDirectory, Title;
			public int Flags;
			public short FileOffset, FileExtension;
			public string DefaultExtension;
			public IntPtr CustomData, Hook;
			public string TemplateName;
			public IntPtr Reserved;
			public int Reserved2, FlagsEx;
		}

		[DllImport("comdlg32.dll", CharSet = CharSet.Unicode, EntryPoint = "GetOpenFileNameW")]
		static extern bool GetOpenFileName(ref OpenFileName options);

		[DllImport("user32.dll")]
		static extern IntPtr GetActiveWindow();

		[DllImport("user32.dll")]
		static extern bool OpenClipboard(IntPtr owner);

		[DllImport("user32.dll")]
		static extern bool CloseClipboard();

		[DllImport("user32.dll")]
		static extern IntPtr GetClipboardData(uint format);

		[DllImport("user32.dll", CharSet = CharSet.Unicode)]
		static extern uint RegisterClipboardFormatW(string name);

		[DllImport("kernel32.dll")]
		static extern IntPtr GlobalLock(IntPtr memory);

		[DllImport("kernel32.dll")]
		static extern bool GlobalUnlock(IntPtr memory);

		[DllImport("kernel32.dll")]
		static extern UIntPtr GlobalSize(IntPtr memory);

		[DllImport("shell32.dll", CharSet = CharSet.Unicode)]
		static extern uint DragQueryFileW(IntPtr drop, uint index, char[] file, uint length);

		static Task<string[]> ChooseOnWindows(IntPtr owner)
		{
			// The file window needs a thread of its own kind, and the game keeps drawing behind it.
			var chosen = new TaskCompletionSource<string[]>();
			var thread = new Thread(() =>
			{
				const int MultiSelect = 0x200, FileMustExist = 0x1000, Explorer = 0x80000, KeepDirectory = 0x8, HideReadOnly = 0x4;
				const int Characters = 32768;
				var buffer = Marshal.AllocHGlobal(Characters * 2);
				try
				{
					Marshal.WriteInt32(buffer, 0);
					var options = new OpenFileName
					{
						StructSize = Marshal.SizeOf<OpenFileName>(),
						Owner = owner,
						File = buffer,
						FileSize = Characters,
						Title = "Attach to your report",

						// Only the first time: Windows then remembers the player's last folder.
						InitialDirectory = Environment.GetFolderPath(Environment.SpecialFolder.MyPictures),
						Filter = "Images, video, audio and text\0" + string.Join(";", FeedbackFile.Extensions.Select(e => "*." + e)) + "\0\0",
						Flags = MultiSelect | FileMustExist | Explorer | KeepDirectory | HideReadOnly,
					};

					// One file is its path; several are their folder and then each name.
					var parts = GetOpenFileName(ref options) ? Marshal.PtrToStringUni(buffer, Characters).Split("\0\0")[0].Split('\0') : [];
					chosen.SetResult(parts.Length < 2 ? parts : parts.Skip(1).Select(name => Path.Combine(parts[0], name)).ToArray());
				}
				catch (Exception e)
				{
					chosen.SetException(e);
				}
				finally
				{
					Marshal.FreeHGlobal(buffer);
				}
			})
			{
				IsBackground = true
			};

			if (OperatingSystem.IsWindows())
				thread.SetApartmentState(ApartmentState.STA);

			thread.Start();
			return chosen.Task;
		}

		static (string[] Paths, byte[] Png) PasteOnWindows()
		{
			const uint DeviceIndependentBitmap = 8, FileList = 15;
			if (!OpenClipboard(GetActiveWindow()))
				return ([], null);

			try
			{
				if (GetClipboardData(FileList) is var drop && drop != IntPtr.Zero)
				{
					var paths = new string[DragQueryFileW(drop, uint.MaxValue, null, 0)];
					for (var i = 0u; i < paths.Length; i++)
					{
						var name = new char[DragQueryFileW(drop, i, null, 0) + 1];
						paths[i] = new string(name, 0, (int)DragQueryFileW(drop, i, name, (uint)name.Length));
					}

					return (paths, null);
				}

				return ([], ClipboardBytes(RegisterClipboardFormatW("PNG")) ?? BitmapToPng(ClipboardBytes(DeviceIndependentBitmap)));
			}
			finally
			{
				CloseClipboard();
			}
		}

		static byte[] ClipboardBytes(uint format)
		{
			var memory = GetClipboardData(format);
			var data = memory == IntPtr.Zero ? IntPtr.Zero : GlobalLock(memory);
			if (data == IntPtr.Zero)
				return null;

			try
			{
				var bytes = new byte[(int)GlobalSize(memory)];
				Marshal.Copy(data, bytes, 0, bytes.Length);
				return bytes;
			}
			finally
			{
				GlobalUnlock(memory);
			}
		}

		/// <summary>A Windows clipboard bitmap (24 or 32 bits, as every screenshot tool leaves it) as a PNG; null for others.</summary>
		public static byte[] BitmapToPng(byte[] bitmap)
		{
			const int Plain = 0, WithMasks = 3;
			if (bitmap == null || bitmap.Length < 40)
				return null;

			var header = BitConverter.ToInt32(bitmap, 0);
			var width = BitConverter.ToInt32(bitmap, 4);
			var height = BitConverter.ToInt32(bitmap, 8);
			var bits = BitConverter.ToInt16(bitmap, 14);
			var compression = BitConverter.ToInt32(bitmap, 16);
			var rows = Math.Abs(height);
			if (width is < 1 or > 16384 || rows is < 1 or > 16384 || bits is not (24 or 32) || compression is not (Plain or WithMasks))
				return null;

			var stride = (width * bits / 8 + 3) & ~3;
			var start = header + (header == 40 && compression == WithMasks ? 12 : 0);
			if (bitmap.Length < start + (long)stride * rows)
				return null;

			var pixels = new byte[4 * width * rows];
			for (var y = 0; y < rows; y++)
			{
				// Rows are stored from the bottom up unless the height is negative.
				var row = start + stride * (height > 0 ? rows - 1 - y : y);
				for (var x = 0; x < width; x++)
				{
					var from = row + x * bits / 8;
					var to = 4 * (y * width + x);
					pixels[to] = bitmap[from + 2];
					pixels[to + 1] = bitmap[from + 1];
					pixels[to + 2] = bitmap[from];
					pixels[to + 3] = 255;
				}
			}

			return new Png(pixels, SpriteFrameType.Rgba32, width, rows).Save();
		}
	}
}
