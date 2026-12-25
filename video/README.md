# Video maker

Turns a short script into a finished vertical video (1080x1920, 30 fps) with a voice-over, sound effects and captions.
Everything on screen is drawn in code: no match footage, no photos, no club badges.

    cd video && npm install
    python lib/voice.py raphinha        # reads scripts/raphinha.json, writes build/raphinha/voice.wav and timeline.json
    node lib/film.mjs raphinha --at 1,9 # look at single moments first (build/raphinha/stills/)
    node lib/film.mjs raphinha          # films it: out/raphinha.mp4 and the cover frame

- `scripts/<id>.json`: the words, one entry per beat. `text` is the caption, `say` is an optional spelling for the voice.
- `videos/<id>.js`: the 3D scene. `T(beat, word)` gives the second a word is spoken, so pictures follow the voice.
- `posts/<id>.json`: titles, captions, hashtags and the first comment for each platform.
- `voice/narrator.wav`: the house voice, designed from a written description, not copied from a person.
- The voice needs `qwen-tts`, `faster-whisper` and `librosa`, and the models Qwen3-TTS Base and Whisper small.en in the folder named by `MODELS`. Each line is transcribed and recorded again if words are missing. The sound mix needs `scipy`; set `PYTHON` to the Python that has it. Filming needs Playwright and ffmpeg.

Every video and post says that the app is live at stattrick.vercel.app, never "coming soon". The end card does this by itself.

Recheck every number on the day a video is posted. League totals go out of date with the next round of games.
