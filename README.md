# The Deep Question: one-click daily explainer videos

Press **Run workflow**, wait, download `final_video.mp4`, `thumbnail.png` and `metadata.txt`.
Nothing is uploaded to YouTube for you.

## Launch
1. Create a free Gemini API key at https://aistudio.google.com/apikey (do not enable billing).
2. Create a **public** GitHub repository and push this folder to it (commands below).
3. Repo **Settings > Secrets and variables > Actions > New repository secret**: name `GEMINI_API_KEY`.
4. **Actions** tab > *Make today's video* > **Run workflow**.
5. Download the `video-N` artifact (kept 3 days), read `review_before_upload.md`, then upload.

```
git init -b main && git add .
git commit -m "video pipeline"
git remote add origin https://github.com/YOUR_NAME/YOUR_REPO.git
git push -u origin main
```
Without git: on the new repo page choose "uploading an existing file" and drag in everything.
Make sure `.github/workflows/daily_video.yml` arrives (hidden folders are easy to miss).

## The stack
| Job | Tool | Cost and limit |
|---|---|---|
| Compute | GitHub Actions, public repo | standard runners are free for public repos |
| Script | Gemini API free tier | about 8-12 calls per video, with model fallbacks |
| Voice | Kokoro (open source, runs on the runner) | no key, no quota |
| Animation | Python + Pillow + FFmpeg | open source |
| Music | generated in code | nothing to license |
| Research | RSS feeds, Wikipedia | free, each one optional |

Free tiers are set by the providers and can change. If Gemini renames its models, edit `GEMINI_MODELS`
in `config.py`. A public repo means your code and topic history are visible; your API key is not.
GitHub may also restrict repositories whose Actions use falls outside its terms, so run it
for this once-a-day purpose and keep an eye on their policies.

## Change the channel
Edit `config.py`: `CHANNEL_NAME`, `NICHE`, `VOICE`, colours, `FEEDS`.

## Test without an API key
```
pip install -r requirements.txt
python download_models.py
python main.py --selftest
```
(needs ffmpeg installed)

## Monetisation
The pipeline rotates 7 story structures, 5 hook styles and 11 animated layouts, and never repeats a topic.
That lowers the risk of looking mass-produced; it cannot guarantee YouTube's approval. What helps most
is you: fill in **your_take**, check the facts, and skip uploading weak videos.
