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
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;
using OpenRA.Mods.RTSAI.Feedback;
using OpenRA.Mods.RTSAI.Library;
using OpenRA.Mods.RTSAI.Widgets.Logic;
using OpenRA.Primitives;
using OpenRA.Widgets;

namespace OpenRA.Mods.RTSAI.Widgets
{
	/// <summary>
	/// The web game's feedback dialog (RTSAI-WebGame web/src/ui/Feedback.tsx) in the desktop game: the screen the player
	/// was on, with room to draw on it, their words, a voice note, files, a topic and a rating, sent to the same private
	/// inbox. Everything is kept until it is sent, also when the dialog is closed.
	/// </summary>
	public sealed class FeedbackDialog
	{
		const int MinimumLength = 10, MaxPictures = 4, MaxFiles = 6;

		// The form's column on the 1920x1080 surface.
		const int Left = 460, Width = 1000, Right = Left + Width, PicturesTop = 172;
		static readonly string[] Categories = ["Bug", "Gameplay", "UI/UX", "Feature Request", "AI Companion", "General"];

		static FeedbackDialog current;
		static string draftText = "", draftCategory;
		static int draftRating;
		static readonly List<FeedbackPicture> DraftPictures = [];
		static readonly List<FeedbackFile> DraftFiles = [];
		static FeedbackVoice draftVoice;

		// The picture taken when the form opened, until the player draws on it.
		static FeedbackPicture openingPicture;

		readonly ModData modData;
		readonly LibrarySurfaceWidget surface = new() { Id = "RTSAI_FEEDBACK", Overlay = true };
		readonly FeedbackReport report;
		readonly List<(string Label, string Value)> context;
		readonly World pausedWorld;
		readonly bool inMatch;

		FeedbackTextWidget text;
		FeedbackPictureWidget picture;
		FeedbackPicture selected;
		readonly List<FeedbackPictureWidget> thumbnails = [];
		VoiceRecorder recorder;
		VoicePlayback playback;
		CancellationTokenSource work;
		string progress = "", error = "", receipt;
		bool topicsOpen, capturing, choosing;

		public static bool IsOpen => current != null;

		public static void Open(ModData modData, FeedbackPicture screenshot)
		{
			if (current != null)
				return;

			// A new look at the screen replaces the last one, unless the player drew on that.
			if (screenshot != null)
			{
				if (openingPicture is { Strokes.Count: 0 })
					DraftPictures.Remove(openingPicture);

				if (DraftPictures.Count < MaxPictures)
				{
					DraftPictures.Insert(0, screenshot);
					openingPicture = screenshot;
				}
			}

			current = new FeedbackDialog(modData);
			Raise();
			current.RunLiveCheck();
		}

		/// <summary>Live checks (docs/feedback.md) fill in and send a report without a hand on the mouse.</summary>
		void RunLiveCheck()
		{
			var note = Environment.GetEnvironmentVariable("RTSAI_TEST_FEEDBACK_NOTE");
			if (string.IsNullOrEmpty(note))
				return;

			draftText = note;
			Build();
			foreach (var path in (Environment.GetEnvironmentVariable("RTSAI_TEST_FEEDBACK_FILES") ?? "").Split('|', StringSplitOptions.RemoveEmptyEntries))
				AddFile(path);

			var seconds = int.TryParse(Environment.GetEnvironmentVariable("RTSAI_TEST_FEEDBACK_VOICE"), out var s) ? s : 0;
			if (seconds > 0)
				Record();

			Game.RunAfterDelay(2000 + seconds * 1000, () =>
			{
				if (current != this || Busy)
					return;

				StopRecording();
				Send();
			});
		}

		internal static void Raise()
		{
			if (current != null)
				FeedbackLauncherWidget.Raise(current.surface);
		}

		/// <summary>Another game was started in this window: its screen is new, the player's draft is not.</summary>
		internal static void Reset()
		{
			current?.work?.Cancel();
			current?.StopSound();
			current = null;
		}

