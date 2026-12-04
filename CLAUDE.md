# satisfying-shorts — automatic YouTube Shorts pipeline

This repo holds the video generator, the render script, the metadata rules and the upload log.
A scheduled task runs three times a day; each run makes and uploads ONE Short. Owner: Daniell (writes in Russian;
all YouTube-facing text is English).

## One run, step by step
0. **Pending retry first.** If the newest log entry with `"retry":"pending"` has its mp4 still in `videos/`, this run
   does NOT make a new video: it uploads that file (same title, description, tags, category; the raw URL from the
   commit that added it) with publish_at = THIS run's slot, then sets that entry's `retry` to `"done"` (or keeps
   `"pending"` with the new error if it fails again — after 2 failed runs set it to `"dropped"`) and logs this run as
   a normal entry (`"reupload_of": "<file>"`). Journal + report as usual. Scene rotation counts it as this slot's scene.
1. **Which slot.** Runs start at 03:13, 04:13 and 05:13 America/New_York — right after Windsor's daily YouTube upload
   capacity resets (midnight Pacific) — and upload ahead of time for today's three publish slots. Get the current time
   (America/New_York): before 04:00 ET → slot **A** (publish 11:00 ET today); 04:00–05:00 ET → slot **B** (publish
   15:30 ET today); after 05:00 ET → slot **C** (publish 20:30 ET today). If a run is very late (after 10:00 ET), still
   use the earliest of today's slots that has no successful upload and is ≥ 20 min away. If `log/uploads.json` already has a successful upload for this
   date+slot, stop (nothing to do).
2. **Pick a scene** per `PLAYBOOK.md` (not among the last 8 keys in the log; follow the retention and
   monetization rules there). Pick a new random seed (any int < 2^31) and a duration of 20, 30 or 60 per the playbook mix.
3. **Render:** `python3 render.py --scene N --dur D --seed S --out videos/YYYY-MM-DD-<slot>-<key>.mp4`
   (takes 2–12 min — give the command a 15-minute timeout, or run it in the background and wait for it). It prints JSON with the on-screen captions (hook/mid/end) — the title and description must fit
   what is on screen. If it fails, retry once with another seed, then another scene.
4. **Look at the 4 preview frames** (`…-p1.jpg` … `-p4.jpg`) with the Read tool. Re-render if the quality bar in
   the playbook is not met. Delete the preview jpgs afterwards (never commit them).
5. **Write metadata** per `PLAYBOOK.md`: title, description (with hashtags on the last line), tags, category.
   Check against the last 10 log entries so nothing repeats.
6. **Publish the file:** `git add videos/<file>.mp4 && git commit -m "Add <file>" && git -c push.negotiate=true push`.
   Use the commit SHA for an immutable public URL:
   `https://raw.githubusercontent.com/toxicDaniell/satisfying-shorts/<sha>/videos/<file>.mp4`
7. **Upload** with the Windsor.ai connector: `execute_action` connector `youtube`, account `147441`,
   action `upload_video`, params `{video_url, title, description, tags, category_id, made_for_kids:false,
   privacy_status:"private", publish_at:"<slot time as ISO 8601 with the New York offset>"}` (or `public` without
   publish_at if the slot is < 20 min away / passed).
8. **Log** the result in `log/uploads.json` (append: date, slot, publish_at, scene key, seed, dur, file, title,
   description, category_id, hashtags, tags, video_id, url, status, error). On a failed upload also set `"retry":"pending"`
   so the next run re-uploads the same file. Also `git rm` video files older than 3 days. Commit and push.
9. **Journal** (Daniell's single overview page, in Russian): Claude Docs doc
   `fe759922-cd00-4fbf-998c-e285e9fc4e16` (https://claude.ai/artifact/YRTh7MGZJMUJn4jALVTHgH), tab body node
   `7d5162b5-b295`, section «Публикации». Use the Claude Docs tools (load the docs skill / `guide` topic.index and
   topic.editing first). Add ONE row at the TOP of the table (just under the header), columns:
   Дата (DD.MM.YYYY) · Выход (Рига) (HH:MM) · Сцена (key) · Заголовок · Ссылка (YouTube URL as a link) ·
   Статус (Запланирован / Опубликован / Ошибка) · Заметка (short, Russian; error reason if any).
   If the placeholder row «Первый запуск в 15:23 … Ожидается» is still there, delete it.
   Status colours (cell background via `set` attrs `background` on the status cell, topic.editing): Ошибка → red
   `#fbebeb`, Запланирован → yellow `#f9eeda`, Опубликован → green `#e5f4e4`. Every run also walks the existing rows:
   a «Запланирован» row whose publish time (Riga) has passed → change its text to «Опубликован» and make it green;
   an «Ошибка» row whose video was re-uploaded successfully → «Опубликован»/«Запланирован» with the new link and the
   matching colour, and a note «загружен повторно».
   Change nothing else in the doc. If the doc is unreachable, skip this step and mention it in the report.
10. **Report** to Daniell with SendUserMessage, in Russian, 2–4 lines: what was uploaded (title + link + publish
   time in Riga time), or what failed and why.

## Failure handling
- Windsor/YouTube quota errors ("quota … used up", "upload capacity is used up", "rate-limited"): log status `failed`
  with `"retry":"pending"`, report it. Do not loop retries; the next
  scheduled run continues normally.
- Never upload more than one video per run. Never change or delete videos already on the channel.
- If the GitHub push is refused or the Windsor connector is missing, report it to Daniell and stop.

## Tech notes
- Generator: `generator/index.html` (self-contained, deterministic: same scene+seed+duration → same video).
  Scenes 0–37, see the catalog in `PLAYBOOK.md`.
- `render.py` needs Python Playwright with the `chrome` channel and ffmpeg (both present in the cloud workspace).
- Output: 1440×2560 (YouTube serves higher-quality streams for 1440p uploads), 60 fps, H.264 High (CRF 18,
  max 12 Mbps) + AAC 192k, faststart; must stay < 95 MB.
