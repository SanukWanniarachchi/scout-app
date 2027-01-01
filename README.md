<div align="center">

<img src="assets/readme/hero.png" alt="Scout. A small steel knight with a red plume stands beside his name and shines the light from his eyes on it." width="100%">

**Not another chat window. He stands on the window you're already in.**

Windows 11 · speech understood on your PC · runs on your own Claude plan, no API key

[See him work](#see-him-work) · [Why he's different](#why-hes-different) · [What else he does](#what-else-he-does) · [Your data](#your-data) · [Get started](#get-started)

</div>

---

**Scout is a companion that lives on your Windows desktop and works with whatever is on your screen.**

Press one key and say what you need. There's nothing to copy, paste or explain first: when you ask, he sees the window you're in. A web page, a PDF, an error, a form, a folder full of files.

- **He explains.** Ask about a page, a chart or a diagram. He answers right beside it and marks the part that proves it.
- **He does the work.** He fills in forms, sorts folders, clicks buttons, turns tables into spreadsheets and translates a page in place.
- **He finds things.** Describe a file by what it was about, even if you forgot its name.
- **He keeps watch.** He tells you when a price drops, reminds you on time, and takes you back to where you were.
- **You stay in control.** He asks before he sends, deletes, buys or submits anything, and he can undo changes like moved or renamed files.

Studying, working, fixing, deciding or tidying up: it's the same key, and you say it your own way.

## See him work

<div align="center">

### “What went wrong here?”

<img src="assets/readme/wrong.gif" alt="A Python error in a terminal. The knight travels through a small portal to the line that failed and shows the old line in red and the new one in green." width="680">

He reads the error, checks it against your real file, and shows the one line to change. He never edits it behind your back.

### “Why does it stop before five?”

<img src="assets/readme/ask.gif" alt="A Java lesson is open. Asked why the loop stops before five, the knight answers on a small card beside the text and highlights the sentence that shows it. A click closes the card and the lesson goes on." width="800">

You never left the lesson. The answer comes with its proof, marked on the page itself.

### “Walk me through this picture”

<img src="assets/readme/walk.gif" alt="The screen goes dim. A beam of light from the knight's eyes moves over a payment diagram, from the phone to the till, the card network and the bank, with a short explanation of each." width="680">

The screen goes quiet and the light from his eyes moves from part to part. It works for diagrams, charts, formulas, tables and code.

### “Fill it in with what you know about me”

<img src="assets/readme/form.gif" alt="A sign-up form. The knight first lists what goes in which field. After a click on Fill it in, the fields fill one by one. The password stays empty, and nothing is sent." width="680">

He shows what goes where, and fills it in after your yes. The password and the Send button stay yours.

### “Translate this page”

<img src="assets/readme/translate.gif" alt="A German page about a mountain hut turns into English, sentence by sentence, in the same place and the same letters." width="680">

Every sentence changes in its own place, in the page's own look. Web pages, PDFs and Word files.

<sub>Filmed with the app's own code on made-up pages, with prepared answers. For real, an answer from Claude usually takes 2 to 8 seconds.</sub>

</div>

## Why he's different

| | A typical AI chat | Scout |
| :--- | :--- | :--- |
| **Where he is** | In another tab | On the window you're using |
| **What he knows** | What you paste in | What's in front of you: the page, the file, the words you selected |
| **Where the answer goes** | Into a long conversation | Next to the thing itself, with the proof marked |
| **What an answer looks like** | Mostly text | Whatever fits: one big number, a chart, sliders, a checklist, a light on the right spot |
| **After the answer** | You do the work | He can do it, checks that it really happened, and can undo changes like moved or renamed files |

And the part you only notice once he's there:

- **He knows where not to stand.** He looks for the empty part of your window, keeps still while you scroll or type, and moves aside when he covers what you're reading.
- **“This” just works.** Point at it, select it, or put him on it: a button, a paragraph, forty photos, a file inside a zip.
- **He admits it.** When he isn't sure he says so, and asks before anything that sends, deletes, buys or submits.
- **He's somebody.** He gets around by portal, dozes off when nothing happens, and salutes when you close him.

## What else he does

| When you're… | Say |
| :--- | :--- |
| **Studying** | “quiz me on this” · “find the PDF that explained LoRaWAN” · “is this ready to hand in?” |
| **Deciding** | “what if I pay it off in 3 years?” · “what's the catch?” · “fact check this” · “is this a trap?” |
| **Tidying up** | “sort this folder by type” · “are there duplicates in here?” · “undo that” |
| **Working** | “put this table in a spreadsheet” · “turn this into a PDF and mail it to Sam” · “click Save” |
| **Waiting** | “tell me when the price drops below 300” · “remind me at 5:30 to call mum” |
| **Copying** | Switch on *Notice what I copy* in his settings: he offers help with a strange link, an error, a table or another language |
| **Lost** | “where was I?” · “where did my day go?” · “put everything back” |

He also carries things. Drop files, links, pictures or text on him, and drag them out again wherever you need them.

These are examples, not commands to learn: say it your own way. The full list is in **[What you can ask him](docs/commands.md)**.

## Your data

- **Your voice stays here.** Speech is turned into text on your PC, and the microphone is only open while you talk to him.
- **Your profile stays in a file on this PC.** Forms are filled in from it here, and Claude gets a detail only when you ask about that detail.
- **A lot is done on your PC alone:** duplicates, timers, undo, your day, the sums behind the sliders, and nearly always finding a file.
- **Claude is asked only when it's needed,** through your own plan. Passwords, keys and card numbers are taken out first.
- **Some things he never touches:** private windows, password managers, and password or card fields.
- **Nothing is really deleted.** Files go to the Recycle Bin, after your yes.

Every detail, including what he keeps and for how long: **[Your data](docs/privacy.md)**.

## Get started

### What you need

| | |
| :--- | :--- |
| **Windows 11** | He doesn't run on Mac or Linux |
| **[Python 3.14](https://www.python.org/downloads/)** | He's written in it |
| **[Claude Code](https://claude.com/claude-code) and a paid Claude plan** | His answers come from Claude, through your own plan. No API key |
| **A microphone** | To talk to him. Without one you can type |
| **About 1.5 GB free, and internet** | The packages and the speech model are not in this download. Steps 4 and 5 fetch them, once |

### Set it up, once

**1. Install Python 3.14** from [python.org](https://www.python.org/downloads/).

**2. Install Claude Code.** Open PowerShell and run this. Then type `claude` and sign in with your Claude plan.

```powershell
irm https://claude.ai/install.ps1 | iex
```

**3. Download Scout.** On this page choose **Code → Download ZIP**, and extract it where it can stay: if you move the folder later, do step 4 again. Open the folder that has `Start Kettle.bat` in it, right-click an empty spot and choose **Open in Terminal**.

**4. Install the packages** (about 200 MB to download).

```powershell
py -3.14 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

**5. Get the speech model** (about 460 MB). It turns your voice into text on your own PC. Without it he can't hear you, but you can still type to him.

```powershell
.venv\Scripts\python -c "from faster_whisper import download_model; download_model('small.en', output_dir='models/whisper-small.en')"
```

### Start him

Double-click `Start Kettle.bat`. From now on that's all you do. If Windows warns you about the file, choose **More info → Run anyway**.

Kettle is the knight's name; Scout is the whole app.

| Key | What it does |
| :--- | :--- |
| **Copilot key** | Talk to him. Press again when you're done, or choose *Type* |
| **Win + Alt + T** | Type to him. You can switch it off in his settings |
| **Win + Alt + S** | Call him, or send him home. Run `Set up call key.ps1` once and it also starts him |
| **Right-click him** | His menu and settings: size, language, what he may see and remember |

He understands spoken English, and translates into the language you ask for.

---

<div align="center">

[What you can ask him](docs/commands.md) · [Your data](docs/privacy.md) · [How he's built](docs/inside.md) · [Feature list](docs/features.md)

<sub>Every ability is a part of its own, with more than 80 check scripts behind them.</sub>

</div>