		FeedbackDialog(ModData modData)
		{
			this.modData = modData;
			var site = FeedbackSite.Load(modData);
			report = new FeedbackReport(site, new FeedbackAccount(site));

			var world = Game.OrderManager?.World;
			inMatch = world != null && world.Type == WorldType.Regular;
			context = Context(modData, world, inMatch);
			draftCategory ??= inMatch ? "Gameplay" : "General";

			// Writing in the middle of a battle: a game with no other people in it waits.
			if (inMatch && !world.IsReplay && !world.Paused && world.LobbyInfo.NonBotClients.Count() == 1)
			{
				pausedWorld = world;
				world.SetPauseState(true);
			}

			surface.OnBack = Close;
			surface.OnTick = Tick;
			surface.IsVisible = () => !capturing;
			selected = DraftPictures.FirstOrDefault();
			FeedbackFiles.ListenForDrops();
			Build();
		}

		/// <summary>The issue's facts, like the web game's: which game, match and moment. No names or addresses.</summary>
		static List<(string Label, string Value)> Context(ModData modData, World world, bool inMatch)
		{
			var facts = new List<(string, string)>
			{
				("Game", $"RTS AI desktop, {NativeGameLibrary.Name(modData.Manifest.Id)} ({modData.Manifest.Id})"),
				("Version", RTSAIVersionLabelLogic.VersionText(modData.Manifest.Metadata.Version)),
				("Build", RTSAIVersionLabelLogic.BuildStamp() ?? "unknown"),
				("System", $"{RuntimeInformation.OSDescription} {RuntimeInformation.ProcessArchitecture}"),
			};

			if (inMatch)
			{
				var kind = world.IsReplay ? "Replay" : world.LobbyInfo.NonBotClients.Count() > 1 ? "Multiplayer"
					: world.Map.Visibility.HasFlag(MapVisibility.MissionSelector) ? "Campaign" : "Skirmish";
				facts.Add(("Match", $"{kind} on {world.Map.Title}"));
				facts.Add(("Tick", world.WorldTick.ToString(System.Globalization.CultureInfo.InvariantCulture)));
				if (world.LocalPlayer != null)
					facts.Add(("Playing as", world.LocalPlayer.Faction.InternalName));
			}
			else
				facts.Add(("Screen", world != null && world.Type == WorldType.Editor ? "Map editor" : "Menus"));

			return facts;
		}

		bool Busy => work != null;

