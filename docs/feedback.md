# Feedback in the desktop game

The Feedback button sits at the top of every screen of every game that uses `RTSAILoadScreen`: the Library, Classic,
RA2, RTS and top-down, in menus and during a match. It is the web game's feedback: a picture of the screen taken when
the button is pressed, a red pen, a note, a topic and an optional rating. The report lands in the same private GitHub
issues, with "Desktop: " in front of its title.

## How a report travels

1. The player signs in once, in their own browser, on a page the game serves at `http://localhost:<port>/<secret>`
   (Google, or email and password). rtsai.net only accepts reports from signed-in players. The sign-in is stored in
   `rtsai-account.dat` in the Library's folder, so all the games share it. Windows encrypts it for that user.
2. The picture goes to Firestore (`feedbackReports/<id>`), under the same rules as the web game's.
3. `POST https://rtsai.net/api/feedback` opens the issue.

If sending fails, the note, picture and drawing stay in the form until they are sent. A one-player match pauses while
the form is open.

## Settings

`mods/rtsai/feedback/account.json` holds rtsai.net's Firebase web config. These values are public: the web game sends
them to every browser. Without the file the button does not appear. `localhost` must stay in the Firebase project's
authorized domains.

To test without the live site, set `RTSAI_FIREBASE_API_KEY`, `RTSAI_FIREBASE_AUTH_DOMAIN`,
`RTSAI_FIREBASE_PROJECT_ID`, `RTSAI_FIREBASE_APP_ID`, `RTSAI_SITE_ORIGIN`, `RTSAI_AUTH_EMULATOR` and
`RTSAI_FIRESTORE_EMULATOR`. `RTSAI_TEST_FEEDBACK=<seconds>` opens the form without a click.

To check the live service without a person: `RTSAI_TEST_FEEDBACK_NOTE=<text>` fills in the note and sends it once the
form is open, and `RTSAI_TEST_SIGNIN_PAGE=<file>` writes the sign-in page's address to a file instead of opening the
player's browser, so a script can sign a test player in there. Point `RTSAI_LIBRARY_SUPPORT` and `Engine.SupportDir`
at a scratch folder, so the check never touches a player's own sign-in or settings. Mark the note as a test: it opens a
real issue.
