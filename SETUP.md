# Off-Grid Basics Autopilot: Setup Guide

This sets up a free robot that posts to Off-Grid Basics every morning (starts about 6:00 AM Mountain time):

- **Mon, Wed, Fri:** a long "3 ways" how-to video (live by about 7:00).
- **Tue, Thu, Sat, Sun:** a vertical **"What If…" Short** (45-59 seconds, science scenario, live by about 6:30).

- **Cost:** $0. No credit card anywhere.
- **Time:** about 1 hour, once.
- **You need:** your phone, plus a computer for about 20 minutes (Part 2 and Part 6). A phone-only way for Part 6 is included.
- **Accounts you'll make or use:** GitHub (new), Google AI Studio, Pexels (new), Google Cloud, Stability AI (free registration for the picture model), and optionally Hugging Face. Use **offgridbasicsdiy@gmail.com** for the Google ones.

Tip: keep a note open on your phone. You'll copy 5 secret values (6 with the optional Hugging Face token) into it along the way, then paste them into GitHub in Part 7. Delete the note when you're done.

---

## Part 1. Make a GitHub account (5 min)

1. Go to **github.com** and tap **Sign up**.
2. Enter an email (any of yours), a password and a username. Finish the puzzle and the email code.
3. Pick the **Free** plan if asked.

---

## Part 2. Put the app on GitHub (10 min, on a computer)

1. Download **offgrid-autopilot.zip** to the computer and unzip it (double-click it). You get a folder called **offgrid-autopilot**.
2. On github.com tap the **+** at the top right, then **New repository**.
3. **Repository name:** `offgrid-autopilot`.
4. Choose **Public**. (Recommended: Public repos get unlimited free robot minutes. Your keys stay hidden either way. Private also works: with the Shorts it uses about 300-450 of its 2,000 free minutes a month.)
5. Leave "Add a README" **unticked**. Click **Create repository**.
6. On the next page click the link **uploading an existing file**.
7. Open the unzipped **offgrid-autopilot** folder, select **everything inside it** (Ctrl+A on Windows, Cmd+A on Mac) and drag it onto the GitHub page.
   - **Mac:** the `.github` folder is hidden. In the Finder window press **Cmd + Shift + .** (period) to show it, then select all again.
8. Wait for the files to finish loading, then click **Commit changes**.
9. Check: the file list should show **.github**, **src**, **tests**, **config.yaml**, **topics.yaml** and more.

If the **.github** folder is missing: click **Add file > Create new file**, type `.github/workflows/autopilot.yml` as the name, open that file from the zip in a text editor, copy all of it, paste, and click **Commit changes**.

---

## Part 3. Get the free Gemini key (script writer) (3 min)

1. Go to **aistudio.google.com/apikey** and sign in with **offgridbasicsdiy@gmail.com**.
2. Accept the terms if asked.
3. Tap **Create API key**. If it asks for a project, pick the suggested one or tap **Create API key in new project**.
4. Tap **Copy**. Paste it in your note as **GEMINI_API_KEY**.

No billing is needed. Don't add a card: the free tier is enough for 3 videos and 4 Shorts a week (about 18 requests a week; the app stops itself at 15 on any one day).

---

## Part 4. Get the free Pexels key (stock photos) (3 min) — OPTIONAL

If Pexels says new key issuance is paused, skip this part and don't add the PEXELS_API_KEY secret. The app falls back to Wikimedia Commons and Openverse, which need no key.

1. Go to **pexels.com/api** and tap **Get Started** (or **Your API Key**).
2. Make a free account (or sign in) and confirm your email.
3. Fill in the short form: project name `Off-Grid Basics videos`, description `Stock photos of tools and parts for my educational YouTube videos`, then submit.
4. Copy the key shown. Paste it in your note as **PEXELS_API_KEY**.

---

## Part 5. Let the app upload to your channel: Google Cloud (15 min)

Do this signed in as **offgridbasicsdiy@gmail.com**.

