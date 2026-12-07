"""Make the music and sound effects for Negotiator mode with ElevenLabs, then level them with ffmpeg.

    set ELEVENLABS_API_KEY=...            (or pass --env-file path\\to\\.env)
    python tools/make_neg_audio.py [--env-file .env]

Raw downloads go to tools/raw_neg/ (skipped if already there; delete one to re-roll it).
Finished files go to audio/negotiator/, which the game plays.
Needs ffmpeg on the PATH and numpy (for the seamless music loops).
"""
import argparse, json, os, re, subprocess, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, 'tools', 'raw_neg')
OUT = os.path.join(ROOT, 'audio', 'negotiator')
API = 'https://api.elevenlabs.io/v1'

# Two beds in the same key and tempo, so the game can blend from calm to tense as tension rises.
GLOBAL = ['dark crime thriller film score', 'hostage standoff underscore', 'D minor', '84 BPM', 'instrumental only',
          'steady tempo the whole way through', 'no intro, no ending, loopable']
NEG = ['vocals', 'singing', 'choir', 'lyrics', 'EDM', 'trap drums', 'happy', 'major key', 'fade out', 'big finale']
MUSIC = {
    'music_calm': [
        ('Calm standoff', ['sparse low piano notes', 'soft pulsing synth bass', 'quiet ticking clock percussion',
                           'distant low strings pad', 'uneasy but patient', 'leaves room for dialogue'], ['loud drums', 'brass'])],
    'music_tense': [
        ('Tense standoff', ['driving staccato low strings', 'pulsing synth bass', 'tight ticking hi-hat and low tom pulse',
                            'dark brass swells', 'urgent heartbeat kick drum', 'rising pressure', 'leaves room for dialogue'], ['melody solos'])],
}
# Burrowton (family mode): a cartoon caper in the same key and tempo, so it still feels like a standoff.
FAM_GLOBAL = ['playful cartoon caper underscore', 'animated family film', 'D minor', '84 BPM', 'instrumental only',
              'sneaky and light, never scary', 'steady tempo the whole way through', 'no intro, no ending, loopable']
FAM_NEG = ['vocals', 'singing', 'choir', 'lyrics', 'EDM', 'trap drums', 'horror', 'dark drones', 'fade out', 'big finale']
FAM_MUSIC = {
    'fam_calm': [
        ('Sneaky wait', ['tiptoeing pizzicato strings', 'bouncy bassoon', 'soft glockenspiel', 'woodblock tick-tock',
                         'curious and a little cheeky', 'leaves room for dialogue'], ['loud drums', 'brass'])],
    'fam_tense': [
        ('Uh-oh', ['fast pizzicato strings', 'bouncy tuba bass', 'snare rolls', 'brass stabs', 'woodblock tick-tock',
                   'comic suspense, everything about to go wrong', 'leaves room for dialogue'], ['melody solos'])],
}
# name: (prompt, seconds)
SFX = {
    'ring':        ('old landline telephone ringing twice, mechanical bell ring, slightly echoey office, then silence', 4.0),
    'pickup':      ('telephone handset picked up off the cradle, plastic clunk and a short line click', 0.8),
    'hangup':      ('telephone handset slammed down onto the cradle, then a flat busy tone beep beep', 2.0),
    'radio':       ('police radio squelch, short static burst and click', 0.7),
    'heartbeat':   ('slow heavy human heartbeat, deep thumps, no music', 4.0),
    'door_out':    ('a glass bank door pushed open, quick footsteps running out onto a city street, distant crowd murmur', 3.0),
    'shots':       ('three gunshots fired inside a marble bank lobby, loud echoing cracks, then people screaming in the distance', 3.0),
    'breach':      ('SWAT team breach: flashbang explosion, door smashed in, officers shouting go go go', 3.5),
    'sting_win':   ('short warm cinematic relief stinger, soft swelling strings resolving to a major chord, ends cleanly', 4.0),
    'sting_lose':  ('short somber stinger, low piano note and dark fading strings, ends cleanly', 4.0),
    'sting_break': ('short emotional cinematic hit, soft piano chord with a gentle string swell, a moment of realization', 2.5),
    'sting_bad':   ('short ominous low brass stab and dissonant string hit, tension rising, crime thriller', 2.0),
    'release':     ('short hopeful soft synth swell with a gentle bell, small good news moment', 1.8),
    'smash':       ('cartoon crash: a tall birthday cake goes splat, pots and pans clatter, a cartoon boing, then a door slams', 3.0),
    'squad':       ('cartoon police whistle, then a squad of small cartoon animals hopping in fast with bouncy boing sounds, comedic', 3.0),
    'hop_out':     ('a little door creaks open and small cartoon footsteps hop out quickly, then a cheerful sparkle chime', 2.5),
    'cheer':       ('small town crowd cheering and clapping, a party horn and a kazoo toot, happy, then quiet', 4.0),
    'amb_town':    ('sunny small town morning outside a bakery, birds chirping, distant fairground organ music, kids laughing far away, no sirens, no music in front', 22.0),
    'amb_street':  ('night city street outside a bank during a police standoff, idling police cars, distant siren, radio chatter, helicopter far overhead, no music', 22.0),
}


