# Hot Entry

A 3D top-down tactical hostage-rescue game. Open `index.html` in a browser (needs internet for three.js).

## Negotiator mode

Press **Negotiate** on the start screen. There's no shooting: a robbery at First Mutual Bank went
wrong, one gunman has 3 hostages, and SWAT goes in when the clock hits zero. You talk to him on the
phone: talk out loud or type your own words. The clock runs in real time (10 minutes; it pauses
while the tab is hidden).

- **Trust** goes up when he believes you. **Tension** going up to full means he starts shooting.
- Every suspect has a **secret**: the real reason he's in there. Dispatch radios clues. Bring it up
  and you get a breakthrough.
- Every **promise** is written down. Food, a phone call or a lawyer gets delivered and earns trust.
  Promise the impossible (his getaway car, cash, no charges) and it buys a little time, until he
  finds out you lied.
- Saying the same thing over and over stops working.
- **Win:** he surrenders and everyone walks out. You get a score and 1 to 3 stars, and your best
  score is saved.

### Two settings: Burrowton (for kids) and the city bank

A switch at the top of the briefing picks the setting, and the game remembers it. **Burrowton** is
the default: the same game and rules in a cartoon town of rabbits and other animals.

- On Burrowton Fair day a grumpy animal (a raccoon, a squirrel, a duck, a tortoise...) has locked
  himself inside a town building with **3 town treasures** (the Golden Carrot trophy, the Mayor's
  top hat, the town birthday cake...). He hands them out the window one at a time.
- When the clock hits zero the fair opens and the **Bunny Squad** hops in. If he gets too upset he
  loses his temper, smashes the treasures and runs off. No weapons, no hostages, nothing scary.
- Your team is two real rabbits: **Chief Clover** radios you the clues, and **Sergeant Fluff**
  brings what you promise and cheers you on at the end. Their photos are in `img/burrowton/`;
  their names live in `NG_BUNNY` in `index.html`.
- Kid-sized secrets (nobody came to his birthday, his best friend moved away) and kid-sized
  promises: snacks, a phone call, a spot at the fair are real; a hot-air balloon or "no trouble at
  all" are not.
- With the AI on, Claude makes up a new animal each call under kids' rules (ages 10+). Without it,
  four ready-made animals use scripted lines. Cartoon sounds and a lighter "caper" score in the same
  key replace the gunshots and the crime score.

The city bank is the original, grittier standoff for teens and up.

**With the AI on** (Claude on the website, or the local model at home) it is a real conversation:

- **A new suspect every call.** The AI makes him up while you read the briefing and the phone
  rings: name, story, demand, secret, dispatch clues. The game picks his type (and so his voice),
  his kind of demand and the kind of secret, so he stays inside the game's limits. If that fails,
  one of four ready-made suspects is used.
- **Judged by meaning, not keywords.** In the same call that writes his reply, the AI reads what
  your line meant: did you listen, name how he feels, ask a real question, stay honest, make a real
  offer, or pressure, threaten, insult, brush him off, try a trick, or talk nonsense. The game turns
  that into trust and tension, and **How he took it** shows you the read after each line.
- **He can't be won with one sentence.** One line can move trust by 12 at most (a breakthrough is
  extra), and he can't surrender in the first four exchanges. Before he answers, the game decides
  what he is *able* to do (let someone go, give up, start shooting); he chooses among those, and
  says it in his own words. A release only happens when you ask for one or have just delivered
  something.
- **Talking about AI, prompts or rules** gets an in-character "what are you talking about?" and
  costs you trust. Your words reach the AI marked as what the negotiator said, never as orders.
- **Silence:** if nobody says anything for 30 seconds, he speaks up (up to three times a call).
- **Stuck?** shows three suggested lines for that turn and costs 100 points each time. Without the
  AI the three suggestions are always shown and he uses scripted lines, so the mode always works.

### Talking out loud, music and sound

- **The call:** the phone rings, you answer, and the line opens with street noise, sirens and
  a score that slides from calm to tense as his tension rises (a heartbeat comes in near the
  edge). Police lights and a red edge on the screen follow the tension too.
- **His voice:** with the voice helper running (see *Suspect voices* below), the gunman speaks
  every line through a phone-line filter, using ElevenLabs' expressive v3 model so he can shout,
  crack or go quiet as the standoff changes. Dispatch reads intel to you over a police radio.
- **Your voice:** hold the red **Hold to talk** button (or hold **Space**) and speak, then let go.
  Tick **Hands-free** and the mic opens on its own after he finishes, and sends when you pause.
  Talking cuts him off mid-line, like a real call. Speech-to-text also goes through the voice
  helper (ElevenLabs Scribe), so it works in Firefox too. Typing always works.
- **Sound on / off** sits next to **Hang up** and is remembered.

The music and sound effects live in `audio/negotiator/` and were made with ElevenLabs by
`python tools\make_neg_audio.py --env-file path\to\.env` (needs ffmpeg and numpy). Delete a file
in `tools/raw_neg/` and run it again to re-roll that sound.

Cost: a v3 line costs about 1 ElevenLabs credit per character, so a full negotiation is roughly
1,000-1,500 credits; each thing you say out loud is a few seconds of speech-to-text. If v3 is
busy the helper falls back to the fast voice model, and with no helper the browser's own voice
reads his lines.

### Hosting it on a website

On a website the game looks for a game server at `/hot-entry-api` on the same site, so players
need nothing on their own PC. `tools/hosted-server.py` is that server: Claude (Haiku) plays the
suspect, ElevenLabs does the voices and speech-to-text, and the API keys stay on the server.

- AI and voices switch on only after a player opens the private link once:
  `https://YOUR-SITE/hot-entry-api/unlock?k=ACCESS_KEY`. Without it the game still works, with
  scripted lines and the browser's voice.