### 5a. Create a project
1. Go to **console.cloud.google.com**. Accept the terms if asked.
2. At the top, tap the **project picker** (it may say "Select a project"), then **New project**.
3. **Project name:** `offgrid-autopilot`. Tap **Create**. Make sure it's selected in the picker afterward.

### 5b. Turn on the YouTube API
1. Open the menu (☰) > **APIs & Services** > **Library**.
2. Search **YouTube Data API v3**, open it, tap **Enable**.

### 5c. Consent screen
1. Menu (☰) > **APIs & Services** > **OAuth consent screen** (it may be called **Google Auth Platform**). Tap **Get started**.
2. **App name:** `Off-Grid Basics Autopilot`. **User support email:** offgridbasicsdiy@gmail.com. Tap **Next**.
3. **Audience:** choose **External**. Tap **Next**.
4. **Contact information:** offgridbasicsdiy@gmail.com. Tap **Next**.
5. Tick **I agree** to the policy, tap **Continue**, then **Create**.
6. Go to **Audience** (left menu). Under **Test users** tap **Add users**, enter `offgridbasicsdiy@gmail.com`, **Save**.
7. Still on **Audience**, under **Publishing status**, tap **Publish app**, then **Confirm**. It should now say **In production**.

**Why step 7 matters:** while the app says "Testing", Google kills the upload permission every 7 days and the robot stops. "In production" without Google's verification is fine for your own channel. You'll just see a "Google hasn't verified this app" warning once, in Part 6.

### 5d. Create the login keys
1. Go to **Clients** (left menu) and tap **Create client**.
2. **Application type:** **Desktop app**. **Name:** `autopilot`. Tap **Create**.
3. A box shows your **Client ID** and **Client secret**. Tap **Download JSON** and save the file to the **offgrid-autopilot** folder on your computer. Also copy both values into your note as **YT_CLIENT_ID** and **YT_CLIENT_SECRET**.

---

## Part 6. Make the upload "refresh token" (5 min, computer)

This is a one-time permission slip that lets the robot upload for you.

### Option A: computer (recommended)
1. Install Python from **python.org/downloads** if you don't have it. On Windows, tick **Add python.exe to PATH** in the installer.
2. Open the **offgrid-autopilot** folder (the downloaded JSON file should be in it).
   - **Windows:** click the folder's address bar, type `cmd` and press Enter. Then type `py get_token.py` and press Enter.
   - **Mac:** open **Terminal**, type `cd ` (with a space), drag the folder onto the Terminal window, press Enter. Then type `python3 get_token.py` and press Enter.
