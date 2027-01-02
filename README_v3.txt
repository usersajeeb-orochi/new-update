v3.1.17
  * Telegram login: v3.1.16 never reached any PC - its build stopped because a test called the live cloud bot. That test (and the Google config test) now stay offline, so the build publishes. The same tests had been sending a real "NAB Login Request" from a "test-pc" to the owner and the group on every build.
  * After a tap (or a timeout) the cloud takes the buttons off the Telegram login message and shows who approved or denied, so nobody taps an old request again. If the cloud is slow to wake up, the PC asks once more with a longer wait (the cloud never sends twice for one request).
  * Updates are checked at the lock screen too, so a login fix can reach a PC that cannot log in.
  * Lock screen covers the whole app again (it had turned see-through, showing the workspace behind the login card).
  * Icons back on buttons, toasts and status text that had gone blank when the emoji were removed (they show as SVG icons again); PDF Maker tool buttons, the Tk Up/Down and close buttons have labels again.

v3.1.16
  * Telegram login fixed properly: the cloud bot now sends the Allow/Deny buttons itself (auth bot, control fallback, admin + approval group) via /pc/ask, so a tap always lands on a bot the cloud reads. Before, the PC sent them with its built-in token and taps never reached the cloud - login timed out with no signal. Local sending remains as fallback if the cloud cannot send.

v3.1.15
  * Start-up intro animation restored. The warm-glass/neu recolours had put the three.js intro (particle NAB logo / neon tunnel / aurora pages) on a light field, where its additive-blended light washed out to near-invisible, and it also started behind the launcher cover so the opening was hidden. The intro is a dark cinematic stage again in every theme (only the accent follows the theme), it now holds until the launcher cover has faded (NABSTART, with a fallback), and the launcher itself draws its animated splash again (artwork card, dancing mascot, spinner) instead of a blank dark screen. Settings > Start-up toggles/style unchanged.

v3.1.13
  * Every-page UI audit: glass sidebar + neumorphism now verified/fixed on all 11 pages (Clip, Tracker, PDF, Mail, Search, Shots, Reports, Hunter, PR Value, Subs, Settings) plus overlay, intro and pet. Tool cards/tables/logs/chips that still looked flat bordered (black Shots terminal, PR stat blobs, calendar/mail/search rows) are now neu raised/inset; intro lost its orange/rainbow aurora for the slate neu field; Blue/Snow/Shadow/Neon/Nebula themes keep their accent on neu surfaces instead of collapsing to light. Same layout.

v3.1.12
  * Sidebar buttons fixed: depth layer teal drop-shadows removed from rail icons (they looked chunky dark-teal), clean thin neutral line icons + grey labels, black active, softer segmented track. Style 10 as picked.

v3.1.11
  * Canvas empty state cleaned: instruction text removed, only a subtle icon remains.

v3.1.10
  * Tab buttons fixed: no tan left. Every tab/button type (toolbar tools, Photoshop tabs, tracker tabs, PR/Hunter tabs, settings, chips, PDF tab Reorder/Settings tabs) now uses the glass/neumorphism style — segmented inset track with raised active thumb, flat toolbar tools inset when active, neu raised buttons. PDF tab tan field removed so its glass tabs no longer show tan. Same layout.

v3.1.9
  * New look, same layout (owner pick: sidebar button style 10 "Segmented Track"): sidebar only is glassmorphism — 80% transparent floating glass rail, blur, inset track with a sliding glass thumb on the active tab. Rest of the app is neumorphism + minimalism: same-colour surface, soft dual shadows, inset pressed/selected, Manrope + IBM Plex Mono fonts bundled. No emoji, no orange, no rainbow/gradient field, plain NAB wordmark. Slow-PC/quiet mode flattens blur and shadows.

v3.1.8
  * PDF Maker: five small sidebar footer buttons (theme, accent, sound, command palette, About) moved into Settings > Appearance.

v3.1.7
  * No emoji anywhere: every emoji removed from UI, toasts, dialogs and messages; icon-only buttons now use inline SVG, and icons.js converts any emoji arriving in data (paper names, backend messages) to SVG at runtime with a generic fallback. Guarded by tests/test_no_emoji.py (grep = 0).

v3.1.6
- PDF Maker sidebar cleaned: one panel, no duplicate rail, flat warm glass

v3.1.5
  * Sidebar rail cleaned up: one consistent line-icon set (no emoji/glyph mix), aligned 20px icons with 10px labels, uniform item height, one quiet active pill with orange icon, Settings separated by a hairline. Removed glass circles around icons, hover spin/scale and dock swell.

v3.1.4
  * Whole NAB now wears the PDF Maker v2.4.0 warm frosted-glass style: light warm glass with peach/pink ambient field is the default, Dark is warm plum; frosted 24px panels, white pill rows, glass pill/circle buttons, black pill primary buttons and the orange Save pill across Clip, tools, Settings, overlay and start-up. No backdrop blur (no sidebar flicker); slow-PC/quiet mode flattens the glow. The PDF tab follows NAB light/dark live.

v3.1.3
  * PDF tab is now the full standalone PDF Maker v2.4.0 (warm frosted-glass light/dark, editor tools, Quick PDF, split view, share, calendar, gestures, duplicate/blur, settings) embedded in NAB, replacing the simplified reorder screen.

v3.0.83
  * Overlay (mini window): new clips drop in with a 3D tilt, the clip follows the pointer with a glare, a stack of cards behind it shows how many clips are waiting, the category has a scroll wheel (mouse wheel changes it) with its neighbours shown above and below, a translucent page outline shows the typed size (W x H), and Save presses a green "SAVED" stamp and drops the card away.
  * Glass command bar (Ctrl+K) with depth; recent-saves stack now opens from the Recent (clock) button.
  * Smart focus: while you work on the canvas the side panels and rail step back (dim + soften).
  * Daily goal ring around the NAB logo (Settings > Comfort > 3D & motion > Daily goal); it turns gold when reached.
  * Team online row: small avatars of the PCs that are online (from the cloud server).
  * Quiet mode: the moon button (or Ctrl+Shift+Q) turns every 3D effect off at once and back on.

v3.0.82
  * Start-up: no more black wait. The first page is now tiny (12 KB instead of ~490 KB) and paints the moving aurora immediately; the 3D scene is loaded right after the first paint and takes over (falls back to the 2D intro if it is late).

v3.0.81
  * Google sign-in no longer asks for the client ID again: when the owner pastes the Desktop client ID once (Settings > Accounts > Google sign-in) it is also saved on the NAB cloud server and every PC / update reads it from there. The error text now says exactly what is missing.

v3.0.80
  * Mouse particles now move over the whole app (all screens including Settings) and are cut out of the canvas you are editing, so they never cover a clip.
  * Fly-to-folder: the category list scrolls to the category first, the row leans out and jumps up to catch the clip (+1 shows). Works even if the category was below the fold.
  * Hover the recent-saves button (clock) to see your last saves fan out as a 3D card stack; click opens the full list.
  * Reports: the daily analysis now shows draggable 3D bar charts (clips by paper, clips by category).
  * Login screen: soft moving aurora, a spinning ring that turns green when approved and shakes red when denied.
  * Settings > Comfort > "3D & motion" holds the switches for 3D depth and Mouse particles. The dock rail effect is gentler so nothing is clipped.