		void Build()
		{
			surface.Clear();
			DisposePictures();
			text = null;
			surface.RenderContent = receipt == null ? DrawForm : DrawThanks;

			if (receipt != null)
			{
				surface.Button(modData, "FEEDBACK_DONE", "Back to the game", 760, 620, 400, 68, Close, true);
				return;
			}

			Add("FEEDBACK_CLOSE", "", Right - 56, 92, 56, 56, Close, FeedbackIcon.Cross);
			BuildPictures();

			text = new FeedbackTextWidget(surface, draftText)
			{
				Id = "FEEDBACK_TEXT",
				Placeholder = inMatch ? "What happened on the battlefield, or what would make it better?" : "What happened, or what would make it better?",
				IsDisabled = () => Busy,
				OnEscape = Close,
				OnPaste = Paste,
			};
			text.OnTextEdited = () => { draftText = text.Text; error = ""; };
			surface.Place(text, Left, TextTop, Width, ToolsTop - 18 - TextTop);

			var screenshot = Add("FEEDBACK_SCREENSHOT", "Screenshot", Left, ToolsTop, 200, 52, TakeScreenshot, FeedbackIcon.Camera);
			screenshot.IsDisabled = () => Busy || DraftPictures.Count >= MaxPictures;
			BuildVoice();
			BuildFiles();

			for (var i = 1; i <= 5; i++)
			{
				var rating = i;
				var star = Add("FEEDBACK_RATING_" + i, "", Left + 300 + (i - 1) * 54, 910, 50, 60,
					() => draftRating = draftRating == rating ? 0 : rating, FeedbackIcon.Star);
				star.Flat = true;
				star.IsHighlighted = () => rating <= draftRating;
			}

			var send = surface.Button(modData, "FEEDBACK_SEND", "Send", Right - 280, 910, 280, 60, Send, true);
			send.IsVisible = () => !Busy;
			send.IsDisabled = () => draftText.Trim().Length < MinimumLength || recorder != null;
			var stop = surface.Button(modData, "FEEDBACK_STOP", "Cancel", Right - 280, 910, 280, 60, () => work?.Cancel());
			stop.IsVisible = () => Busy;

			// Last, so the open list lies over everything else.
			Add("FEEDBACK_TOPIC", "", Left, 910, 270, 60, () => { topicsOpen = !topicsOpen; Build(); }, FeedbackIcon.Chevron).GetText = () => draftCategory;
			if (topicsOpen)
				for (var i = 0; i < Categories.Length; i++)
				{
					var category = Categories[i];
					var topic = Add("FEEDBACK_TOPIC_" + i, category, Left, 904 - (Categories.Length - i) * 50, 270, 50,
						() => { draftCategory = category; topicsOpen = false; Build(); });
					topic.IsHighlighted = () => draftCategory == category;
				}

			text.TakeKeyboardFocus();
		}

		// Attached files take their rows from the picture's height.
		static int FileRows => (DraftFiles.Count + 2) / 3;
		static int ToolsTop => 768 - FileRows * 48;
		static int TextTop => DraftPictures.Count == 0 ? PicturesTop : ToolsTop - 168;

		FeedbackActionWidget Add(string id, string label, int x, int y, int width, int height, Action action, FeedbackIcon icon = FeedbackIcon.None)
		{
			var button = new FeedbackActionWidget(modData)
			{
				Id = id,
				Surface = surface,
				Icon = icon,
				GetText = () => label,
				OnClick = action,
				IsDisabled = () => Busy
			};

			surface.Place(button, x, y, width, height);
			return button;
		}

		void BuildPictures()
		{
			if (DraftPictures.Count == 0)
				return;

			if (!DraftPictures.Contains(selected))
				selected = DraftPictures[0];

			var height = TextTop - 18 - PicturesTop;
			var several = DraftPictures.Count > 1;
			var width = several ? Width - 190 : Width;
			picture = new FeedbackPictureWidget(selected);
			surface.Place(picture, Left, PicturesTop, width, height);
			Add("FEEDBACK_REMOVE", "", Left + width - 54, PicturesTop + 10, 44, 44,
				() => { DraftPictures.Remove(selected); Build(); }, FeedbackIcon.Cross);
			var undo = Add("FEEDBACK_UNDO", "Undo drawing", Left + 10, PicturesTop + height - 54, 180, 44,
				() => selected.Strokes.RemoveAt(selected.Strokes.Count - 1));
			undo.TextSize = 20;
			undo.IsVisible = () => !Busy && selected.Strokes.Count > 0;

			if (!several)
				return;

			var each = (height - 30) / MaxPictures;
			for (var i = 0; i < DraftPictures.Count; i++)
			{
				var shown = DraftPictures[i];
				var thumbnail = new FeedbackPictureWidget(shown) { OnSelect = () => { selected = shown; Build(); }, IsSelected = () => shown == selected };
				thumbnails.Add(thumbnail);
				surface.Place(thumbnail, Right - 176, PicturesTop + i * (each + 10), 176, each);
			}
		}

