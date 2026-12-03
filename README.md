# Hot Entry

A 3D top-down tactical hostage-rescue game. Open `index.html` in a browser (needs internet for three.js).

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