v3.0.79
  * New 3D depth layer (pure CSS 3D, no WebGL, light on every PC): cards tilt toward the pointer with a soft light glare, the left rail swells like a dock around the pointer, and a saved clip flies in a 3D turn into its category button. Settings > Start-up > "3D depth" turns it off.

v3.0.78
  * New: a glowing three.js particle swarm follows your mouse pointer on the Clip canvas (it trails behind when you move fast, fades while you draw a selection, and pauses on other screens). Settings > Start-up > "Mouse particles" turns it off. The start-up animations also react to the pointer now.

v3.0.77
  * New start-up animation built with three.js (bundled inside NAB, works offline): "Particle logo" (a spiral galaxy that snaps into the NAB logo), "Neon tunnel" (a warp flight through glowing rings and page frames) and "Aurora glass pages" (floating newspaper pages over a moving aurora). Settings > Start-up > Animation style picks one or "Surprise me" (random every launch). The launch screen is no longer a black screen: it starts at once, and PCs without WebGL get a soft animated aurora instead. Press any key to skip.
  * The name is now written "News Automation Bot" everywhere (window title, intro, About).
  * Small and scaled screens (for example 1366x768 at 125-150% Windows scaling): the Telegram login card, the left tool rail, Settings and the tool screens (Screenshot Bot, PR, PDF ...) are no longer cut off; they scroll instead.

v3.0.76
  * Photoshop mode now keeps everything from your normal workflow: the logo, the Page/Pos/Date header (both ON by default, the Logo button can still switch them off), the category bar and the Page / Position / Size line. Enter (or Save) saves the canvas into its category exactly like newspaper mode, with logo and header, and then closes that canvas so the next screenshot is ready. Ctrl+S / Ctrl+Shift+S additionally save a free file anywhere (also with logo and header when the toggle is on).

v3.0.75
  * New "Logo" toggle button on the Clip toolbar (or Ctrl+Shift+L): switches the paper logo + Page/Pos/Date header on or off, in newspaper mode AND in Photoshop mode. It controls the preview, the saved file and the size measure. Photoshop mode starts with it off; turn it on to get the logo and header on a Photoshop-mode save. The Header panel (logo size, header line, text size) stays available in both modes.

v3.0.74
  * Scan from a scanner: the new printer button on the Clip toolbar (or Ctrl+Shift+A) opens Windows' own scan window (preview, colour, DPI, like Photoshop's WIA import). The scan opens on its own canvas in Photoshop mode; Ctrl+S saves it. Every scan is also kept in Documents\NAB_Scans.

v3.0.73
  * Photoshop mode on the Clip canvas (the "Ps" button, or Ctrl+Alt+P). No logo, no Page/Pos/Date line, no category bar: just your layers, free to move anywhere.
  * Every image gets its own canvas (tabs on top). Ctrl+S saves: the first time it opens the Windows "Save As" box (name, folder, PNG/JPG); after that it saves in place. Ctrl+Shift+S always asks. Ctrl+E merges the layer down, Ctrl+Shift+E merges all visible layers, Ctrl+W closes a canvas, Ctrl+N makes a blank one. A dot on a tab means unsaved changes.
  * Screenshot Bot: "Send to canvas" opens every capture on its own canvas to cut out ads and noise. An option sends them automatically when a run ends.
  * Layers are RGB on a white background (no transparency yet).

v3.0.72
  * AI fixed. Groq switched off llama-3.3-70b, llama-3.1-8b and Llama 4 Scout in 2026, so Riko, the PR calculator's media detection and the headline checks had stopped answering. NAB now asks the NAB cloud first: Google Gemini, then OpenRouter free models. The API keys live only on the server (not in the app, not on any PC), and the server finds the current model names by itself.
  * Groq is now the backup (your own keys in Settings > AI) with the new models (gpt-oss); an old saved model name is replaced automatically.
  * Big screenshots are shrunk before the AI reads them (faster). The unused speech-to-text code was removed.
  * Web dashboard: an AI card with a "Test now" button shows which provider answers.

v3.0.69
  * "Sign in with Google" now has its Google client built in: NAB fetches it from the NAB cloud by itself, so nothing has to be entered on each PC.

v3.0.68
  * Google sign-in: anyone with a Google account may try. A new Google account gets 24 hours of access and the admin gets a Telegram message with Whitelist (staff), Viewer only, +24 hours and Block buttons. When the 24 hours end, NAB locks and the account is refused unless it was whitelisted. The same list is on the web dashboard.

v3.0.54
  * Phone clips know which day's paper they are for. When you press Use on a clip from another day, NAB switches its date to that day and tells you. Older-day clips are listed first and tagged "Paper of <date>".
  * A paper or category typed on the phone that NAB does not have yet is tagged "New paper" / "New category". Pressing Use asks to add it to NAB first.

v3.0.53
  * Drag and drop, smooth: drag a layer up or down to reorder it (the others slide out of the way; Esc cancels). Drag image files, or a phone clip card, onto the canvas: it shows a drop target while you drag. Paper logos now show faded in the paper list.
  * Phone clips arrive faster: the list checks every 6 seconds and only downloads new or changed entries, a sound and pop-up announce a new clip, the cloud server is kept awake, and Ctrl+Shift+N takes the next phone clip (opens its image and fills the fields).

v3.0.52
  * Phone clips now sit on the right of the Clip screen (the separate Phone tab is gone). Telecom industry, GP, BL, Robi, Teletalk and Edotco come first, each as its own group; everything else follows, bundled by paper. Press Use to fill the clip details. The Canvas & size card moved to the bottom of that column.

v3.0.51
  * Google sign-in is now open: anyone with a Gmail can join. A first sign-in creates a viewer account (look only); the owner can change its role, switch it off, or block an email in Settings > Accounts > Google sign-in.

v3.0.50
  * Sign in with Google (free). Settings > Accounts: add each person's Google email and paste a Google Cloud client ID once (steps in GOOGLE_SIGNIN_SETUP.md). The sign-in screen then shows a Google button that opens your browser.
  * Fixed: signing in with a NAB name and password on the lock screen was being blocked before sign-in.
  * Phone app: Google sign-in button, built-in paper and category lists until the owner PC uploads its own, separate column boxes that jump on after one digit, a smaller letter row, and 11 recent categories.

v3.0.49
  * Riko can now do things, not only explain. Ask in plain words: "find Bank clips from Prothom Alo this week", "is everything working?", "what is waiting from the phone?", "make today's report". Riko looks things up in NAB itself and answers from what it finds.
  * Anything that makes a file (a report) waits for your Confirm button. Riko never does it alone.
  * Bangla text for the daily screens, clearer keyboard focus and screen-reader names, reduced-motion support. Settings detail text can still be English.
  * Fixed: the packaged build now includes the account, archive, health, report, schedule, phone and agent modules.

