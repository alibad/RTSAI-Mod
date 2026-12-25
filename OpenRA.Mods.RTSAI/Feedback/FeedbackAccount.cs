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
using System.Net;
using System.Net.Http;
using System.Net.Http.Json;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;
using OpenRA.Mods.RTSAI.Library;

namespace OpenRA.Mods.RTSAI.Feedback
{
	/// <summary>
	/// The website's public Firebase web configuration (the same values every rtsai.net page carries), from
	/// ra2|feedback/account.json. Environment variables override it for tests against the Firebase emulators.
	/// </summary>
	public sealed record FeedbackSite(string ApiKey, string ProjectId, string Origin, string AuthEmulator, string FirestoreEmulator)
	{
		const string ConfigFile = "ra2|feedback/account.json";

		public bool Configured => !string.IsNullOrEmpty(ApiKey) && !string.IsNullOrEmpty(ProjectId);

		string Auth => AuthEmulator == null ? "https://" : $"http://{AuthEmulator}/";
		public string SignUpUrl => Auth + "identitytoolkit.googleapis.com/v1/accounts:signUp?key=" + ApiKey;
		public string TokenUrl => Auth + "securetoken.googleapis.com/v1/token?key=" + ApiKey;
		public string DocumentsUrl => (FirestoreEmulator == null ? "https://firestore.googleapis.com" : $"http://{FirestoreEmulator}") + "/v1/" + DocumentRoot;
		public string DocumentRoot => $"projects/{ProjectId}/databases/(default)/documents";

		public static FeedbackSite Load(ModData modData)
		{
			var file = new Dictionary<string, string>();
			if (modData.DefaultFileSystem.TryOpen(ConfigFile, out var stream))
				using (stream)
					file = JsonSerializer.Deserialize<Dictionary<string, string>>(stream);

			string Value(string name, string variable) =>
				Environment.GetEnvironmentVariable(variable) is { Length: > 0 } set ? set : file.GetValueOrDefault(name);

			return new FeedbackSite(
				Value("apiKey", "RTSAI_FIREBASE_API_KEY"), Value("projectId", "RTSAI_FIREBASE_PROJECT_ID"),
				(Value("site", "RTSAI_SITE_ORIGIN") ?? "https://rtsai.net").TrimEnd('/'),
				Environment.GetEnvironmentVariable("RTSAI_AUTH_EMULATOR"), Environment.GetEnvironmentVariable("RTSAI_FIRESTORE_EMULATOR"));
		}
	}

	/// <summary>
	/// The pass a report travels with. Players don't sign in: the game asks Firebase for an anonymous account the first
	/// time something is sent, and every game on this computer keeps using it. It holds no name or address.
	/// </summary>
	public sealed class FeedbackAccount(FeedbackSite site)
	{
		public sealed record Session(string IdToken, string Uid);

		readonly string path = Path.Combine(NativeGameLibrary.Root, "rtsai-feedback.dat");

		public async Task<Session> GetSession(HttpClient client, CancellationToken cancel)
		{
			if (Read() is { } saved && await Refresh(client, saved, cancel) is { } session)
				return session;

			using var response = await client.PostAsJsonAsync(site.SignUpUrl, new { returnSecureToken = true }, cancel);
			response.EnsureSuccessStatusCode();
			using var json = JsonDocument.Parse(await response.Content.ReadAsStringAsync(cancel));
			var root = json.RootElement;
			Save(root.GetProperty("refreshToken").GetString());
			return new Session(root.GetProperty("idToken").GetString(), root.GetProperty("localId").GetString());
		}

		/// <summary>Null when the account is gone, so a new one is needed.</summary>
		async Task<Session> Refresh(HttpClient client, string token, CancellationToken cancel)
		{
			using var content = new FormUrlEncodedContent(new Dictionary<string, string> { { "grant_type", "refresh_token" }, { "refresh_token", token } });
			using var response = await client.PostAsync(site.TokenUrl, content, cancel);
			var body = await response.Content.ReadAsStringAsync(cancel);
			if (response.StatusCode == HttpStatusCode.BadRequest && (body.Contains("TOKEN_EXPIRED") || body.Contains("INVALID_REFRESH_TOKEN")
				|| body.Contains("USER_DISABLED") || body.Contains("USER_NOT_FOUND")))
				return null;

			response.EnsureSuccessStatusCode();
			using var json = JsonDocument.Parse(body);
			var root = json.RootElement;
			var refreshed = root.GetProperty("refresh_token").GetString();
			if (refreshed != token)
				Save(refreshed);

			return new Session(root.GetProperty("id_token").GetString(), root.GetProperty("user_id").GetString());
		}

		string Read()
		{
			try
			{
				return File.Exists(path) ? File.ReadAllText(path) : null;
			}
			catch (Exception e) when (e is IOException or UnauthorizedAccessException)
			{
				Log.Write("debug", "The feedback account could not be read: " + e.Message);
				return null;
			}
		}

		void Save(string token)
		{
			try
			{
				Directory.CreateDirectory(Path.GetDirectoryName(path));
				var options = new FileStreamOptions { Mode = FileMode.Create, Access = FileAccess.Write };
				if (!OperatingSystem.IsWindows())
					options.UnixCreateMode = UnixFileMode.UserRead | UnixFileMode.UserWrite;

				using var file = new StreamWriter(new FileStream(path, options));
				file.Write(token);
			}
			catch (Exception e) when (e is IOException or UnauthorizedAccessException)
			{
				// The next report gets another account.
				Log.Write("debug", "The feedback account could not be saved: " + e.Message);
			}
		}
	}
}
