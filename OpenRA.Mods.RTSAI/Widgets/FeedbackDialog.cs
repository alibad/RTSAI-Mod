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
	/// was on, with room to draw on it, their words, a topic and a rating, sent to the same private inbox from the same
	/// rtsai.net account. The note and picture are kept until they are sent, also when the dialog is closed.
	/// </summary>
	public sealed class FeedbackDialog
	{
		const int MinimumLength = 10;
		static readonly string[] Categories = ["Bug", "Gameplay", "UI/UX", "Feature Request", "AI Companion", "General"];

		static FeedbackDialog current;
		static string draftText = "", draftCategory;
		static int draftRating;
		static FeedbackPicture draftPicture;

		readonly ModData modData;
		readonly LibrarySurfaceWidget surface = new() { Id = "RTSAI_FEEDBACK", Overlay = true };
		readonly FeedbackSite site;
		readonly FeedbackAccount account;
		readonly FeedbackReport report;
		readonly List<(string Label, string Value)> context;
		readonly World pausedWorld;
		readonly bool inMatch;

		FeedbackTextWidget text;
		FeedbackPictureWidget picture;
		CancellationTokenSource work;
		string progress = "", error = "", receipt;

		public static bool IsOpen => current != null;

		public static void Open(ModData modData, FeedbackPicture screenshot)
		{
			if (current != null)
				return;

			// A new look at the screen replaces the last one, unless the player drew on that.
			if (screenshot != null && (draftPicture == null || draftPicture.Strokes.Count == 0))
				draftPicture = screenshot;

			// Live checks (docs/feedback.md) send a note without a hand on the mouse.
			var testNote = Environment.GetEnvironmentVariable("RTSAI_TEST_FEEDBACK_NOTE");
			if (!string.IsNullOrEmpty(testNote))
				draftText = testNote;

			var opened = current = new FeedbackDialog(modData);
			Raise();

			if (!string.IsNullOrEmpty(testNote))
				Game.RunAfterDelay(2000, () =>
				{
					if (current == opened && !opened.Busy)
						opened.Send();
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
			current = null;
		}

		FeedbackDialog(ModData modData)
		{
			this.modData = modData;
			site = FeedbackSite.Load(modData);
			account = new FeedbackAccount(site);
			report = new FeedbackReport(site, account);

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
			picture?.DisposeSprite();
			picture = null;
			text = null;
			surface.RenderContent = receipt == null ? DrawForm : DrawThanks;

			if (receipt != null)
			{
				surface.Button(modData, "FEEDBACK_DONE", "Back to the game", 760, 620, 400, 68, Close, true);
				return;
			}

			var close = surface.Button(modData, "FEEDBACK_CLOSE", "Close", 1530, 176, 130, 50, Close);
			close.Flat = true;

			if (draftPicture != null)
			{
				picture = new FeedbackPictureWidget(draftPicture);
				surface.Place(picture, 250, 290, 760, 428);
				var undo = surface.Button(modData, "FEEDBACK_UNDO", "Undo drawing", 250, 772, 220, 50,
					() => draftPicture.Strokes.RemoveAt(draftPicture.Strokes.Count - 1));
				undo.TextSize = 22;
				undo.IsVisible = () => draftPicture is { Strokes.Count: > 0 };
				undo.IsDisabled = () => Busy;
				var remove = surface.Button(modData, "FEEDBACK_REMOVE", "Remove picture", 780, 772, 230, 50, () => { draftPicture = null; Build(); });
				remove.TextSize = 22;
				remove.IsDisabled = () => Busy;
			}

			text = new FeedbackTextWidget(surface, draftText)
			{
				Id = "FEEDBACK_TEXT",
				Placeholder = inMatch ? "What happened on the battlefield, or what would make it better?" : "What happened, or what would make it better?",
				IsDisabled = () => Busy,
				OnEscape = Close,
			};
			text.OnTextEdited = () => { draftText = text.Text; error = ""; };
			if (draftPicture != null)
				surface.Place(text, 1040, 290, 620, 270);
			else
				surface.Place(text, 250, 290, 1410, 270);

			for (var i = 0; i < Categories.Length; i++)
			{
				var category = Categories[i];
				var topic = surface.Button(modData, "FEEDBACK_TOPIC_" + i, category, 1040 + i % 3 * 210, 604 + i / 3 * 58, 200, 48, () => draftCategory = category);
				topic.TextSize = 20;
				topic.IsHighlighted = () => draftCategory == category;
				topic.IsDisabled = () => Busy;
			}

			for (var i = 1; i <= 5; i++)
			{
				var rating = i;
				var star = surface.Button(modData, "FEEDBACK_RATING_" + i, i.ToString(System.Globalization.CultureInfo.InvariantCulture),
					1378 + (i - 1) * 58, 740, 48, 48, () => draftRating = draftRating == rating ? 0 : rating);
				star.TextSize = 22;
				star.IsHighlighted = () => rating <= draftRating;
				star.IsDisabled = () => Busy;
			}

			var signOut = surface.Button(modData, "FEEDBACK_SIGN_OUT", "Sign out", 250, 868, 150, 46, account.SignOut);
			signOut.Flat = true;
			signOut.TextSize = 20;
			signOut.IsVisible = () => account.SignedIn && !Busy;

			var send = surface.Button(modData, "FEEDBACK_SEND", "", 1340, 846, 320, 68, Send, true);
			send.GetText = () => account.SignedIn ? "Send" : "Sign in and send";
			send.IsVisible = () => !Busy;
			send.IsDisabled = () => draftText.Trim().Length < MinimumLength;
			var stop = surface.Button(modData, "FEEDBACK_STOP", "Cancel", 1460, 846, 200, 68, () => work?.Cancel());
			stop.IsVisible = () => Busy;

			text.TakeKeyboardFocus();
		}

		void Panel(float x, float y, float width, float height)
		{
			surface.Rect(x, y, width, height, Color.FromArgb(250, 18, 25, 28));
			surface.Frame(x, y, width, height, LibrarySurfaceWidget.LineColor);
		}

		void DrawForm()
		{
			Panel(210, 150, 1490, 800);
			surface.Text(250, 178, "What did you see?", 40, display: true);
			surface.Rule(250, 252, 1410);
			if (draftPicture != null)
			{
				surface.Rect(250, 290, 760, 428, LibrarySurfaceWidget.Ink);
				surface.Text(250, 732, "Your screen goes with the report. Drag on it to point something out.", 20, LibrarySurfaceWidget.Muted);
			}

			surface.Text(1040, 570, "What is it about?", 20, LibrarySurfaceWidget.Muted);
			surface.Text(1040, 752, "How's the game so far? (optional)", 20, LibrarySurfaceWidget.Muted, 330);

			var status = error != "" ? error : progress != "" ? progress
				: draftText.Trim().Length is > 0 and < MinimumLength ? "Add a little more detail." : account.SignedIn ? "Sending as " + account.Name
				: "Sending needs your free RTS AI account. You sign in once, in your browser.";
			var left = account.SignedIn && !Busy ? 420 : 250;
			surface.Text(left, 878, status, 20, error != "" ? LibrarySurfaceWidget.Amber : LibrarySurfaceWidget.Muted, (Busy ? 1430 : 1310) - left);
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
			var signIn = !account.SignedIn;
			var note = new FeedbackNote(draftText.Trim(), draftCategory, draftRating, draftPicture?.Encode(), context, Game.Renderer.NativeResolution);
			var stop = work = new CancellationTokenSource();
			progress = signIn ? "Finish signing in in your browser. This sends by itself after that." : "Preparing…";

			Task.Run(async () =>
			{
				string sent = null, failure = "";
				try
				{
					if (signIn)
						await account.SignIn(OpenBrowser, stop.Token);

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

		void OpenBrowser(string url)
		{
			// Live checks sign a test player in with a browser of their own.
			var testPage = Environment.GetEnvironmentVariable("RTSAI_TEST_SIGNIN_PAGE");
			if (!string.IsNullOrEmpty(testPage))
			{
				File.WriteAllText(testPage, url);
				return;
			}

			Game.RunAfterTick(() =>
			{
				if (Game.Renderer.TryOpenUrl(url))
					return;

				Game.Renderer.SetClipboardText(url);
				progress = "Your browser didn't open. The sign-in address is copied: paste it into your browser.";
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
				draftPicture = null;
			}

			if (current == this && sent != null)
				Build();
		}

		void Close()
		{
			if (current != this)
				return;

			// Closing while it signs in or sends calls that off; the note stays for next time.
			work?.Cancel();
			current = null;
			Ui.Root.RemoveChild(surface);
			picture?.DisposeSprite();
			picture = null;
			if (pausedWorld != null && Game.IsCurrentWorld(pausedWorld))
				pausedWorld.SetPauseState(false);
		}
	}
}