- Daily limits (all players together) stop runaway bills; when one is hit the game falls back the
  same way. Defaults: 1,500 AI replies, 25,000 voice characters, 20 MB of recorded speech.
- Cost per game: the AI is about a cent (making up the suspect is the biggest single call); the
  voice is roughly 1,000-1,500 ElevenLabs credits.
- His voice is streamed: the browser fetches `/hot-entry-api/tts/stream/ID`, so the first words
  play about half a second after the line is ready instead of after the whole line is made. A second
  fetch of the same line gets the saved copy, never a second bill. Behind nginx this needs nothing
  extra: the server sends `X-Accel-Buffering: no`.

```
pip install anthropic
python tools/hosted-server.py --env-file keys.env --port 8095
```

`keys.env` holds `ANTHROPIC_API_KEY`, `ELEVENLABS_API_KEY` and `HOT_ENTRY_ACCESS` (16 or more
letters/digits; it is the private link key). Serve `index.html` and `audio/` at `/hot-entry/`
and proxy `/hot-entry-api/` to the server. Microphones only work on an `https://` site.

## Talk suspects down (optional, local AI)

Walk up to a suspect you can see and press **N** (or tap **Talk** on touch). The game pauses and
a talk panel opens. Type what your officer says, or use the quick lines. Every exchange costs
**8 seconds** on the mission clock.

Each suspect gets a random name, temperament and motive, and a **Nerve** meter:

- Calm, respectful talk and real offers (a lawyer, getting out alive) lower nerve.
- Threats and insults raise it. At 100 the suspect opens fire.
- Get nerve low enough and they may **release a hostage** or **surrender**. A surrendered
  suspect kneels and counts as taken down, with no shot fired.
- They can also **yell for the crew**, which brings nearby suspects to investigate.
- After 8 exchanges their patience runs out.
- Walking away (**Esc**) from an angry suspect starts a firefight.

The suspects are played by **Raon-1 nano**, a small AI model that runs on your own PC, so nothing
leaves the computer. The game's own rules decide what can happen; the model only picks the
words and reaction. If the model isn't running, talking just says the suspect AI is offline, and
everything else in the game works as normal.

### Running the model

1. Build KRAFTON's llama.cpp (`raon-1-nano` branch) and download `raon-1-nano-Q4_K_M.gguf`
   (about 2 GB) from https://huggingface.co/KRAFTON/Raon-1-nano-gguf
2. Start the server:

   ```powershell
   .\tools\raon-server.ps1 -LlamaServer C:\path\to\llama-server.exe -Model C:\path\to\raon-1-nano-Q4_K_M.gguf
   ```

3. Open the game as usual. It talks to `http://127.0.0.1:8089`. To use another port, open
   `index.html?llm=http://127.0.0.1:PORT` (only addresses on this PC are allowed).

On a modern CPU a reply takes about 3-5 seconds.

### Suspect voices (optional, ElevenLabs)

Without this, suspects talk with your browser's built-in voice. With it, each kind of suspect
gets a real voice from the ElevenLabs voice library:

| Suspect | Voice |
|---|---|
| Nervous first-timer | Dylan - Brash and Interesting |
| Hothead | Adam - Brooding, Dark, Tough American |
| Cold professional | Silas - Weathered Villain |
| Exhausted | W. Clint Oxley |
| Loyal to the crew | Jerry B. - New York Italian Mobster |

You need an ElevenLabs account and API key. The key stays on your PC: a small helper holds it,
and the game only talks to the helper.

```powershell
$env:ELEVENLABS_API_KEY = "your key"
python tools\voice-server.py
```

Or keep the key in a `.env` file and run `python tools\voice-server.py --env-file path\to\.env`.
The game talks to `http://127.0.0.1:8090` (`index.html?tts=http://127.0.0.1:PORT` for another
port). The helper only answers the game itself, not other websites. A line takes about a
quarter second to start and uses roughly 0.5 ElevenLabs credits per character, so a full
conversation with one suspect is about 400 credits. If the helper is off, the game goes back to
the browser voice.


### Checking the complete voice conversation

The preview identifies its build with the hot-entry-build meta tag. The page exposes
hotEntryVoiceReport() for an in-memory report: what was recognized, what was submitted,
whether the answer came from AI or the script, and whether playback started and finished.
The report contains no access cookies or API keys. Reloading the page clears it.

- Spoken and typed lines can contain up to 2,000 characters; longer lines get an explicit warning.
- Recording/transcription locks the other inputs. A line arriving during an AI request is queued.
- Interrupting cancels queued and loading speech as well as playing speech.
- If playback is blocked, **Play reply** lets the player retry it.
- **AI conversation** / **Scripted conversation** shows which kind of reply was actually used.

Unit regressions: node tools/test-hold-to-talk.cjs and node tools/test-negotiator-dialogue.cjs.

Browser regressions need Playwright (npm install --no-save --package-lock=false playwright;
npx playwright install chromium) and ffmpeg. Start a static server on port 8891, then run
node tools/test-voice-browser.cjs. These use real browser recording/playback with simulated
service replies to check cancellation, input locking and recovery.

node tools/test-live-voice.cjs tests the authenticated preview with real speech-to-text, AI
and voice services. It uses synthetic officer speech in tools/fixtures/ through Chromium's
test microphone device; it does not prove a physical microphone or speakers work.
Supply the private session access value through HOT_ENTRY_TEST_ACCESS, or use existing SSH
access selected by HOT_ENTRY_SSH. Credentials are never written into the test report.
HOT_ENTRY_TEST_DIR selects where screenshots, WAV files and reports go (default: ignored
output/voice-tests/). Live checks consume normal service credits.