3. Your browser opens. Choose **offgridbasicsdiy@gmail.com**. If asked which channel, choose **Off-Grid Basics**.
4. You'll see **Google hasn't verified this app**. Tap **Advanced**, then **Go to Off-Grid Basics Autopilot (unsafe)**. (It's your own app, so this is safe.)
5. Tick **all** the permission boxes and tap **Continue**.
6. Back in the terminal you'll see `Authorized channel: Off-Grid Basics (UCRMm5SUW7e9lhPBwBRumJAg)` and three lines. Copy the long **YT_REFRESH_TOKEN** value into your note.
   - If it warns the channel is NOT Off-Grid Basics, run it again and pick the right channel.

### Option B: phone only
1. In Google Cloud > **Clients** > **Create client**, choose **Web application**, name `playground`.
2. Under **Authorized redirect URIs** tap **Add URI** and enter `https://developers.google.com/oauthplayground`. Tap **Create** and copy this client's ID and secret. Use **these** as YT_CLIENT_ID and YT_CLIENT_SECRET (instead of the desktop ones).
3. Go to **developers.google.com/oauthplayground**. Tap the **gear icon** (top right), tick **Use your own OAuth credentials**, paste the ID and secret, and close the box.
4. In **Step 1**, in the box "Input your own scopes", paste:
   `https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.force-ssl`
   Tap **Authorize APIs**. Pick offgridbasicsdiy@gmail.com and the **Off-Grid Basics** channel, then **Advanced > Go to … (unsafe)**, tick all the boxes, **Continue**.
5. In **Step 2** tap **Exchange authorization code for tokens**. Copy the **Refresh token** into your note as **YT_REFRESH_TOKEN**.

---

## Part 6b. Register the picture model (free, 3 min)

The Shorts' pictures are made by **Stable Diffusion Turbo**, a free AI picture model the robot runs itself. Its licence lets you use it for a monetized channel for free while you earn under $1 million a year, but asks you to register.

1. Go to **stability.ai/community-license**.
2. Fill in the short form (name, email, what it's for: `AI illustrations for my YouTube Shorts`) and submit.
3. That's it. Nothing to copy.

### Optional: Hugging Face token (2 min)
The robot downloads the picture model (about 2.5 GB) once and keeps it. If a run ever says the download failed or was limited, add this free token:
1. Make a free account at **huggingface.co** and go to **huggingface.co/settings/tokens**.
2. Tap **Create new token**, choose **Read**, name it `autopilot`, create it and copy it into your note as **HF_TOKEN**.

---

## Part 7. Put the secrets into GitHub (5 min)

1. Open your repo on github.com (`github.com/YOUR-USERNAME/offgrid-autopilot`).
2. Tap **Settings** (on a phone it's under the **…** menu at the top of the repo).
3. Left menu: **Secrets and variables** > **Actions**.
4. Tap **New repository secret**. Type the **Name** exactly as below, paste the value, and tap **Add secret**. Repeat for all five (plus HF_TOKEN if you made one):

| Name | Value |
|---|---|
| `GEMINI_API_KEY` | from Part 3 |
| `PEXELS_API_KEY` | from Part 4 |
| `YT_CLIENT_ID` | from Part 5d (or 6B) |
| `YT_CLIENT_SECRET` | from Part 5d (or 6B) |
| `YT_REFRESH_TOKEN` | from Part 6 |
| `HF_TOKEN` (optional) | from Part 6b |

5. Still in **Settings**: left menu **Actions** > **General**. Under **Workflow permissions** choose **Read and write permissions** and tap **Save**.
6. Now delete the note on your phone.

---

## Part 8. Test it (30 min, mostly waiting)

### Test 1: sample video, no uploading
1. In your repo tap the **Actions** tab. If you see a green button **I understand my workflows, go ahead and enable them**, tap it.
2. Tap **Off-Grid Basics Autopilot** on the left (on a phone: tap the workflow list first).
3. Tap **Run workflow**, set **What to make** to **long video**, tick **Mock**, then the green **Run workflow** button.
4. Wait about 15 minutes. A **green check** means it worked. Tap the run, scroll to **Artifacts**, and download **offgrid-video-…**. It's a zip with the sample video, thumbnail and Facebook text.

### Test 2: real script, no uploading
1. **Run workflow** again, **What to make: long video**, tick **Dry run** only. This tests your Gemini and Pexels keys and makes a real episode (Series 2 Episode 2) without posting it.
2. Download the artifact and watch it. If you like it, you're ready.

### Test 3: sample Short, no uploading
1. **Run workflow**, **What to make: short**, tick **Mock**. Leave **Shorts pictures** on **auto**.
2. The first time takes about 15 minutes (it downloads the picture model once). Download **offgrid-short-…** from **Artifacts**: it's the solar-storm sample Short.

### Test 4: real Short, no uploading
1. **Run workflow**, **What to make: short**, tick **Dry run**. It writes a real Short about the first idea in **shorts_topics.yaml** (the solar storm) and doesn't post it.
2. Watch it and read **description.txt** (sources) in the artifact.

### Go live
- Do nothing: the robot posts every morning (long videos Mon/Wed/Fri, Shorts Tue/Thu/Sat/Sun). Or tap **Run workflow** with no boxes ticked to post today's product right now.
- Your first live video becomes Series 2 Episode 2, added to the **Power Without the Grid** playlist. Shorts go into a **What If…** playlist. Both playlists are made automatically if they don't exist.
- Tip: for the first week or two, turn on review mode (below) and watch each Short before it goes public.

---

## Everyday use

- **Facebook:** after each video, open **Actions** > the latest run > **Artifacts** and download it within 7 days. Inside are **fb_post.txt** (ready-to-paste post with the video link) and **final.mp4**. Nothing is posted to Facebook automatically.
- **If something fails:** nothing is uploaded, and GitHub emails you a new **Issue** saying what went wrong. The next scheduled run tries again on its own.
- **Choose upcoming topics:** open **topics.yaml** in the repo, tap the **pencil** icon, edit, and **Commit changes**. The top item is next. When the list runs out, the robot plans a new 5-episode series by itself.
- **Choose upcoming Shorts:** same thing in **shorts_topics.yaml** (20 ideas are queued). Each idea has a title ("What if…?"), an angle and sources. When fewer than 5 are left, the robot adds 10 new ideas that don't repeat old ones.
- **Shorts only, paused:** in **config.yaml** under `shorts:` change `enabled: true` to `enabled: false`. Long videos keep going.
- **Want to approve videos first?** Edit **config.yaml**: change `review_mode: false` to `review_mode: true`. Videos then upload as **Private** and go public automatically 24 hours later. To stop one, open YouTube Studio and delete it or remove its schedule.
- **Shorts voice or speed:** in **config.yaml** under `shorts:` > `voice:`, change `edge_voice` (for example `en-US-BrianNeural`) or `edge_rate`.
- **Pause the robot:** **Actions** > **Off-Grid Basics Autopilot** > **…** (top right) > **Disable workflow**. Enable it the same way.
- **Change the time:** in `.github/workflows/autopilot.yml` change the two `cron:` lines (`0 13 * * 1,3,5` for long videos, `0 13 * * 0,2,4,6` for Shorts; 13:00 UTC = 6 AM Mountain in winter, 7 AM in summer). For example, `0 15 * * 1,3,5` is 8 AM Mountain in winter. If you change the Shorts line, change the same text in the "Decide what to make today" step too.
- **Custom thumbnails:** YouTube only accepts them from phone-verified channels. If yours isn't verified, go to **youtube.com/verify** once. Until then the robot skips the thumbnail and YouTube picks a frame.

## Common problems

| What the Issue says | What to do |
|---|---|
| `invalid_grant` or "token refresh failed" | The upload permission expired. Check Part 5c step 7 says **In production**, then redo Part 6 and replace `YT_REFRESH_TOKEN`. |
| "token is for channel …, not UCRMm5…" | You picked the wrong channel in Part 6. Redo Part 6 and choose Off-Grid Basics. |
| `429` or "daily quota reached" (Gemini) | Google's free daily limit was hit. Nothing to do; the next run works. |
| "quality check failed" | The video came out too short, too long or wrong. Nothing was posted. Usually the next run is fine. If it keeps happening, open an Issue in the repo. |
| "edge-tts failed … switching to Piper" (in the log) | Microsoft's free voice broke. Videos still post with a backup voice. Usually fixed within days by an update. |
| Summary says "Pictures: drawn" for a Short | The picture model couldn't install or download that day, so the Short used drawn pictures. If it keeps happening, add the optional `HF_TOKEN` secret (Part 6b). |
| "local daily budget of 15 Gemini requests reached" | A safety stop so the free tier is never exceeded (usually after several manual test runs in one day). The next scheduled run works. |
| "no working sources for this Short" | The Short's source links were all dead, so it wasn't posted. The next run picks it up again; you can also fix the links in shorts_topics.yaml. |

## Good to know

- Videos and Shorts are labeled as AI-made (YouTube's "altered or synthetic content" box) and "not made for kids".
- Shorts music and sound effects are made by the robot's own code, so there are no copyright claims to worry about. Each Short lists its sources in the description.
- Science in Shorts is written by AI and checked by a second AI pass, not by a person. Mistakes can still slip through; review mode lets you catch them.
- Since November 2026, Google lets unverified projects like yours upload **public** videos, with up to 100 uploads a day.
- YouTube may refuse ads money (monetization) for channels that look mass-produced. Topics change and each video is built for its subject, but that isn't a guarantee.
- Prices in videos are rough estimates and say so. Safety rules (fuse batteries, never backfeed, call 811, permits) are always included, but nobody checks each video before it goes live unless you turn on `review_mode`.