def api_key(env_file):
    key = os.environ.get('ELEVENLABS_API_KEY', '').strip()
    if env_file:
        for line in open(env_file, encoding='utf-8'):
            m = re.match(r"\s*ELEVENLABS_API_KEY\s*=\s*['\"]?([^'\"\s#]+)", line)
            if m:
                key = m.group(1)
    if not key:
        sys.exit('Set ELEVENLABS_API_KEY or pass --env-file')
    return key


def post(key, path, body, timeout=600):
    req = urllib.request.Request(API + path, json.dumps(body).encode(),
                                 {'xi-api-key': key, 'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def make_music(key, name, secs):
    raw = os.path.join(RAW, name + '.mp3')
    if os.path.exists(raw):
        return raw
    fam = name.startswith('fam_')
    plan = {'positive_global_styles': FAM_GLOBAL if fam else GLOBAL, 'negative_global_styles': FAM_NEG if fam else NEG,
            'sections': [{'section_name': n, 'positive_local_styles': pos, 'negative_local_styles': neg,
                          'duration_ms': 64000, 'lines': []} for n, pos, neg in secs]}
    open(raw, 'wb').write(post(key, '/music?output_format=mp3_44100_192', {'composition_plan': plan, 'model_id': 'music_v1'}))
    print('music', name)
    return raw


def make_sfx(key, name, prompt, secs):
    raw = os.path.join(RAW, name + '.mp3')
    if os.path.exists(raw):
        return raw
    open(raw, 'wb').write(post(key, '/sound-generation?output_format=mp3_44100_192',
                               {'text': prompt, 'duration_seconds': secs, 'prompt_influence': 0.45}, 180))
    print('sfx', name)
    return raw


def pcm(path, sr=44100):
    data = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-f', 's16le', '-ac', '2', '-ar', str(sr), '-'],
                          capture_output=True, check=True).stdout
    return np.frombuffer(data, np.int16).reshape(-1, 2).astype(np.float32) / 32768


def write(x, path, lufs, sr=44100):
    tmp = path + '.wav'
    import wave
    with wave.open(tmp, 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', tmp, '-af', 'loudnorm=I=%d:TP=-1.5:LRA=11' % lufs,
                    '-ar', str(sr), '-b:a', '128k', path], check=True)
    os.remove(tmp)


def loop(raw, out, sr=44100, length=56.0, xf=4.0):
    """Seamless loop: the music that follows the cut is crossfaded into the start."""
    x = pcm(raw, sr)
    L, C = int(length * sr), int(xf * sr)
    if len(x) < L + C:
        L = len(x) - C
    a, tail = x[:L].copy(), x[L:L + C]
    fade = np.linspace(0, 1, C)[:, None]
    a[:C] = a[:C] * fade + tail * (1 - fade)
    write(a, out, -20, sr)


def main():
    ap = argparse.ArgumentParser(description='Make Negotiator mode music and sound effects')
    ap.add_argument('--env-file')
    ap.add_argument('--only', help='comma-separated names to make (default: all)')
    args = ap.parse_args()
    key = api_key(args.env_file)
    music = dict(MUSIC, **FAM_MUSIC)
    sfx = dict(SFX)
    if args.only:
        want = set(args.only.split(','))
        music = {n: v for n, v in music.items() if n in want}
        sfx = {n: v for n, v in sfx.items() if n in want}
    os.makedirs(RAW, exist_ok=True); os.makedirs(OUT, exist_ok=True)
    with ThreadPoolExecutor(2) as ex:  # the plan allows a couple of requests at once
        jobs = {n: ex.submit(make_music, key, n, s) for n, s in music.items()}
        jobs.update({n: ex.submit(make_sfx, key, n, p, s) for n, (p, s) in sfx.items()})
        raws = {n: j.result() for n, j in jobs.items()}
    for n in music:
        loop(raws[n], os.path.join(OUT, n + '.mp3'))
    for n in sfx:
        x = pcm(raws[n])
        if n.startswith('amb_'):  # ambience bed loops too
            loop(raws[n], os.path.join(OUT, n + '.mp3'), length=18.0, xf=3.0)
            continue
        write(x, os.path.join(OUT, n + '.mp3'), -17 if n.startswith('sting') or n in ('release', 'hop_out') else -16)
    print('done ->', OUT)


if __name__ == '__main__':
    main()