v3.0.39
  * Start-up animation: the NAB layout assembles from boxy plates (blocks slide in and lock), then the NAB mark and spinning rings appear, with synthesised assembly sounds. It plays over the loading screen, so it uses time that was waiting anyway; if NAB needs longer, it holds on "finishing startup". Any key or click skips it.
  * NAB now opens full screen. F11 switches full screen on and off at any time.
  * Settings > Comfort > Start-up: turn the animation, its sound, or full-screen start on or off.
  * The animation is drawn in code (nab_ui\intro.html): no video file, nothing extra to download. Uses the Bahnschrift font that ships with Windows 10/11.

v3.0.38
  * Send clips to WhatsApp (free, no API): Recent saves > WhatsApp button on any clip, or Ctrl+K > "WhatsApp setup". Link once by scanning the QR code (WhatsApp > Linked devices); after that NAB sends through a hidden browser.
  * Works for groups (type the exact group name) and for a phone number with country code (your own number or anyone). Default chat, a different chat per category, send as file (full quality) or as picture, caption = file name.
  * Optional "send every saved clip automatically" (off by default).
  * Unofficial automation (WhatsApp Web): keep it to a few clips a day, ideally with a spare number. If WhatsApp changes its page and sending fails, Documents\NAB_WhatsApp\last_error.png shows what NAB saw.
  * Needs Playwright (already used by the Screenshot Bot) and Chrome or Edge.

v3.0.37
  * News Hunter is now a screen inside NAB (rail: Hunter). Each client has its own keyword set (any / all / never), look-back hours, sources, languages, repeat schedule and outputs (text file and/or Telegram).
  * Accuracy: Bangladesh-only filter from NewsBot (trusted .bd outlets, foreign and wrong "tower" stories such as Eiffel / control tower / high-rise fires dropped, Bangla-aware matching, Strict / Balanced / Wide). Built-in "Edotco / mobile towers" client with the NewsBot keyword list. Groq double-checks doubtful headlines and joins the same story told in Bangla and English.
  * Automation: "Auto" runs every client on its own schedule while NAB is open; each run writes a txt digest and/or sends a Telegram digest. Only new links are reported.
  * Speed: sources and keyword chunks are fetched in parallel; long keyword lists are split into several short searches.
  * Screenshots: tick results and press "Send selected to Screenshot Bot" (screenshots then flow into the PR Value Calculator Online tab).
  * Find similar: paste a headline/article and get the same story and follow-ups from other sites.
  * Fixed BUILD.bat: it was missing the AI, Riko, Screenshot Bot and PR modules (they would not have been inside NAB.exe).

v3.0.36
  * AI (Groq): Settings > AI holds the keys (several keys rotate when one is rate-limited), model names and a test button. Every AI feature has a normal fallback when AI is off or offline.
  * Riko / Sajeeb is now a guide: right-click her for Chat, a tip, "what have you learned" and quiet mode. She knows the whole app (riko_knowledge.md - edit it any time) and the current screen state, and she learns: tell her how you work (or type "remember: ...") and the notes appear under What have you learned, where you can delete any of them.
  * PR Value Calculator: drop images (print clips, website screenshots) or TV videos on each tab. Online = pixel width x height read from the image; Print = col x inch exact from NAB file names, estimated from your inch calibration otherwise; TV = video length in seconds. AI recognises the media name and page; "AI summary" writes the report paragraph.
  * Screenshot Bot: three attempts per link (slower each time), partial pages are used instead of failing, blank/blocked pages are detected, Google News links are followed to the real article, failure reasons are shown in plain words.

v3.0.35
  * Metadata (category + Page / Position / Size) is now one shared state: the app and the mini overlay always show the same thing, both ways, instantly.
  * Esc deselects the armed category in the app and in the overlay (and clears it everywhere).
  * Overlay now calculates size like the app: Size width follows the Position columns, and an "approx. inches" chip with a Use size button.
  * Delete a wrongly grabbed clip at once: trash button (app dock + overlay thumbnail) and Ctrl+Delete (Ctrl+Shift+Delete = all clips). Ctrl+Z brings it back. Rebindable in Settings > Hotkeys.
  * Reopening a saved clip now removes the old logo/header band automatically and fills paper, page, position, size and category.
  * Riko roams the whole window (no more top-of-screen bias), random idle spots, random start position, ledges across the page area.
  * Speed / stuck fixes: preview no longer holds the document lock while rendering, typing in Page/Position re-renders less often, overlay polling slower, browser address-bar reading can no longer freeze the clipboard monitor.
  * New tools: Screenshot Bot (was Nitro PR Engine) and PR Value Calculator (was PR_Value_Calculator.xlsx) with automatic rate lookup, import from saved clips / screenshots, xlsx export.
  * Removed unused window helpers and a dead mail function; added a polish stylesheet.
  * Install for the new tools:  pip install openpyxl playwright playwright-stealth   (Chrome or Edge is used; otherwise: playwright install chromium)

NAB 3.0.0
BUILD: put app_icon.ico, Logos\ (and canvas_bg.png if you use it) next to BUILD.bat, run BUILD.bat. The Google key
file in this folder is bundled INTO NAB.exe. KEEP THIS FOLDER PRIVATE - never push it to GitHub or share the zip.
Release: tag v3.0.0, upload build_output\NAB.exe and nab_updater.exe.
If the new window ever fails to open, NAB falls back to the old window by itself. Manual: NAB.exe --classic
Switch NAB <-> browser: Ctrl+Alt+N. Mini overlay appears when NAB is minimized (button in the top bar toggles it).


=== v3.0.1 ===
- Tracker, Subscriptions, PDF Maker and OCR Search are now screens inside the app (left rail), same look and speed. No Tk windows.
- Tracker end-of-day prompt appears when you close NAB; subscription reminder shows once a day at startup.
- Canvas + Move tool, size panel, separate Page/Position/Size boxes with auto-jump (Position jumps when "1-3" is complete, Size on Enter or after typing a valid size).
- PDF Maker runs in a thread pool inside NAB (no second process). Settings tab edits the same nab_pdf_config.json.
- OCR Search needs Tesseract installed (UB-Mannheim build, tick Bengali). Index: Documents\nab_ocr_index.json.
- Batch mode is still the classic window:  NAB.exe --classic
- KEEP THIS ZIP PRIVATE: it contains the Google key. Never push it to GitHub. Release: tag v3.0.1 with NAB.exe + nab_updater.exe.
- If paper detection misbehaves: Settings > Detection shows what the monitor sees (tab title, URL, clipboard).
- Added after audit: Levels dialog (brightness/contrast/gamma), Magic wand (W; Shift+click = wider), Settings > Upload older days, Ctrl+K entries open in-app screens.
- Not ported from classic: canvas background image picker, right-click category menu (use Settings > Categories), Batch mode (NAB.exe --classic).
- IMPORTANT: put your Logos folder (Daily Star.png, TBS.png ...) next to BUILD.bat before building. The zip's Logos folder is empty. BUILD.bat warns if it is.

