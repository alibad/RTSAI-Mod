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
using System.Globalization;
using System.Linq;
using System.Net.Http;
using System.Net.Http.Headers;
using System.Net.Http.Json;
using System.Security.Cryptography;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;
using OpenRA.Primitives;
using OpenRA.Support;

namespace OpenRA.Mods.RTSAI.Feedback
{
	/// <summary>A failure whose message is written for the player.</summary>
	public sealed class FeedbackException(string message, Exception inner = null) : Exception(message, inner) { }

	public sealed record FeedbackNote(string Text, string Category, int Rating, byte[] Screenshot,
		IReadOnlyList<(string Label, string Value)> Context, Size Window);

	/// <summary>
	/// Sends a report the way rtsai.net and the browser game do (RTSAI-Web app/components/feedback/report-files.ts and
	/// app/api/feedback): the screenshot goes into Firestore under feedbackReports/&lt;id&gt;, readable only by the team, then
	/// /api/feedback opens the private GitHub issue that links to it. RTSAI-Web firestore.rules enforces the shapes here.
	/// </summary>
	public sealed class FeedbackReport(FeedbackSite site, FeedbackAccount account)
	{
		const int ChunkBytes = 900 * 1024;

		// The rules take a report's files for 30 minutes; an older one starts over.
		static readonly TimeSpan Reuse = TimeSpan.FromMinutes(25);

		string id = NewId();
		DateTime? created;
		(byte[] Bytes, string FileId)? stored;

		static string NewId() => Guid.NewGuid().ToString("D");

		/// <summary>Returns the receipt. A retry after a failure continues the same report.</summary>
		public async Task<string> Send(FeedbackNote note, Action<string> progress, CancellationToken cancel)
		{
			try
			{
				progress("Preparing…");
				var session = await account.GetSession(cancel) ?? throw new FeedbackException("Your sign-in has ended. Sign in again to send this.");
				using var client = HttpClientFactory.Create();
				client.Timeout = TimeSpan.FromMinutes(2);
				client.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", session.IdToken);

				object[] captures = [];
				if (note.Screenshot != null)
				{
					progress("Sending the picture…");
					var fileId = await Store(client, session.Uid, note.Screenshot, cancel);
					captures =
					[
						new { id = "screen", screenshot = new { id = fileId, name = "screenshot-1.png", contentType = "image/png", size = note.Screenshot.Length } }
					];
				}

				progress("Sending…");
				using var response = await client.PostAsJsonAsync(site.Origin + "/api/feedback", new
				{
					title = Title(note.Text),
					description = note.Text,
					category = note.Category,
					rating = note.Rating == 0 ? (int?)null : note.Rating,
					clientSubmissionId = id,
					source = "game",
					context = note.Context.Select(c => new { label = c.Label, value = c.Value }),
					captures,
					attachments = Array.Empty<object>(),
					diagnostics = new
					{
						metadata = new
						{
							viewport = new { width = note.Window.Width, height = note.Window.Height },
							language = CultureInfo.CurrentCulture.Name,
							platform = Platform.CurrentPlatform.ToString(),
						}
					},
				}, cancel);

				var reply = await ReadJson(response, cancel);
				if (!response.IsSuccessStatusCode)
					throw new FeedbackException(Text(reply, "error") ?? "The report couldn't be sent. Your note is kept, so you can try again.");

				id = NewId();
				created = null;
				stored = null;
				return Text(reply, "receipt") ?? "sent";
			}
			catch (Exception e) when (e is HttpRequestException or JsonException || (e is OperationCanceledException && !cancel.IsCancellationRequested))
			{
				Log.Write("debug", "Sending feedback failed: " + e);
				throw new FeedbackException("The report couldn't be sent. Check your connection and try again. Your note is kept.", e);
			}
		}

		/// <summary>The inbox shares one "Browser game" source with the web game, so the title says which game it was.</summary>
		static string Title(string text)
		{
			var line = text.Split('\n')[0].Trim();
			return "Desktop: " + (line.Length <= 100 ? line : line[..99].TrimEnd() + "…");
		}

		async Task<string> Store(HttpClient client, string uid, byte[] bytes, CancellationToken cancel)
		{
			if (created == null || DateTime.UtcNow - created > Reuse)
			{
				id = NewId();
				stored = null;
				await Create(client, $"feedbackReports/{id}", new { owner = new { stringValue = uid }, source = new { stringValue = "game" } }, true, cancel);
				created = DateTime.UtcNow;
			}

			if (stored is { } done && done.Bytes.AsSpan().SequenceEqual(bytes))
				return done.FileId;

			// A new id for every attempt, so a half-sent file never blocks a retry.
			var fileId = RandomNumberGenerator.GetString("abcdefghijklmnopqrstuvwxyz0123456789", 16);
			var chunks = (bytes.Length + ChunkBytes - 1) / ChunkBytes;
			for (var i = 0; i < chunks; i++)
			{
				var length = Math.Min(ChunkBytes, bytes.Length - i * ChunkBytes);
				await Create(client, $"feedbackReports/{id}/chunks/{fileId}_{i}",
					new { data = new { bytesValue = Convert.ToBase64String(bytes, i * ChunkBytes, length) } }, false, cancel);
			}

			await Create(client, $"feedbackReports/{id}/files/{fileId}", new
			{
				name = new { stringValue = "screenshot-1.png" },
				kind = new { stringValue = "screenshot" },
				contentType = new { stringValue = "image/png" },
				bytes = new { integerValue = bytes.Length.ToString(CultureInfo.InvariantCulture) },
				chunks = new { integerValue = chunks.ToString(CultureInfo.InvariantCulture) },
			}, true, cancel);

			stored = (bytes, fileId);
			return fileId;
		}

		async Task Create(HttpClient client, string path, object fields, bool stamp, CancellationToken cancel)
		{
			var transforms = stamp ? new object[] { new { fieldPath = "created", setToServerValue = "REQUEST_TIME" } } : [];
			using var response = await client.PostAsJsonAsync(site.DocumentsUrl + ":commit", new
			{
				writes = new[]
				{
					new
					{
						update = new { name = $"{site.DocumentRoot}/{path}", fields },
						updateTransforms = transforms,
						currentDocument = new { exists = false },
					}
				}
			}, cancel);

			if (!response.IsSuccessStatusCode)
			{
				var answer = await response.Content.ReadAsStringAsync(cancel);
				throw new HttpRequestException($"Firestore answered {(int)response.StatusCode} for {path.Split('/')[^2]}: {answer}");
			}
		}

		static async Task<JsonElement> ReadJson(HttpResponseMessage response, CancellationToken cancel)
		{
			try
			{
				using var json = JsonDocument.Parse(await response.Content.ReadAsStringAsync(cancel));
				return json.RootElement.Clone();
			}
			catch (JsonException)
			{
				return default;
			}
		}

		static string Text(JsonElement json, string name) =>
			json.ValueKind == JsonValueKind.Object && json.TryGetProperty(name, out var value) && value.ValueKind == JsonValueKind.String ? value.GetString() : null;
	}
}