		void BuildVoice()
		{
			if (recorder != null)
			{
				Add("FEEDBACK_VOICE_STOP", "Stop", Right - 110, ToolsTop, 110, 52, StopRecording);
				return;
			}

			if (draftVoice == null)
			{
				Add("FEEDBACK_VOICE", "Voice note", Left + 216, ToolsTop, 200, 52, Record, FeedbackIcon.Microphone);
				return;
			}

			var play = Add("FEEDBACK_VOICE_PLAY", "", Left + 216, ToolsTop, 110, 52, TogglePlayback);
			play.GetText = () => playback == null ? "Play" : "Stop";
			Add("FEEDBACK_VOICE_REMOVE", "", Right - 52, ToolsTop, 52, 52, () => { StopSound(); draftVoice = null; Build(); }, FeedbackIcon.Cross);
		}

		void BuildFiles()
		{
			for (var i = 0; i < DraftFiles.Count; i++)
			{
				var file = DraftFiles[i];
				Add("FEEDBACK_FILE_REMOVE_" + i, "", Left + i % 3 * 337 + 286, ToolsTop + 66 + i / 3 * 48, 40, 40,
					() => { DraftFiles.Remove(file); Build(); }, FeedbackIcon.Cross);
			}

			var attach = Add("FEEDBACK_ATTACH", "Drop or paste files, or click to attach (10 MB)", Left, 834, Width, 52, ChooseFiles, FeedbackIcon.Clip);
			attach.Dashed = true;
			attach.TextSize = 22;
			attach.IsDisabled = () => Busy || choosing;
		}

		void Tick()
		{
			while (FeedbackFiles.TryTakeDrop(out var path))
				if (!Busy && receipt == null)
					AddFile(path);

			recorder?.Poll();
			if (recorder is { Full: true })
				StopRecording();

			if (playback is { Finished: true })
				StopSound();
		}

		void TakeScreenshot()
		{
			// A few frames without the form, so the picture shows the game.
			capturing = true;
			Game.RunAfterDelay(120, () =>
			{
				try
				{
					AddPicture(FeedbackPicture.Capture());
				}
				catch (Exception e)
				{
					Log.Write("debug", "The feedback screenshot failed: " + e);
					error = "The screen couldn't be captured.";
				}

				capturing = false;
				if (current == this)
					Build();
			});
		}

		void AddPicture(FeedbackPicture added)
		{
			DraftPictures.Add(added);
			selected = added;
		}

		void AddFile(string path)
		{
			try
			{
				AddFile(FeedbackFile.Read(path));
			}
			catch (FeedbackException e)
			{
				error = e.Message;
			}

			Build();
		}

		void AddFile(FeedbackFile file)
		{
			error = "";
			if (file.ContentType == "image/png" && DraftPictures.Count < MaxPictures)
			{
				try
				{
					AddPicture(FeedbackPicture.From(file.Bytes));
					return;
				}
				catch (Exception e) when (e is InvalidDataException or EndOfStreamException or OverflowException or IndexOutOfRangeException or ArgumentException)
				{
					// A PNG of a kind the game can't draw goes along as a file.
					Log.Write("debug", "An attached picture could not be shown: " + e.Message);
				}
			}

			if (DraftFiles.Count >= MaxFiles)
				error = $"Up to {MaxFiles} files per report.";
			else
				DraftFiles.Add(file);
		}

		void ChooseFiles()
		{
			choosing = true;
			WhenDone(FeedbackFiles.Choose(), paths =>
			{
				if (paths == null)
					error = "No file window here. Drop the file onto the game instead.";
				else
					foreach (var path in paths)
						AddFile(path);
			});
		}

		void Paste(string words)
		{
			WhenDone(FeedbackFiles.Paste(!string.IsNullOrEmpty(words)), pasted =>
			{
				if (pasted.Paths.Length == 0 && !string.IsNullOrEmpty(words))
				{
					text.Insert(words);
					return;
				}

				foreach (var path in pasted.Paths)
					AddFile(path);

				if (pasted.Png is { Length: > 0 and <= FeedbackFile.MaxBytes })
				{
					AddFile(new FeedbackFile(pasted.Png, "pasted.png", "image/png"));
					Build();
				}
			});
		}