=== Build 3 (13 Oct) ===
- Position and Size are now two one-digit boxes each: type 1 then 5 -> "1-5"; 2 then 7 -> "2x7". No symbols needed. Page -> Position -> Size jump automatically; Enter on the last box saves.
- BUILD.bat: fixed the quote bug (".""=="" was unexpected"); icon is optional; installs from requirements.txt.
- Logos: your 38 logo files are in Logos\ (bundled). Settings > Newspapers shows how many were found and where it looks.
- Browser extension: RELOAD it in chrome://extensions (version 1.1). NAB's listener no longer needs the websockets package.
  Settings > Detection shows: listener status, whether a browser is connected, the last clipboard/window it saw. Log file: Documents\nab_log.txt
- Overlay is created at startup (hidden) and shown when you minimize NAB or click the overlay button.

=== Build 4 (v3.0.3) ===
* Size box: second number may be 2 digits (8x16); wider box in app and mini window.
* Papers: emojis no longer shown; semibold font. "Paste shot" button = logo from a screenshot (Win+Shift+S, then click it).
* nab_log.txt is temporary: emptied at every start, max 200 KB. Detection table keeps only the last 40 rows in memory.
* Mini window: resizable (bottom-right corner, size remembered), double-click returns to the app, empty state instead of the header page after saving.
* Clone stamp (key S): Alt+click source, paint over what to hide. Toolbar compacted so Paste is always visible.
* Settings -> About: illustrated user manual + credit.
NOTE: the zip contains the Google key file - keep it private, never push to GitHub.

=== Build 5 (v3.0.4) ===
Metadata:  Size 2nd box takes decimals (4 x 3.5) · Alt+1..9 adds more categories to one save · Ctrl+Enter / ↺ repeats the last Page-Position-Size ·
           Page is read from the ePaper tab address/title when it shows it (dashed box; per-paper pattern in Settings -> Paper defaults).
Size:      "Smart size": best JPEG quality under 500 KB (over-4 MB sources aim ~780 KB), reduces dimensions slightly only if needed; shown in the status bar.
Detection: Detection test (Ctrl+K or Settings -> Detection) · "Which paper is this?" prompt for unknown sites · extension status dot (bottom right) · first-run Setup guide.
Editor:    Invert selection (Ctrl+Shift+I) · Straighten (auto-deskew) · Remember area / Clean-up per paper · smart trim on paste (instant paste, trim runs in background)
           · Calibrate inches -> live size in inches · Ctrl+Shift+C copies the last saved clip, Ctrl+Shift+F opens its folder.
Safety:    crash-safe draft (restore offer at next start) · daily + after-update settings backups (Settings -> Backups) · 10 s undo window (Ctrl+Z).
Sync:      uploading settings needs Telegram approval (30 min per approval); downloading is free. File = nab_settings_sync.json in the built-in Drive folder.
Upload:    master switch "Upload clips to Google" (OFF by default in this build) in Settings -> Sync / General.
Comfort:   slow-PC mode (auto), overlay opacity + snap to edges, missed-save guard (taskbar flash + reminder), keyboard-focus rules, recent-saves keyboard (arrows, R retag, O open folder, Del, Enter).
Memory:    shorter undo history after saves, heavy copies released, faster first paste (cv2/numpy warmed in background).
NOTE: the zip contains the Google key file - keep it private, never push to GitHub.

=== v3.0.5 (overlay fix) ===
Overlay: clips now show (it used a stale clip count); refreshes when shown/focused and every 1.5 s; resize grip (bottom-right) and header drag now use native Windows tracking.
Clip view: the selected categories now sit big and highlighted at the top of the category list (stacked if more than one, with a pop animation).

=== v3.0.6 ===
Fixed: saving a very large clip as JPEG could fail with "broken data stream" (JPEG buffer too small). Audit: API fuzz, key/mouse fuzz of clip view, overlay, settings, tracker: no other errors found.
Selected category: big highlighted stack at top of the category list.

=== v3.0.7 ===
Duplicate names: the _2/_3 now goes at the very end ("..., Date-14-10-2026_2.jpg") so it is never confused with the Position. Retag/recent list understand it.
Motion + colours: softer blue-violet palette and gradient Save/active tools; page fade-in, modal/menu/toast pop, button hover lift and press, save-button tick, new layer / recent-save slide-in, valid-field pulse, KB count-up, overlay thumbnail fade. Only opacity/transform; off in slow-PC mode and with Windows reduce-motion.

=== v3.0.8 ===
More motion: app fade-in at start, category rows stagger in, selected category/quick-key pop, hover slide on category/layer/recent rows, nav icon bounce, new clip fades onto the canvas, floating empty-state icon, command bar scales in with staggered results, Settings pages stagger their cards, overlay category pop. All opacity/transform only, 120-350 ms; disabled in slow-PC mode and with Windows reduce-motion.

=== v3.0.9 ===
Overlay move/resize: the page no longer takes part (its mouse handler blocked the window drag). A background watcher now moves the overlay when you press on its top strip and resizes when you press the bottom-right corner (native, follows the cursor, remembers size and position).

=== v3.0.10 ===
Overlay: moving is back to the original window drag (header strip) that worked before; the bottom-right corner resizes natively (page + background watcher). Log lines "overlay: ..." in Documents\nab_log.txt show what happens when you press the corner.

=== v3.0.11 ===
Overlay ROOT CAUSE FIXED: its container shared the id "ov" with the clip-canvas layer (CSS pointer-events:none), so the whole mini window ignored the mouse (no resize, no buttons). Renamed.
Overlay: new close button (Shift+click = turn the mini window off), size button cycles Small/Medium/Large, Settings -> Comfort has "Show it when NAB is minimized" + Small/Medium/Large; resize by dragging the bottom-right corner.

=== v3.0.12 ===
Page field no longer jumps to Position by itself (main window and overlay). Tab or Enter moves on; Position still jumps to Size once it reads e.g. 1-3.

=== v3.0.13 ===
Browser extension setup: first-run question "Set up the browser extension?" -> NAB copies the bundled extension to %LOCALAPPDATA%\NAB\extension, opens Chrome/Edge/Brave on the extensions page, copies the folder path, and ticks itself green when the extension connects. Also: Settings -> About -> "Set up the extension", Ctrl+K -> "extension", Setup guide step.
The extension folder is now bundled in the EXE (BUILD.bat --add-data NAB_TabReporter). About has an illustrated tutorial (ext1-3.png) + troubleshooting. Browsers cannot install extensions silently, so the user does 3 clicks.

v3.0.14 — Riko the fox mascot (Settings → Comfort → "Riko the fox"; off by default, never on slow PCs).
  Reacts to paste, category pick, save, failed save, unsaved-clip reminder and uploads; click, tickle (4 fast clicks),
  drag and throw her; naps after 45 s. Hops into the mini window when NAB is minimized and back when restored.
  Ctrl+K: "Riko: show or hide the mascot" / "Riko: dance!". Never blocks clicks. Windows-only untested: the hop between real windows.

v3.0.15
  Riko is now a small AI: she plans routes over the app's buttons and panels (walk, jump, climb, drop), follows your cursor,
  walks to what just happened (save button, categories, status) and rests when tired. She never goes over the metadata strip
  (Page / Position / Size / Save) in the main window or the mini window.
  Suggested crop is applied automatically on paste (Settings → Clipping to turn off) and keeps a margin around the text.
  All emoji / symbol icons replaced by one set of clean icons; toolbar and small buttons are now round.

