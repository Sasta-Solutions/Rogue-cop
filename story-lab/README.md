# Hot Entry: story lab

A separate experiment for David's game at /hot-entry/story-lab/. This scene is a test bed, not a replacement for the main game.

## What is different

The authored scene lives in tools/story-scene.json. It defines the people, concrete facts, conflicting motives and dramatic beats. The director interprets the conversation semantically rather than awarding points for calming words. Exact officer commitments and confirmed hostage changes are stored in SQLite. Repeated request IDs cannot execute a turn twice. Restarting the service preserves the record. The review panel and downloadable conversation let us inspect what happened.

OpenAI GPT-Live handles browser speech directly over WebRTC. A server-side director uses GPT-5.6 Terra when OpenAI is connected; the existing Claude adapter remains available for installations without OpenAI. This makes speech and reasoning replaceable independently. Keys remain on the server. GPT-Live's application delegation receives accumulated input transcripts, calls the director and returns a speakable character line plus verified state. Browser captions reflect actual Live transcripts; they are not proof the player heard the line.

The browser forwards transcript/delegation events to an authenticated endpoint in ordered batches. The server owns story changes, limited actions, validation and idempotency. A private sideband connection returns the result to the voice model and confirms finalization. Interrupted work checks transcript revisions before committing. This is still an experiment: Live can paraphrase, and semantic outcomes require conversation-level evaluation.

## Run

Install anthropic and openai[realtime] on the server. Use the existing private game authentication cookie and keys file, with OPENAI_API_KEY added. Run:

python tools/story-server.py --env-file /etc/hot-entry/keys.env --data /var/lib/hot-entry/story

The service binds to loopback port 8096. Proxy /hot-entry-story-api/ to it, and serve the story-lab folder under /hot-entry/. Keep it behind the existing private access gate. The original game service is separate.

The scene has a 40-turn test budget, 100 director calls/day, one concurrent voice call, 24 voice starts/day and a server-enforced three-minute call timeout. Voice and backend usage are billed separately. Muting audio does not end billing; End call waits for session.closed. A lost connection reports unconfirmed finalization. These limits bound prototype use; they are not a production billing system.

## Checks

python tools/test-story-director.py
node tools/test-story-live.cjs

The live browser test requires Playwright, SSH access to the preview host and a recorded speech fixture at E:/00-ACTIVE/hot-entry-voice-tests/live-question.wav. It exercises real paid services; physical microphone and speaker checks remain separate.

Before promoting to the main game, evaluate: concrete follow-up questions, refusal versus promise, corrections, remembered people/cash, medical release, earned surrender, interrupted reasoning, interrupted playback, silence, denied microphone permission, blocked playback and confirmed hangup. Judge whether the scene is enjoyable, not just whether requests succeed.

## Technology choice

OpenAI's current guide recommends GPT-Live for new conversational voice apps:
https://developers.openai.com/api/docs/guides/live

The official sample is useful for session/delegation structure, but is a local-only console and warns its end-to-end compatibility still needs verification:
https://github.com/openai/openai-live-console

LiveKit Agents and Pipecat are alternatives when multiple participants, routing or complex media pipelines justify another framework:
https://github.com/livekit/agents
https://github.com/pipecat-ai/pipecat

Ink is a useful future authoring option for branching episodes:
https://github.com/inkle/ink

For now, one authored JSON scene and direct browser WebRTC keep the experiment small. Do not embed a ChatGPT plugin or assume a ChatGPT subscription covers API access.

## Reusable episode workflow

1. Author a short scene: the player's role, character wants, secrets, stable facts and possible endings.
2. Write believable dramatic beats and world rules.
3. Build a conversation evaluation set, including paraphrases and interruptions.
4. Play the episode and review transcripts, story changes, audio and timing together.
5. Adjust writing or the director, replay regressions, and only then add cinematic assets.
6. Integrate a successful scene with David's game before generalizing an episode platform.