		/// <summary>Back on the game's thread, and only while this form is still open.</summary>
		void WhenDone<T>(Task<T> task, Action<T> then)
		{
			task.ContinueWith(done => Game.RunAfterTick(() =>
			{
				choosing = false;
				if (done.IsFaulted)
					Log.Write("debug", "Attaching failed: " + done.Exception);

				if (current != this || Busy || receipt != null)
					return;

				if (done.IsFaulted)
					error = "The file couldn't be attached. Drop it onto the game instead.";
				else
					then(done.Result);
			}), TaskScheduler.Default);
		}

		void Record()
		{
			error = "";
			StopSound();
			try
			{
				recorder = new VoiceRecorder();
			}
			catch (Exception e) when (e is InvalidOperationException or DllNotFoundException or EntryPointNotFoundException)
			{
				Log.Write("debug", "Recording failed: " + e.Message);
				error = "No microphone was found. Check that one is connected and that the game may use it.";
			}

			Build();
		}

		void StopRecording()
		{
			if (recorder == null)
				return;

			var silent = recorder.Silent;
			var note = recorder.Stop();
			recorder = null;
			silent |= note == null;
			if (silent)
				error = "The microphone gave no sound. Check that the game may use it in your system's privacy settings.";
			else
				draftVoice = note;

			Build();
		}

		void TogglePlayback()
		{
			if (playback != null)
			{
				StopSound();
				return;
			}

			try
			{
				playback = new VoicePlayback(draftVoice);
			}
			catch (InvalidOperationException e)
			{
				Log.Write("debug", "Playing the voice note failed: " + e.Message);
				error = "The voice note couldn't be played here. It is still attached.";
			}
		}

		void StopSound()
		{
			recorder?.Dispose();
			recorder = null;
			playback?.Dispose();
			playback = null;
		}

		void DisposePictures()
		{
			picture?.DisposeSprite();
			picture = null;
			foreach (var thumbnail in thumbnails)
				thumbnail.DisposeSprite();

			thumbnails.Clear();
		}

		void Panel(float x, float y, float width, float height)
		{
			surface.Rect(x, y, width, height, Color.FromArgb(250, 18, 25, 28));
			surface.Frame(x, y, width, height, LibrarySurfaceWidget.LineColor);
		}

		void DrawForm()
		{
			Panel(Left - 50, 50, Width + 100, 980);
			surface.Text(Left, 78, "RTS AI · FEEDBACK", 18, LibrarySurfaceWidget.Amber);
			surface.Text(Left, 106, "What did you see?", 40, display: true);
			if (picture != null)
			{
				var width = DraftPictures.Count > 1 ? Width - 190 : Width;
				surface.Rect(Left, PicturesTop, width, TextTop - 18 - PicturesTop, LibrarySurfaceWidget.Ink);
			}

			if (recorder != null)
			{
				surface.Rect(Left + 232, ToolsTop + 18, 16, 16, FeedbackPicture.Pen);
				surface.Text(Left + 264, ToolsTop + 14, "Recording", 22);
				Bar(Left + 400, Right - 230, Math.Min(1, recorder.Level * 2.5f), FeedbackPicture.Pen);
				surface.Text(Right - 200, ToolsTop + 14, Clock(recorder.SecondsLeft), 22, LibrarySurfaceWidget.Muted);
			}
			else if (draftVoice != null)
			{
				Bar(Left + 350, Right - 160, playback?.Position ?? 0, LibrarySurfaceWidget.Amber);
				surface.Text(Right - 130, ToolsTop + 14, Clock(draftVoice.Seconds), 22, LibrarySurfaceWidget.Muted);
			}

			for (var i = 0; i < DraftFiles.Count; i++)
			{
				var x = Left + i % 3 * 337;
				var y = ToolsTop + 66 + i / 3 * 48;
				surface.Rect(x, y, 326, 40, LibrarySurfaceWidget.Ink);
				surface.Frame(x, y, 326, 40, LibrarySurfaceWidget.LineColor);
				surface.Text(x + 12, y + 10, Fit(DraftFiles[i].Name, 180), 18);
				surface.Text(x + 206, y + 10, DraftFiles[i].Size, 18, LibrarySurfaceWidget.Muted);
			}

			surface.Rule(Left - 50, 896, Width + 100);

			var status = error != "" ? error : progress != "" ? progress
				: draftText.Trim().Length is > 0 and < MinimumLength ? "Add a little more detail."
				: selected is { Strokes.Count: 0 } ? "Drag on the picture to point something out." : "";
			surface.Text(Left, 988, status, 18, error != "" ? LibrarySurfaceWidget.Amber : LibrarySurfaceWidget.Muted);
		}