v3.0.16 — Riko is drawn pixel-exact for your screen (pre-shrunk per size/DPI), no blur from idle breathing or fractional positions.

v3.0.17 — new high-resolution Riko (20 poses): walks sideways, climbs showing her back, points at what happened, thinks, sips bubble tea, hugs a heart when tickled, sad when a save fails.

v3.0.18 — Riko: 4 outfits (Riko Blue, Snow, Shadow Cat, Neon Cat; Settings → Comfort, or Auto: she changes by herself), ~27 poses, runs on long trips, no more backward walking, cleaned sprites (no stray pieces), can stand on the top panel, standing idle pose.

v3.0.19 — Riko Plus (Settings → Riko): clip carrier (she carries the pasted clip and delivers it to Save), daily counter + goal +
  streak + milestones, smart reminders (missing category/page), Tracker deadline nudge, auto quiet mode while you clip fast,
  moods (sleepy at night, sulks if ignored, break/water reminders), special days (New Year, 21 Feb, 26 Mar, Pohela Boishakh,
  16 Dec ... + your own dates for Eid etc.), outfit unlocks (optional), mini-games (Catch Riko, Clip rain), optional sounds,
  your own lines, Bangla/English/Mixed lines, tips, stats, snack, petting, talkative level, hide/quiet timers. Ctrl+K: "Riko: ..."

