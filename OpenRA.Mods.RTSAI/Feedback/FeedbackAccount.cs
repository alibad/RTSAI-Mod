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
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;
using OpenRA.Mods.RTSAI.Library;
using OpenRA.Support;

namespace OpenRA.Mods.RTSAI.Feedback
{
	/// <summary>
	/// The website's public Firebase web configuration (the same values every rtsai.net page carries), from
	/// ra2|feedback/account.json. Environment variables override it for tests against the Firebase emulators.
	/// </summary>
	public sealed record FeedbackSite(string ApiKey, string AuthDomain, string ProjectId, string AppId, string Origin,
		string AuthEmulator, string FirestoreEmulator)
	{
		const string ConfigFile = "ra2|feedback/account.json";

		public bool Configured => !string.IsNullOrEmpty(ApiKey) && !string.IsNullOrEmpty(AuthDomain)
			&& !string.IsNullOrEmpty(ProjectId) && !string.IsNullOrEmpty(AppId);

		public string TokenUrl => (AuthEmulator == null ? "https://" : $"http://{AuthEmulator}/") + "securetoken.googleapis.com/v1/token?key=" + ApiKey;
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
				Value("apiKey", "RTSAI_FIREBASE_API_KEY"), Value("authDomain", "RTSAI_FIREBASE_AUTH_DOMAIN"),
				Value("projectId", "RTSAI_FIREBASE_PROJECT_ID"), Value("appId", "RTSAI_FIREBASE_APP_ID"),
				(Value("site", "RTSAI_SITE_ORIGIN") ?? "https://rtsai.net").TrimEnd('/'),
				Environment.GetEnvironmentVariable("RTSAI_AUTH_EMULATOR"), Environment.GetEnvironmentVariable("RTSAI_FIRESTORE_EMULATOR"));
		}
	}

	/// <summary>
	/// The player's RTS AI account in the desktop game. Signing in happens once, in the player's own browser on a page
	/// this game serves on this computer only (Google or email, like rtsai.net); the page hands back the account's
	/// refresh token, which is kept with the Library's files (encrypted for this Windows user) and shared by every game.
	/// </summary>
	public sealed class FeedbackAccount
	{
		public sealed record Session(string IdToken, string Uid);
		sealed record Saved(string RefreshToken, string Name);

		readonly FeedbackSite site;
		readonly string path = Path.Combine(NativeGameLibrary.Root, "rtsai-account.dat");
		Saved saved;

		public FeedbackAccount(FeedbackSite site)
		{
			this.site = site;
			try
			{
				if (File.Exists(path))
					saved = JsonSerializer.Deserialize<Saved>(Protect(File.ReadAllBytes(path), false));
			}
			catch (Exception e) when (e is IOException or UnauthorizedAccessException or CryptographicException or JsonException)
			{
				Log.Write("debug", "The saved RTS AI sign-in could not be read: " + e.Message);
			}
		}

		public bool SignedIn => saved != null;
		public string Name => saved?.Name ?? "";

		public void SignOut()
		{
			saved = null;
			File.Delete(path);
		}

		/// <summary>A fresh ID token, or null when the player has to sign in (again).</summary>
		public async Task<Session> GetSession(CancellationToken cancel)
		{
			var current = saved;
			if (current == null)
				return null;

			using var client = HttpClientFactory.Create();
			using var content = new FormUrlEncodedContent(new Dictionary<string, string>
			{
				{ "grant_type", "refresh_token" }, { "refresh_token", current.RefreshToken }
			});
			using var response = await client.PostAsync(site.TokenUrl, content, cancel);
			var body = await response.Content.ReadAsStringAsync(cancel);
			if (response.StatusCode == HttpStatusCode.BadRequest)
			{
				// Only an answer about this sign-in ends it; a bad API key or an outage must not sign the player out.
				if (body.Contains("TOKEN_EXPIRED") || body.Contains("INVALID_REFRESH_TOKEN") || body.Contains("USER_DISABLED") || body.Contains("USER_NOT_FOUND"))
				{
					SignOut();
					return null;
				}
			}

			response.EnsureSuccessStatusCode();
			using var json = JsonDocument.Parse(body);
			var root = json.RootElement;
			var refreshed = root.GetProperty("refresh_token").GetString();
			if (refreshed != current.RefreshToken)
				Save(current with { RefreshToken = refreshed });

			return new Session(root.GetProperty("id_token").GetString(), root.GetProperty("user_id").GetString());
		}

		/// <summary>Opens the sign-in page in the player's browser and waits until they are in, or cancel.</summary>
		public async Task SignIn(Action<string> openBrowser, CancellationToken cancel)
		{
			var (listener, port) = Listen();
			using (listener)
			{
				// Only the page opened by this game knows the secret in its address, so no other site can answer for it.
				var secret = Convert.ToHexString(RandomNumberGenerator.GetBytes(16)).ToLowerInvariant();
				using var stop = cancel.Register(listener.Stop);
				openBrowser($"http://localhost:{port}/{secret}");
				while (true)
				{
					HttpListenerContext context;
					try
					{
						context = await listener.GetContextAsync();
					}
					catch (Exception e) when (e is HttpListenerException or ObjectDisposedException or InvalidOperationException)
					{
						throw new OperationCanceledException("Sign-in was cancelled.", e, cancel);
					}

					try
					{
						if (await Answer(context, secret, cancel))
							return;
					}
					catch (Exception e) when (e is HttpListenerException or IOException or JsonException or KeyNotFoundException or InvalidOperationException)
					{
						Log.Write("debug", "A sign-in request failed: " + e.Message);
						context.Response.Abort();
					}
				}
			}
		}

		async Task<bool> Answer(HttpListenerContext context, string secret, CancellationToken cancel)
		{
			var request = context.Request;
			var address = request.Url?.AbsolutePath;
			if (request.HttpMethod == "GET" && address == "/" + secret)
			{
				await Reply(context, 200, SignInPage.Html(site), "text/html; charset=utf-8", cancel);
				return false;
			}

			if (request.HttpMethod != "POST" || address != $"/{secret}/done" || request.ContentLength64 is < 1 or > 16384)
			{
				await Reply(context, 404, "Not found", "text/plain", cancel);
				return false;
			}

			using var json = await JsonDocument.ParseAsync(request.InputStream, default, cancel);
			var token = json.RootElement.GetProperty("refreshToken").GetString();
			if (string.IsNullOrEmpty(token))
				throw new InvalidOperationException("No sign-in token.");

			Save(new Saved(token, json.RootElement.GetProperty("name").GetString() ?? ""));
			await Reply(context, 200, "{\"ok\":true}", "application/json", cancel);
			return true;
		}

		static async Task Reply(HttpListenerContext context, int status, string text, string type, CancellationToken cancel)
		{
			var bytes = Encoding.UTF8.GetBytes(text);
			context.Response.StatusCode = status;
			context.Response.ContentType = type;
			context.Response.ContentLength64 = bytes.Length;
			context.Response.Headers["Cache-Control"] = "no-store";
			context.Response.Headers["Referrer-Policy"] = "no-referrer";
			await context.Response.OutputStream.WriteAsync(bytes, cancel);
			context.Response.Close();
		}

		static (HttpListener Listener, int Port) Listen()
		{
			for (var attempt = 0; ; attempt++)
			{
				var port = RandomNumberGenerator.GetInt32(49152, 65500);
				var listener = new HttpListener();
				listener.Prefixes.Add($"http://localhost:{port}/");
				try
				{
					listener.Start();
					return (listener, port);
				}
				catch (HttpListenerException) when (attempt < 20)
				{
					listener.Close();
				}
			}
		}

		void Save(Saved value)
		{
			saved = value;
			try
			{
				Directory.CreateDirectory(Path.GetDirectoryName(path));
				var options = new FileStreamOptions { Mode = FileMode.Create, Access = FileAccess.Write };
				if (!OperatingSystem.IsWindows())
					options.UnixCreateMode = UnixFileMode.UserRead | UnixFileMode.UserWrite;

				using var file = new FileStream(path, options);
				file.Write(Protect(JsonSerializer.SerializeToUtf8Bytes(value), true));
			}
			catch (Exception e) when (e is IOException or UnauthorizedAccessException or CryptographicException)
			{
				// Still signed in until the game closes.
				Log.Write("debug", "The RTS AI sign-in could not be saved: " + e.Message);
			}
		}

		[StructLayout(LayoutKind.Sequential)]
		struct Blob
		{
			public int Size;
			public IntPtr Data;
		}

		[DllImport("crypt32.dll", SetLastError = true)]
		static extern bool CryptProtectData(ref Blob input, IntPtr description, IntPtr entropy, IntPtr reserved, IntPtr prompt, int flags, out Blob output);

		[DllImport("crypt32.dll", SetLastError = true)]
		static extern bool CryptUnprotectData(ref Blob input, IntPtr description, IntPtr entropy, IntPtr reserved, IntPtr prompt, int flags, out Blob output);

		[DllImport("kernel32.dll")]
		static extern IntPtr LocalFree(IntPtr memory);

		/// <summary>Windows encrypts the bytes for this user; elsewhere the file's permissions keep it private.</summary>
		static byte[] Protect(byte[] bytes, bool encrypt)
		{
			if (!OperatingSystem.IsWindows())
				return bytes;

			const int NoPrompt = 1;
			var input = new Blob { Size = bytes.Length, Data = Marshal.AllocHGlobal(bytes.Length) };
			try
			{
				Marshal.Copy(bytes, 0, input.Data, bytes.Length);
				var ok = encrypt
					? CryptProtectData(ref input, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero, NoPrompt, out var output)
					: CryptUnprotectData(ref input, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero, NoPrompt, out output);
				if (!ok)
					throw new CryptographicException(Marshal.GetLastWin32Error());

				var result = new byte[output.Size];
				Marshal.Copy(output.Data, result, 0, output.Size);
				LocalFree(output.Data);
				return result;
			}
			finally
			{
				Marshal.FreeHGlobal(input.Data);
			}
		}
	}
}