		void Bar(int from, int to, float part, Color color)
		{
			surface.Rect(from, ToolsTop + 22, to - from, 8, LibrarySurfaceWidget.LineColor);
			surface.Rect(from, ToolsTop + 22, (to - from) * part, 8, color);
		}

		static string Clock(int seconds) => $"{seconds / 60}:{seconds % 60:00}";

		string Fit(string name, int width)
		{
			var font = surface.FontFor(18);
			if (font.Measure(name).X <= width * surface.Scale)
				return name;

			while (name.Length > 1 && font.Measure(name + "…").X > width * surface.Scale)
				name = name[..^1];

			return name + "…";
		}

		void DrawThanks()
		{
			Panel(610, 350, 700, 390);
			surface.Text(650, 395, "Thank you, commander", 48, display: true);
			surface.Text(650, 490, "Your report reached the team.", 26);
			surface.Text(650, 535, "Receipt " + receipt, 26, LibrarySurfaceWidget.Amber);
		}

		void Send()
		{
			error = "";
			topicsOpen = false;
			StopSound();
			var note = new FeedbackNote(draftText.Trim(), draftCategory, draftRating, [.. DraftPictures], draftVoice, [.. DraftFiles], context,
				Game.Renderer.NativeResolution);
			var stop = work = new CancellationTokenSource();
			progress = "Preparing…";

			Task.Run(async () =>
			{
				string sent = null, failure = "";
				try
				{
					sent = await report.Send(note, message => Game.RunAfterTick(() => progress = message), stop.Token);
				}
				catch (OperationCanceledException) when (stop.IsCancellationRequested) { }
				catch (FeedbackException e)
				{
					failure = e.Message;
				}
				catch (Exception e)
				{
					Log.Write("debug", "Feedback failed: " + e);
					failure = "Something went wrong. Your note is kept, so you can try again.";
				}

				Game.RunAfterTick(() => Finish(sent, failure));
			});
		}

		void Finish(string sent, string failure)
		{
			work.Dispose();
			work = null;
			progress = "";
			error = failure;
			if (sent != null)
			{
				receipt = sent;
				draftText = "";
				draftCategory = null;
				draftRating = 0;
				DraftPictures.Clear();
				DraftFiles.Clear();
				draftVoice = null;
				openingPicture = null;
			}

			if (current == this && sent != null)
				Build();
		}

		void Close()
		{
			if (current != this)
				return;

			// With the topic list open, Escape only closes the list.
			if (topicsOpen)
			{
				topicsOpen = false;
				Build();
				return;
			}

			// A recording that was still running stays in the draft.
			StopRecording();
			StopSound();

			// Closing while it sends calls that off; the note stays for next time.
			work?.Cancel();
			current = null;
			Ui.Root.RemoveChild(surface);
			DisposePictures();
			if (pausedWorld != null && Game.IsCurrentWorld(pausedWorld))
				pausedWorld.SetPauseState(false);
		}
	}
}