v3.0.20 — Authorization + Riko Care.
  Lock screen: two ways to sign in — "Authorize by group" (request goes to the Telegram group) and "Authorize by owner" (owner's private
  chat only). Optional reason shown to the approver. Owner-only "Allow for today" remembers this PC until the set time (default 23:59).
  Quick re-login grace window after an accidental close (default 10 min). Settings → Comfort → Sign-in sets default mode, grace, time.
  Settings-sync approval stays owner-only. New file: nab_session.py (signed per-PC session file).
  Clip: Alt+] / Alt+[ (or Ctrl+K) switch the armed category and keep Page / Position / Size and your cursor.
  Riko (Settings → Riko → Care): tracker watch (papers not clipped yet), pre-save check, end-of-day wrap-up, moods that carry over
  between days, rare surprises, reacts to the chosen category (+ your own lines "Category=line"), "where was I" after a long break,
  shortcut trainer, practice mode (Ctrl+K → Riko: practice mode). Not in this build: Riko outside the NAB window (desktop pet).

v3.0.21 — Desktop pet (experimental, OFF by default; Settings → Riko → Care). A small transparent always-on-top window (150x210) where Riko
  walks along the bottom of the screen while NAB is not in front. It only covers its own footprint, never the whole screen. Hidden on
  slow-PC mode, while locked, and while the overlay is showing. New file: nab_ui/pet.html. Windows only; if the window shows a solid
  box instead of being transparent on your PC, turn the setting off and tell me.

v3.0.22 — Dark-mode fix: dropdowns, checkboxes and text boxes now follow the theme (were white / unreadable in dark). New themes based on
  Riko's skins: Riko Blue, Snow (light), Shadow Cat, Neon Cat — Settings → General → Theme, or Ctrl+K → "Theme: ...".

v3.0.23 — Send by mail (new "Mail" tab, Ctrl+K → "Open Send by mail").
  Groups (Beximco, United, Pride, BAT, Xiaomi, ASK, Telecom industry, Edotco industry are pre-made; add, edit or delete your own).
  Each group: source folders of the day, send as PDF / JPG / ZIP, "ZIP if large" (more than 20 files or 20 MB, editable globally and per group),
  To / CC / Bcc lists, ZIP name, folder name inside the ZIP, an extra file inside the ZIP (e.g. link.txt), own subject/message, on/off.
  Edotco industry = the Telecom folder zipped under the name "Edotco industry" with link.txt inside. Telecom keeps its sub-folders.
  "Prepare files" runs the existing PDF maker for PDF groups and builds the ZIPs (in <day>\OutputMail). Preview emails, Send test to me only,
  Send all (with confirm), live progress, Retry failed, send log, optional Telegram note and Bcc copy.
  Mail over the max size (default 24 MB): split into parts, or Google Drive link (Gmail only; needs link sharing allowed).
  Account: Gmail / Workspace (needs an app password, not the normal password) or any SMTP mail. The password is stored only on this PC
  (Windows DPAPI) and is never in the settings file. Export / Import of all mail settings as text. New files: nab_mailer.py, nab_mail_host.py,
  nab_ui/tool_mail.js, tool_mail.css.

v3.0.24 — Mail: Gmail app passwords typed with spaces (as Google shows them) are accepted.

v3.0.25 — Mail: choose exactly which files each group gets. In the group editor, tick a whole day folder (Beximco, United Group, ...) or only some
  items inside it, using the PDF maker's own logic: the folder's main PDF, each sub-folder PDF (Bank, Cement ...) and the combined PDFs
  (Banking & Finance, Power Energy & Mineral). A group can mix folders, e.g. United Group = its own folder + Beximco's Bank PDF.
  PDF groups get those PDFs, JPG / ZIP groups get the images or folders behind them. Mail now builds its PDFs per item, so two folders that
  have a sub-folder with the same name (e.g. Bank in Beximco and in United Group) no longer overwrite each other: the second one is named
  "... (United Group).pdf". NOTE: the stand-alone PDF maker itself still writes both to the same file name.

v3.0.26 — Mail: group editor is now PDF-first. Send as / If large are at the top; below is a searchable list of PDFs grouped by their folder,
  with "all / none" per folder. Tick exactly the PDFs a group should get (e.g. Beximco group = Bank, Economy, LNG, LPG, Mineral ... but not
  Banking & Finance). PDFs the PDF maker only puts inside a combined PDF (Economy, Finance, LPG by default) are offered as their own PDFs too.
  The list also remembers PDFs from the last few days, so you can set a group up when today has no clips yet. JPG / ZIP groups still have
  a "whole folder" tick.

v3.0.27 - Send by mail: files per group are chosen by PDF NAME (PDF maker names), not by folder.
  * Group editor: tick PDFs from one flat list (search box). "Everything not taken by another group" = catch-all.
  * Defaults: Pride Group = Pride Group PDF only; United Group = United Group + Banking & Finance + Power, Energy & Mineral PDFs;
    Beximco group = everything else. New categories land in Beximco automatically.
  * Mail settings > "Restore default groups" loads these rules and keeps receivers of same-named groups.

v3.0.28 - Riko replaced by "Sajeeb" (placeholder character).
  * New skin nab_ui\mascot\sajeeb: one placeholder image per pose + multi-frame sets (walk 3, run 3, dance 2, celebrate 2, sleep 2).
    Replace the files with your own (same names, .webp). See README.txt in that folder. Frame lists are in mascot\skins.json.
  * Name tag always shown under him (Settings > Sajeeb > name, can be switched off). Desktop pet shows it too.
  * The old fox skins stay in the folder but are hidden. Chat lines that said Riko/fox/tail were changed.

v3.0.29 - Send by mail reads the real PDFs in <day>\OutputPDF (it no longer makes any PDF itself).
  * Pride = Pride Group PDF; United = Banking & Finance + Power, Energy & Mineral + every PDF made from the United Group folder;
    Beximco = every PDF not taken by another group. Telecom = Telecom folder zip. Edotco industry is switched OFF by default (send by hand).
    BAT / Xiaomi / ASK = all JPGs of their folder. "Restore default groups" in Mail settings loads these (receivers are kept).
  * Smart checks from earlier sends: usual file missing today, new file, far fewer/smaller than usual, receivers changed. Shown as "check" in the list and in the confirm box.
  * Character files are now editable in Documents\NAB Mascot (placeholders copied there on first run, never overwritten). Settings > Sajeeb > Open character folder.

v3.0.30 - Real Sajeeb character from your two sprite sheets + fix for the Telegram "Streak broken" spam.
  * Streak message was sent every minute (no once-per-day guard). Now once per day, remembered on disk (nab_streak_day.txt).
  * Sajeeb: 65 frames cut out of the sheets, upscaled 3x. walk 7 / run 7 (steps follow the distance walked, so feet do not slide),
    jump 7 (frame picked by speed up / down + landing), climb 4, dance 7, celebrate 4, wave 2, phone 2, sleep 2 (breathing),
    plus poses: laptop, umbrella, tea, cat hug, angry, sad, love, shy, thinking, peek and more. Idle poses are picked at random.
  * Settings > Sajeeb > Character: Sajeeb or Riko (the fox, with her outfits). Name tag follows whichever is chosen.
  * Pictures live in Documents\NAB Mascot\sajeeb. A new picture set backs up the old folder to backup_<date> first.

v3.0.31 - Sajeeb walk / run / climb fixed: the pictures face left (he was walking backwards). Walk, run and climb are now single pictures with Riko-style bobbing; climbing uses the back view.

v3.0.32 - Faster start and close, size auto-fill, desktop pet removed.
  * Start: the window opens at once with a skeleton screen; the engine, tools and local server load behind it (nab_main.py).
    The page shows its own skeleton until the first data arrives. Status text changes if loading takes long.
  * Close: windows vanish immediately, shutdown has a 4 s limit; the end-of-day tracker check shows "Closing NAB..." at once and gives up after 8 s.
  * Overlay: hide/show is a native Win32 call (cannot fail or hang) and the toggle looks at the real window state.
  * Position a-b fills the first Size field with b-a+1 columns (1-3 = 3, 2-6 = 5, 4-8 = 5); cursor goes straight to the height.
  * The desktop pet (Sajeeb outside the NAB window) is removed.
  * BUILD.bat leaves out unused big libraries (smaller EXE = faster unpack).

v3.0.33
- Startup: optional native splash (splash.png + BUILD.bat --splash) shows instantly while the one-file exe unpacks; closes when the NAB window is up. If it still feels slow, build --onedir (needs updater change).
- Auth screen: "Open Telegram group / bot chat" button.
- Sajeeb: new meme, quote, phone/tea/umbrella/laptop activities (English + Bangla). Settings > Memes, quotes and fun activities. Ctrl+K: "Sajeeb: ...".

v3.0.33 (launcher)
- NAB_Launcher.exe (source: NABLauncher.cs, built by BUILD.bat with the C# compiler that ships with Windows). Shows an animated splash instantly, starts NAB.exe, and closes the splash when NAB signals its window is up (named event Local\NAB_Splash_Ready). Put your desktop/taskbar shortcut on NAB_Launcher.exe. Keep it in the same folder as NAB.exe.
- Auto-update still replaces NAB.exe only; after an update, nab_updater.exe reopens via the launcher if present.
- The login screen has an "Open Telegram group" button (invite link in nab_telegram.TG_GROUP_LINK, or registry TGGroupLink).

v3.0.34 - one-folder build, installer and folder updater
- BUILD.bat now builds a ONE-FOLDER app (pyinstaller --onedir): build_output\NAB\ holds NAB.exe, NAB_Launcher.exe, nab_updater.exe and _internal\. No unpacking at every start.
- NAB_Setup.exe (Inno Setup, per-user install into %LOCALAPPDATA%\Programs\NAB, no admin needed). BUILD.bat runs it when Inno Setup 6 is installed (NAB_Setup.iss).
- NAB_win.zip is the auto-update package: a running NAB downloads it from the GitHub release, unpacks it to <install>\_update, closes, and nab_updater.exe (a temp copy) swaps the files, keeping the old version in _old for rollback, then reopens via NAB_Launcher.exe.
- Release assets to upload each time: NAB_win.zip and NAB_Setup.exe. Old one-file copies (v3.0.33 and older) cannot auto-update into this layout: install once with NAB_Setup.exe.
- Login: removed the Telegram link buttons and emoji icons from the lock screen. Request buttons: group has Allow / 2 Hours / Remember today / Deny; owner has Allow / 2 Hours / Remember today / Remember for days / Deny (days in Settings > Sign-in, default 7).
- Window title bar now follows the theme colour (DwmSetWindowAttribute; exact colour on Windows 11, dark/light on Windows 10). API: titlebar.
- Launcher splash uses the real transparent PNG (per-pixel alpha) with a soft dark shadow behind it for legibility, an animated spinner and Sajeeb dancing (splash_mascot.png strip, built from dance_1..7).
- Window is framed again (the frameless try showed no window buttons on the test PC). The native title bar switches black (dark themes) / white (light themes) through DWM; the window handle is taken from the real window (sh.main.native) and failures are written to the log.
- Light themes now show the transparency chessboard on the canvas.
- Tracker: "Open sheet" and "Sync from sheet" buttons. The tracker now READS the Google Sheet (current + previous 2 months) when it opens (at most every 2 min) and on the Sync button: days missing here, or marked "not submitted" here, are filled from the sheet; papers found only in the sheet are added to the list. A day already submitted on this PC is never overwritten (counted as "differ").
- Sheet writes now find each paper's row by NAME (column B) instead of list position, and append new papers at the bottom.
- Tracker sync fix: only real newspaper rows are read (stops at the first total / note / blank / numeric row under the list; names must contain letters and must not start with Total, Extra, Grand ...). Every sync rebuilds the days it pulled earlier and removes junk names (numbers, "Total = ...") that an earlier sync added to the paper list.

v3.0.40
- Start-up is one flow: dark launcher screen, then the intro built from the real NAB layout and colours, then the app (no old splash, no blank gap).
- Papers: add/rename/remove/reorder save instantly; the papers file is backed up (.bak and daily copies) and never replaced by defaults. Paper menu has "Add or edit papers".
- Metadata overlay jumps to the size height field like the main app.
- WhatsApp: Settings > WhatsApp; pictures are sent as files (original quality) by default; the link is kept in the saved profile; sending tries several send-button selectors and Enter. Untested against the live WhatsApp Web.
- Sync: only the OWNER PC uploads (made owner once with Telegram approval). Every other PC downloads automatically, including a fresh install. Optional Settings ID gives each person their own settings set.

v3.0.41
- Start-up is light: no spinner, no continuous animation, ~3 s, fewer plates, only transform/opacity (gentle on weak GPUs). Launcher is a still dark screen.
- NAB opens as a normal maximised window (never borderless full screen). F11 still toggles full screen.
- Date button: new in-app calendar (the browser date picker did not open).

v3.0.42
- Update screen: animated progress while unpacking, and the app now really quits so the updater can finish (before, it could hang on "Launching updater").
- Overlay: Ctrl+Z within 20 s undoes the last save and puts the metadata back for fixing.
- Page field: a single digit becomes two (7 -> 07).
- Ctrl+K (app and overlay): category search. Tab/arrows move, Enter selects, Alt+Enter adds to a batch and lets you pick another.
- New intro: glass shatters, arc reactor spins, lightning pulls the real UI panels into place, sparks on landing.
- WhatsApp: reopens and retries once if the browser closes during a send; normal browser identity.

v3.0.43
- Fixed the Telegram /restart loop: the command is now marked as read before restarting, and commands sent while NAB was closed are ignored at start.

v3.0.44
- Category search moved to Ctrl + numpad plus. Ctrl+K is the command bar again.
- Telegram sends wait and retry when Telegram's flood limit (429) is hit.

v3.0.45
- Updater safety net: if a new version never starts, the old files are put back (the update is still required; nothing lets a PC stay on an old version).
- The previous run's log is kept (nab_log.prev.txt) so a crash can be read. Telegram: /health and /log.
- Style polish: focus rings, depth, hover/press feedback, thin scrollbars, tidier settings headings. Reduced-motion respected.

v3.0.46 - Accounts, WhatsApp queue, self-check
 * Accounts (Settings > Accounts): named logins with owner / staff / viewer roles, activity log, password reset, lockout after wrong passwords. Made on the owner PC, downloaded by every other PC. Telegram approval still works.
 * WhatsApp: double-click-safe Retry, send queue with Sent/Failed status, link health, repeat-send guard, all sending options in Settings, browser restarts cleanly if it closes mid-send.
 * Self-check (Settings > Self-check): clock, internet, update server, Drive, Telegram, WhatsApp, disk, tools, backups, accounts.
 * Backups now include accounts and WhatsApp settings (30 kept).
 * The Google key is no longer in the repository; the build writes it from the GDRIVE_KEY_JSON secret. Automatic tests run before every build.

v3.0.47 - Stage 2: archive and search
 * New clip archive (SQLite, Documents\nab_archive.db): every saved clip with paper, page, position, size, date, category and who saved it. Built from file names and folders, no OCR needed. Old OCR text is taken over automatically.
 * Search screen: words plus filters (paper, category, page, saved by, date range), saved searches as one-click buttons, export to Excel or CSV (Documents\NAB Exports), copy results.
 * Find duplicates: groups of look-alike clips with Open and Delete.
 * Save-time warning: if a new clip looks like one already saved, a warning shows which one (nothing is blocked).
 * Batch mode (Ctrl+K, Batch: open a folder of images): opens a folder of page images one by one, the next opens after each save.

v3.0.48 - Phone queue: clips typed on the phone app (NAB Metadata) wait in a new Phone screen; Use fills paper, page, position, size and category. Epaper address for each paper. Report builder (stage 3 part).
3.0.55: phone Drive folder default changed to the new folder; phone app icon matches desktop emblem.
3.0.56: Drive writes sign in as the folder-owner Gmail (nab_drive_user.json) instead of the service account (no storage quota); phone queue reads no longer collide (SSL errors fixed).
3.0.57: Phone clips: Delete, Put back after Use, drag to reorder, paper logo on each clip, category and position highlighted, Use no longer waits for Drive. Detection pop-ups only when the paper changes. Auto-grab of copied images retries and runs before detection (no more missed copies). Classic window and batch mode removed. Tracker error-handler bugs fixed.
3.0.58: Daily news analysis: one Excel file per day (every clip, paper x category heat map, charts for papers, categories, hours and a 30-day trend, written findings, missing papers). Made every day at 23:30 and put in the shared Google Drive under "NAB Daily Reports"; also a button in Reports. Scheduler gets the "Daily analysis" kind and a "Google Drive" delivery. Tamper protection for accounts, blocked PCs, sessions and the Telegram token (build secret NAB_SECRETS_JSON required).
3.0.58 (addition): the daily archive is also a Google Doc: every clip grouped by paper with page, position, size, category, person and time, uploaded to Drive as a Google Doc (the Excel stays on the PC).
3.0.59: Telegram approvals work for many PCs at once: the cloud bot is now the only program reading Telegram, and each PC asks it for the answer to its own request (before, all PCs fought over one token and taps were lost). New bot commands: /live (live screen view in one self-updating Telegram message with zoom areas, faster/slower, pause/resume NAB, lock screen, stop), /ask (Riko answers from the archive), /lock, /health, /daily (build the daily Google Doc and report). Screenshot/pause/resume/restart from the cloud bot now reach the PCs. AI: keys are no longer inside the program; free Gemini key or anonymous backup in Settings > AI; Riko gets a daily_summary tool.
3.0.60: WhatsApp 'send as document' now uses WhatsApp's Document entry, so clips arrive as full-quality files. If that entry cannot be found NAB reports an error instead of falling back to the compressed photo path.

3.0.61 - Telegram login at start-up switched off for now (NAB opens straight away); to be re-enabled after approval is fixed.
3.0.62 - With login off NAB now opens at once, without showing the login screen.
3.0.63 - NAB_Setup.exe installer is now built with every release (installs the WebView2 runtime if missing, so NAB opens in its own window with the overlay).
3.0.64 - Launcher black cover can no longer stay: ends after 20 s, Esc or a click closes it, and Edge mode signals it. Start-up errors now keep their full traceback in the log.
3.0.65 - Telegram login back on (approval goes through the cloud bot, so several PCs can log in at once).
3.0.66 - Update check no longer uses the rate-limited GitHub API; restored acct_is_owner_pc (login/account screen error); Telegram /sessionend locks NAB and asks approval again; block/unblock/log/broadcast commands from the cloud bot now work on the PC; quieter start-up log.
3.0.67 - Admin tools moved to the web dashboard (Settings > Accounts is read-only here); blocked PCs can no longer reopen (cloud block list is checked, locked PCs stop keeping the grace window alive); login request falls back to the owner chat when the group is unreachable; accounts file repair button; update check fixes.
3.0.84 - More 3D: Reports pages turn like a book (papers bars, categories bars, rotating activity globe of clips per paper); categories bend like a curved shelf as you scroll; paper-corner peel on the canvas shows the selected category; Tracker papers rise when received; glass cards over a slow colour field that flashes on every save; 3D rail icons; mouse wheel scrolls the toolbar. All respect Quiet mode / 3D switch. Fixes: unused code and duplicate imports removed, globe resizes when shown.
3.0.85 - Spatial room: every screen has a place in one 3D room (Clip desk centre, Paper wall right, Reports table below, Settings shelf left...). Clicking the side rail, Ctrl+K or Ctrl+Alt+arrows glides the camera there: the screen you leave slides back while the next flies in, over a floor grid that moves with you. A small room map in the top bar shows where you are and jumps on click. Switch in Settings > 3D & motion (also off in Quiet mode).
3.0.86 - Photoshop-style selection: the picture scrolls while you drag a selection near the edge or with the wheel (long images), Shift adds to the selection, Alt subtracts from it. Particles replaced by star map (constellations and asterisms that wake when the pointer comes near; no WebGL download). Soft fade between screens instead of the 3D swipe. Removed heavy blur and the animated background that made the app lag. Category list and Recent saves are raised 3D slabs. Riko: cloud call retries once after a cold start and shows "still thinking". The pencil next to Categories now opens the category editor (it did nothing before).
3.0.87 - Login is decided by the cloud server. Approve (Allow / 2 hours / Remember today / days), extend, close and block are kept on the server per PC; files in Documents or the app folder can no longer grant, extend or restore access (a forged or deleted file changes nothing, the cloud is asked at every start and every 30 seconds while open). New Telegram commands: /approve [pc] [2h|1d|7d], /extend [pc] [30|2h|3d], /close [pc|all] (also /sessionend). 10 denials block a PC on the server. If the server cannot be reached a start is allowed only for 10 minutes after its last yes and an open session locks after 30 minutes without an answer.
3.0.88 - New look. Categories: flat rows with a colour chip per group, guide lines down the sub-categories, a glowing bar on the armed one, fold/unfold per group (the 3D slabs are gone). Fix: the saved clip now flies to the exact sub-category row, not the group. The star map is no longer an overlay: it is the room behind the app and the panels are frosted glass over it. New: light follows the pointer inside cards and panels, buttons press and spring back, the primary button is a soft raised key, new Nebula theme (Settings > General > Theme).
3.0.89 - Browser extension works on every major browser. One background.js runs as a service worker (Chrome, Edge, Brave, Opera, Opera GX, Vivaldi) and as an event page (Firefox 121+, manifest.firefox.json). Settings > About > Setup guide now lists those browsers and has its own 3-step flow for Firefox (temporary add-on; the README explains permanent options). Extension version 1.2.
3.0.90 - Project knowledge base: handoff/ generator builds one Google Sheet (17 tabs: rules, architecture, modules, APIs, cloud routes, Telegram commands, tests, open items, ideas, update process) so a new chat starts with full context. Refreshed at every version push. No change to the app itself.
3.0.91 - Release fix: the automatic build was failing since 3.0.87 (a test called the live cloud and timed out on the build machine), so 3.0.87-3.0.90 were never published and PCs stayed on 3.0.86. Tests no longer touch the network. This release contains everything from 3.0.87 to 3.0.90.
3.0.92 - Connect Claude to NAB. Settings > Claude (off by default): lets Claude Desktop or Claude Code search your saved clips, list papers and categories, read the daily summary, run the health check, see the phone queue and schedules (and make report files if you allow it). It works only on this PC, only while NAB is open and signed in, needs a secret key, and cannot change or delete clips. One click adds NAB to Claude Desktop; for Claude Code there is a copy-paste command.
3.0.93 - Claude connects like any other connector. Add NAB once in Claude (Settings > Connectors > Add custom connector, address shown in NAB Settings > Claude); the owner taps Allow in Telegram one time and Claude stays connected, no NAB sign-in needed. Claude can search clips, read the daily summary, list papers and categories, run the health check, see the phone queue and schedules from claude.ai, the phone or Claude Desktop, read-only. NAB must be open on the PC; with several PCs open Claude asks all of them. /claudeoff in Telegram disconnects Claude. Switch per PC: Settings > Claude. The local Claude Desktop/Code connection from 3.0.92 stays as an advanced option. Needs cloud bot update (already live) and the PC on 3.0.93.
3.0.94 - Full write access for the Claude / Muse connector, behind a new switch: Settings > Claude > "Also allow write access" (off by default, per PC). With it on, the connector can make report files, build the daily workbook (and upload it to Drive), save/delete notes and saved searches, take/release/delete phone-queue entries, create/update/delete scheduled jobs, run a job now with its delivery (folder/Telegram/WhatsApp/mail/Drive), and delete clips that are in the archive. Read access is unchanged and still needs no sign-in; /claudeoff still cuts everything. The local connection gets the same write tools when its report switch is on. Needs the cloud bot update (already live) and this version on the PC.
3.0.97 - Fix: clicking the ruler corner square now switches px / inch (the canvas was capturing the pointer on press, so the corner click never fired). The corner is highlighted on hover with a pointer cursor, and right-clicking either ruler or the corner opens a Pixels / Inches menu.
3.0.96 - Fix: left canvas ruler no longer turns into dense blue stripes while hovering. Each redraw now clears and repaints the whole left strip (it previously cleared only the top 22px, so old cursor markers piled up).
3.0.95 - Photoshop-style rulers on the Clip canvas: top and left rulers with ticks and numbers that follow zoom and pan, origin (0,0) at the page top-left, a moving cursor marker on each ruler, and real canvas pixels. Click the corner square to switch px / inch (inch uses the paper calibrated ppi, else 96). Toggle with the Ruler toolbar button or Ctrl+R; the choice is remembered. Redrawn only on view change / pointer move, so no idle cost.
3.0.98 - Bug-fix hardening: no hardcoded GitHub token, update digest verify + zip-slip guard, single-instance, atomic no-overwrite save/restore, updater kill/rollback scope, path traversal guards, ruler Ctrl+R/ppi/origin fixes, settings recovery, --classic/--tool handling.
3.1.0 - All remaining Photoshop tools: vector pen anchors with drag curve handles + path selection (A), layer opacity + 12 blend modes, adjustment layers (levels/invert/B-W/saturation/posterize/threshold), history panel with named states, smudge (R)/dodge (O)/burn/sponge/art-history (Y)/pattern stamp/mixer brushes, content-aware move, perspective warp (click 4 corners), slice tool (K), vertical type, custom shapes (star/heart/arrow), free-transform rotate (Alt+drag selection corner). Pen Enter draws, Alt+Enter fills.
3.0.99 - Photoshop tools on the Clip canvas: brush paint (B) + foreground/background colours (X swaps), eraser (E), spot healing (J), paint bucket (G), gradient (Shift+G), eyedropper (I), rectangle/ellipse/line shapes (U), pen/path (Shift+P), polygonal lasso (Shift+L), hand (H) and zoom (Z) tools; adjustments blur/saturation/hue/invert/flip. Existing: marquee/ellipse/lasso/wand, move/transform, clone, text, crop, layers, levels, history undo/redo, rulers.

v3.1.1
  * Team pull: Settings > General > Team pull — set the shared folder (Drive/OneDrive/network), one click copies new teammate clips into Monitoring preserving structure, duplicates skipped by hash, progress + report shown.
3.1.2 - PDF Maker inside NAB: Reorder screen (drag pages, exclude, filter), Quick PDF - All Ready one-click, duplicate + blur detection badges, Save builds only that PDF, categories/newspaper order/combined PDFs/group-only in Settings. Reuses PDF Maker fingerprint logic.
