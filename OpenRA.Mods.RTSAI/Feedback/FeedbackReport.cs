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

	public sealed record FeedbackNote(string Text, string Category, int Rating, IReadOnlyList<FeedbackPicture> Pictures, FeedbackVoice Voice,
		IReadOnlyList<FeedbackFile> Files, IReadOnlyList<(string Label, string Value)> Context, Size Window);

	/// <summary>
	/// Sends a report the way rtsai.net and the browser game do (RTSAI-Web app/components/feedback/report-files.ts and
	/// app/api/feedback): the files go into Firestore under feedbackReports/&lt;id&gt;, readable only by the team, then
	/// /api/feedback opens the private GitHub issue that links to them. RTSAI-Web firestore.rules enforces the shapes here.
	/// </summary>
	public sealed class FeedbackReport(FeedbackSite site, FeedbackAccount account)
	{
		const int ChunkBytes = 900 * 1024;

		// The rules take a report's files for 30 minutes; an older one starts over.
		static readonly TimeSpan Reuse = TimeSpan.FromMinutes(25);

		string id = NewId();
		DateTime? created;
		string owner;

		// What has already arrived, by content, so a retry doesn't send it again.
		readonly Dictionary<string, string> stored = [];

		sealed record Part(byte[] Bytes, string Name, string Kind, string ContentType, int? Seconds = null);

		static string NewId() => Guid.NewGuid().ToString("D");

		/// <summary>Returns the receipt. A retry after a failure continues the same report.</summary>
		public async Task<string> Send(FeedbackNote note, Action<string> progress, CancellationToken cancel)
		{
			try
			{
				progress("Preparing…");
				using var client = HttpClientFactory.Create();
				client.Timeout = TimeSpan.FromMinutes(2);
				var session = await account.GetSession(client, cancel);
				client.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", session.IdToken);

				var parts = note.Pictures.Select((p, i) => new Part(p.Encode(), $"screenshot-{i + 1}.png", "screenshot", "image/png")).ToList();
				if (note.Voice != null)
					parts.Add(new Part(note.Voice.Wav, "voice-note.wav", "voice", "audio/wav", note.Voice.Seconds));

				parts.AddRange(note.Files.Select(f => new Part(f.Bytes, f.Name, "file", f.ContentType)));
				if (parts.Count > 0)
					await Open(client, session.Uid, cancel);

				var captures = new List<object>();
				var attachments = new List<object>();
				for (var i = 0; i < parts.Count; i++)
				{
					var part = parts[i];
					progress(parts.Count == 1 ? "Sending the file…" : $"Sending file {i + 1} of {parts.Count}…");
					var fileId = await Store(client, part, cancel);
					if (part.Kind == "screenshot")
						captures.Add(new
						{
							id = "screen-" + (i + 1),
							screenshot = new { id = fileId, name = part.Name, contentType = part.ContentType, size = part.Bytes.Length }
						});
					else
						attachments.Add(new { id = fileId, name = part.Name, contentType = part.ContentType, size = part.Bytes.Length, kind = part.Kind });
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
					attachments,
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
				stored.Clear();
				return Text(reply, "receipt") ?? "sent";
			}
			catch (Exception e) when (e is HttpRequestException or JsonException || (e is OperationCanceledException && !cancel.IsCancellationRequested))
			{
				Log.Write("debug", "Sending feedback failed: " + e);
				throw new FeedbackException(e is HttpRequestException { StatusCode: not null }
					? "Our server couldn't take the report just now. Your note is kept, so please try again later."
					: "The report couldn't be sent. Check your connection and try again. Your note is kept.", e);
			}
		}

		/// <summary>The inbox shares one "Browser game" source with the web game, so the title says which game it was.</summary>
		static string Title(string text)
		{
			var line = text.Split('\n')[0].Trim();
			return "Desktop: " + (line.Length <= 100 ? line : line[..99].TrimEnd() + "…");
		}

		/// <summary>Starts the report its files belong to, or keeps the one a failed attempt started.</summary>
		async Task Open(HttpClient client, string uid, CancellationToken cancel)
		{
			if (created != null && owner == uid && DateTime.UtcNow - created <= Reuse)
				return;

			id = NewId();
			stored.Clear();
			await Create(client, $"feedbackReports/{id}", new { owner = new { stringValue = uid }, source = new { stringValue = "game" } }, true, cancel);
			created = DateTime.UtcNow;
			owner = uid;
		}

		async Task<string> Store(HttpClient client, Part part, CancellationToken cancel)
		{
			var bytes = part.Bytes;
			var content = part.Name + Convert.ToHexString(SHA256.HashData(bytes));
			if (stored.TryGetValue(content, out var arrived))
				return arrived;

			// A new id for every attempt, so a half-sent file never blocks a retry.
			var fileId = RandomNumberGenerator.GetString("abcdefghijklmnopqrstuvwxyz0123456789", 16);
			var chunks = (bytes.Length + ChunkBytes - 1) / ChunkBytes;
			for (var i = 0; i < chunks; i++)
			{
				var length = Math.Min(ChunkBytes, bytes.Length - i * ChunkBytes);
				await Create(client, $"feedbackReports/{id}/chunks/{fileId}_{i}",
					new { data = new { bytesValue = Convert.ToBase64String(bytes, i * ChunkBytes, length) } }, false, cancel);
			}

			var fields = new Dictionary<string, object>
			{
				{ "name", new { stringValue = part.Name } },
				{ "kind", new { stringValue = part.Kind } },
				{ "contentType", new { stringValue = part.ContentType } },
				{ "bytes", new { integerValue = bytes.Length.ToString(CultureInfo.InvariantCulture) } },
				{ "chunks", new { integerValue = chunks.ToString(CultureInfo.InvariantCulture) } },
			};
			if (part.Seconds is { } seconds)
				fields.Add("durationSeconds", new { integerValue = seconds.ToString(CultureInfo.InvariantCulture) });

			await Create(client, $"feedbackReports/{id}/files/{fileId}", fields, true, cancel);
			stored.Add(content, fileId);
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
				throw new HttpRequestException($"Firestore answered {(int)response.StatusCode} for {path.Split('/')[^2]}: {answer}", null, response.StatusCode);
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
