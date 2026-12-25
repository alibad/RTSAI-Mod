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

using System.Text.Json;

namespace OpenRA.Mods.RTSAI.Feedback
{
	/// <summary>The page the game shows in the player's browser to sign in: rtsai.net's own accounts, Google or email.</summary>
	static class SignInPage
	{
		public static string Html(FeedbackSite site)
		{
			// The default JSON encoder escapes <, > and &, so the values are safe inside the script.
			var config = JsonSerializer.Serialize(new
			{
				firebase = new { apiKey = site.ApiKey, authDomain = site.AuthDomain, projectId = site.ProjectId, appId = site.AppId },
				emulator = site.AuthEmulator,
			});
			return Page.Replace("__CONFIG__", config).Replace("__SITE__", site.Origin);
		}

		const string Page = """
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Sign in | RTS AI</title>
<style>
*{box-sizing:border-box}
body{margin:0;min-height:100vh;display:grid;place-items:center;background:#0c1012;color:#efe7d1;font:16px/1.5 system-ui,sans-serif}
main{width:min(420px,calc(100vw - 32px));padding:32px;background:#151b1e;border:1px solid #464f4f}
h1{margin:0 0 8px;font-size:26px}
p{margin:0 0 20px;color:#b1b5b3}
label{display:block;margin:0 0 12px;font-size:14px;color:#b1b5b3}
input{display:block;width:100%;margin-top:4px;padding:11px;background:#0c1012;color:#efe7d1;border:1px solid #464f4f;font:inherit}
button{width:100%;padding:12px;font:inherit;font-weight:600;cursor:pointer;border:1px solid #efe7d1;background:#efe7d1;color:#0c1012}
button:disabled{opacity:.55;cursor:default}
:focus-visible{outline:2px solid #edad3e;outline-offset:2px}
.or{margin:18px 0;text-align:center;font-size:14px;color:#b1b5b3}
#email-form button{background:none;color:#efe7d1}
#error{margin:16px 0 0;color:#ffb199}
a{color:#edad3e}
small{display:block;margin-top:20px;color:#b1b5b3}
</style>
</head>
<body>
<main>
<div id="form">
<h1>Sign in to RTS AI</h1>
<p>Your feedback is sent from your RTS AI account, the same one as on rtsai.net.</p>
<button id="google" type="button">Sign in with Google</button>
<div class="or">or use email</div>
<form id="email-form">
<label>Email<input id="email" type="email" autocomplete="username" required></label>
<label>Password<input id="password" type="password" autocomplete="current-password" required></label>
<button type="submit">Sign in</button>
</form>
<p id="error" role="alert"></p>
<small>No account yet? Google makes one for you, or <a href="__SITE__/signin" target="_blank" rel="noreferrer">create one on rtsai.net</a>.</small>
</div>
<div id="done" hidden><h1>You're signed in</h1><p>Go back to the game. You can close this page.</p></div>
</main>
<script type="module">
const config = __CONFIG__;
const $ = (id) => document.getElementById(id);
const say = (text) => { $("error").textContent = text; };
const busy = (on) => document.querySelectorAll("button").forEach((b) => { b.disabled = on; });
const friendly = (code) =>
  /invalid-credential|wrong-password|user-not-found/.test(code) ? "The email or password does not match."
  : /too-many-requests/.test(code) ? "Too many attempts. Wait a moment and try again."
  : /popup-closed|cancelled-popup/.test(code) ? "Google sign-in was closed before it finished."
  : /popup-blocked/.test(code) ? "Your browser blocked the Google window. Allow pop-ups and try again."
  : /unauthorized-domain|operation-not-allowed/.test(code) ? "Google sign-in isn't available here. Use your email and password."
  : "Sign-in didn't work. Check your connection and try again.";
busy(true);
try {
  const [{ initializeApp }, A] = await Promise.all([
    import("https://www.gstatic.com/firebasejs/12.17.1/firebase-app.js"),
    import("https://www.gstatic.com/firebasejs/12.17.1/firebase-auth.js"),
  ]);
  // Nothing stays in the browser: the game keeps the sign-in.
  const auth = A.initializeAuth(initializeApp(config.firebase), { persistence: A.inMemoryPersistence, popupRedirectResolver: A.browserPopupRedirectResolver });
  if (config.emulator) A.connectAuthEmulator(auth, "http://" + config.emulator, { disableWarnings: true });
  const run = async (signIn) => {
    busy(true); say("");
    try {
      const { user } = await signIn();
      const reply = await fetch(location.pathname + "/done", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refreshToken: user.refreshToken, name: user.displayName || user.email || "" }),
      });
      if (!reply.ok) throw new Error("game");
      $("form").hidden = true; $("done").hidden = false;
    } catch (cause) { say(friendly(String(cause.code ?? ""))); busy(false); }
  };
  $("google").onclick = () => run(() => {
    const provider = new A.GoogleAuthProvider();
    provider.setCustomParameters({ prompt: "select_account" });
    return A.signInWithPopup(auth, provider);
  });
  $("email-form").onsubmit = (event) => { event.preventDefault(); run(() => A.signInWithEmailAndPassword(auth, $("email").value.trim(), $("password").value)); };
  busy(false);
} catch { say("The sign-in page couldn't load. Check your connection and reload it."); }
</script>
</body>
</html>
""";
	}
}
