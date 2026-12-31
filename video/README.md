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


## Daily videos

`.github/workflows/daily_videos.yml` starts when the data update has finished and needs no one:

1. `daily/find.py` looks for stories in the day's data in twelve formats (`formats/`), checks every number in the script against the data, and picks three in three different formats, at most one of them an uncommon one: the table without one man's goals (`erase`), a man who can't score next to one who can't miss (`shots`), and two truths and a lie (`lie`). Those three count the season match by match (`daily/matches.py`). The rest of a big club's season played 10,000 times (`rest`) comes from `rest_of`: chances and goals so far, pulled towards the league's middle; on 30 December of the last three seasons it gave places a Brier score of 0.053, against 0.076 for "the table stays as it is", and clubs that play that day or the next wait. Clubs with more fans go first in every club format (`FANS`). Every script opens with a question that only the end answers, shows something surprising by second 8, and never explains its rules or method in the first 20 seconds: on 31 December 2026 the videos that did were watched for 13 seconds, the two that didn't for about 50. A club's missing piece (`missing`) is the long one, about two minutes, and goes first when there is one: a big club whose men in one attacking position do badly, six tests for every candidate in the five leagues, and one man left. Who won it is not another club's answer for 45 days. It opens with how the club plays (possession, crosses, high ball wins from `data/fotmob_styles_*.csv`), and a man who won lately makes way for other tests with another winner. Its tactics boards are in `lib/board.js`. Who broke a club (`blame`) is a line-up for a big club that is doing badly: chances, finishing, defence and keeper, each measured in goals against an ordinary team of that league, cleared or guilty from three goals. Players in the news, players in titles that do well on the channels in `daily/watch.json`, and formats that do well on our own accounts go first. A player rests for six days. Prices are Transfermarkt's (`data/transfermarkt_values.csv` and its history), never FotMob's or the app's average; a player without one gets no price, and without the files the three price formats stay out. Players are only compared with players of the same role, and the pairs in `daily/rivals.json` go first: add a rivalry there.
2. Each video is made on its own machine: `daily/voice.py` records it (Qwen3-TTS, the whole script in one unbroken take), Whisper checks that every number was said, `lib/film.mjs` films it. A video that fails a check is dropped, and the third takes its place.
3. `daily/post.py` hands two to Buffer for Instagram (11:30 and 17:30 New York time; `PER_DAY`). A video scheduled by hand for that day and written in `log.json` goes first and counts (`room`): with one the run adds one, with two it adds none and only writes its ideas. It gives the best one to TikTok and YouTube. TikTok goes back to more once most of its videos pass 1,000 views (`tiktok_free`).

The branch `video-log` keeps what was posted and how it did (`log.json`), and the day's posts and next ideas (`today.json`).

- Try it: run the workflow by hand with "nothing" (videos are kept as artifacts for a week) or "draft" (drafts in Buffer).
- Look at the last run: the draft release "Videos of the last run", which only the owner can see.
- Secret: `BUFFER_API_KEY`.
- Change the voice: `voice/host.json` (now `ryan`, one of the voices built into Qwen3-TTS CustomVoice; chosen by Sujal). A name said wrong: add how it sounds to `voice/sounds.json`.
- Stop it: disable the workflow on GitHub's Actions page.
