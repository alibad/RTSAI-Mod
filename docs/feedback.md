# Feedback in the desktop game

The Feedback button sits at the top of every screen of every game that uses `RTSAILoadScreen`: the Library, Classic,
RA2, RTS and top-down, in menus and during a match. It opens the web game's form: a picture of the screen taken when the
button is pressed, a red pen, more screenshots, a voice note, files, a topic and an optional rating. The report lands
in the same private GitHub issues, with "Desktop: " in front of its title. Nobody has to sign in.

## How a report travels

1. The first report asks Firebase for an anonymous account, which holds no name or address. Its token is kept in
   `rtsai-feedback.dat` in the Library's folder, and every game on the computer uses it. rtsai.net takes three reports
   in ten minutes from each.
2. Pictures, the voice note and files go to Firestore (`feedbackReports/<id>`), under the same rules as the web game's:
   images, video, audio and text, up to 10 MB each.
3. `POST https://rtsai.net/api/feedback` opens the issue.

If sending fails, everything stays in the form until it is sent, and a retry skips the files that already arrived. A
one-player match pauses while the form is open.

## What differs from the web game

- **Voice notes** are WAV files recorded through OpenAL, because the engine's SDL library has no audio. Five minutes fit
  in 10 MB; the web game allows ten.
- **PNG** pictures can be drawn on when attached. JPEG and WebP pictures go along as files.
- **No dictation.** The web game uses the browser's speech recognition, which a desktop program does not have.
- **Linux** needs `zenity` or `kdialog` for the file window, and `wl-paste` or `xclip` to paste a picture.

## Settings

`mods/rtsai/feedback/account.json` holds rtsai.net's Firebase project and web key. They are public: the web game sends
them to every browser. Without the file the button does not appear.

To test without the live site, set `RTSAI_FIREBASE_API_KEY`, `RTSAI_FIREBASE_PROJECT_ID`, `RTSAI_SITE_ORIGIN`,
`RTSAI_AUTH_EMULATOR` and `RTSAI_FIRESTORE_EMULATOR`. `RTSAI_TEST_FEEDBACK=<seconds>` opens the form without a click.

`RTSAI_TEST_FEEDBACK_NOTE=<text>` fills in the note and sends it once the form is open.
`RTSAI_TEST_FEEDBACK_FILES=<path>|<path>` attaches files first, and `RTSAI_TEST_FEEDBACK_VOICE=<seconds>` records a voice
note first. `RTSAI_TEST_MICROPHONE=<OpenAL device name>` records from that device instead of the default microphone, so a
test can use a virtual one with a made-up sound. Point `RTSAI_LIBRARY_SUPPORT` and `Engine.SupportDir` at a scratch folder, so the check never touches a
player's own files. Mark the note as a test: it opens a real issue.
