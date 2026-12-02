# Ngosha Social — uchapishaji wa cloud bila PC

GitHub Actions inachapisha maudhui ya kila siku kwenye **Instagram, Facebook Page,
TikTok na YouTube** kwa API rasmi za bure. PC haihitaji kuwaka.

## Ratiba (EAT, UTC+3)

| Kipindi | Cron (UTC) | Mpangilio |
|---|---|---|
| asubuhi | `30 4 * * *` | IG 07:30 → FB 07:35 → TikTok 07:40 → YT 07:45 |
| mchana | `0 10 * * *` | IG/FB 13:00–13:05, TikTok/YT 13:10–13:15 |
| jioni | `0 17 * * *` | IG 20:00 → FB 20:05 → TikTok 20:10 → YT 20:15 |

Muda halisi wa kila jukwaa unatoka `times` ndani ya `posts.json`; workflow
inasubiri hadi dakika husika ndani ya job moja.

## Muundo

```
content/siku-NN/posts.json     # schema halisi ya roboti
content/siku-NN/...            # video, carousel (PNG + JPEG ya IG)
tools/publish.py               # mchapishaji (IG, FB, TikTok, YT)
tools/prepare_ig.py            # PNG → JPEG kwa IG
tools/validate_posts.py        # ukaguzi wa posts.json
tools/yt_auth.py               # OAuth ya YouTube (mara moja, PC)
tools/tiktok_auth.py           # OAuth ya TikTok (mara moja, PC)
state/posted.json              # dedupe: date|slot|platform
logs/YYYY-MM-DD.jsonl          # log ya kila jaribio
reports/YYYY-MM-DD.md          # ripoti ya siku
```

`posts.json` (halisi):

```json
{
  "date": "2026-12-04",
  "posts": [
    {
      "id": "am-video",
      "type": "video",
      "file": "video-1.mp4",
      "title": "Kichwa cha YouTube #shorts",
      "caption": "Maelezo + hashtags",
      "times": {"instagram": "07:30", "facebook": "07:35",
                "tiktok": "07:40", "youtube": "07:45"}
    },
    {
      "id": "midday-carousel",
      "type": "carousel",
      "files": ["carousel-1/01.png", "carousel-1/02.png"],
      "caption": "Maelezo",
      "times": {"instagram": "13:00", "facebook": "13:05"}
    }
  ]
}
```

## Siri (GitHub Secrets)

| Jina | Aina | Maelezo |
|---|---|---|
| `META_PAGE_TOKEN` | secret | Page access token ya muda mrefu |
| `META_PAGE_ID` | variable | ID ya Page |
| `META_IG_USER_ID` | variable | ID ya IG Business |
| `META_GRAPH_VERSION` | variable | mf. `v21.0` (hiari) |
| `YT_CLIENT_ID` / `YT_CLIENT_SECRET` / `YT_REFRESH_TOKEN` | secret | OAuth ya YouTube |
| `TIKTOK_CLIENT_KEY` / `TIKTOK_CLIENT_SECRET` / `TIKTOK_REFRESH_TOKEN` | secret | OAuth ya TikTok |
| `SECRETS_PAT` | secret | PAT yenye `secrets: write` (rotation ya TikTok) |
| `MEDIA_PUBLIC_BASE` | variable | Base ya URL za umma za media (IG) |
| `TIKTOK_USERNAME` | variable | chaguo-msingi `ngoshachatbot` |

### Kwa nini repo iwe public?

Instagram inahitaji **URL ya umma** ya media (`image_url` / `video_url`).
Repo ya public inatoa **jsDelivr** (`cdn.jsdelivr.net/gh/<owner>/<repo>@main/...`)
yenye content-type sahihi (`video/mp4`, `image/jpeg`) na Actions dakika zisizo
na kikomo. Maudhui yanachapishwa hadharani kwenye mitandao hivyo hata hivyo.
Siri haziko kwenye repo — ziko GitHub Secrets.

Kama repo ni private, weka `MEDIA_PUBLIC_BASE` kwenye host ya umma (mf. Cloudflare
R2 free tier au GitHub Pages ya repo nyingine ya public).

## Usanidi (mara moja)

```bash
# 1) Repo (badilisha visibility kama unataka private)
gh repo create dullahngosha/ngosha-social --public --source . --remote origin --push

# 2) Secrets
gh secret set META_PAGE_TOKEN
gh secret set YT_CLIENT_ID
gh secret set YT_CLIENT_SECRET
gh secret set YT_REFRESH_TOKEN
gh secret set TIKTOK_CLIENT_KEY
gh secret set TIKTOK_CLIENT_SECRET
gh secret set TIKTOK_REFRESH_TOKEN
gh secret set SECRETS_PAT

# 3) Variables
gh variable set META_PAGE_ID --body "..."
gh variable set META_IG_USER_ID --body "..."
gh variable set META_GRAPH_VERSION --body "v21.0"
gh variable set TIKTOK_USERNAME --body "ngoshachatbot"
gh variable set MEDIA_PUBLIC_BASE --body "https://cdn.jsdelivr.net/gh/dullahngosha/ngosha-social@main"
```

### YouTube refresh token

```bash
set YT_CLIENT_ID=...
set YT_CLIENT_SECRET=...
python tools/yt_auth.py
```

Ruhusu redirect URI `http://localhost:8765/` kwenye Google Cloud Console na
hakikisha OAuth app iko **In production** (sivyo token inaisha siku 7).

### TikTok refresh token

```bash
set TIKTOK_CLIENT_KEY=...
set TIKTOK_CLIENT_SECRET=...
python tools/tiktok_auth.py
```

Redirect URI lazima ilingane na ile iliyosajiliwa kwenye app (mf.
`http://localhost:8765/`). Bila audit ya TikTok, post huwa `SELF_ONLY`; omba
audit kwenye developer portal kwa post za umma.

## Kuongeza siku mpya

```bash
# 1) Nakili folda ya siku kutoka Drive/roboti hadi content/
# 2) Tengeneza JPEG za IG na kagua
python tools/prepare_ig.py
python tools/validate_posts.py

# 3) Jaribu bila kuchapisha
python tools/publish.py --date 2026-12-04 --slot asubuhi --dry-run --no-wait

# 4) Push
git add content && git commit -m "content: siku-04" && git push
```

## Jaribio la moja kwa moja

Actions → **social-publish** → Run workflow:

1. `dry_run=true`, `platforms=all` — hakuna kuchapisha.
2. `dry_run=false`, `platforms=fb` — jaribio moja (FB Page).
3. Kisha `ig`, `yt`, `tiktok` mmoja mmoja.
4. Ikifaulu, cron inaendelea yenyewe kila siku.

## Kanuni

- Zana za bure tu. Hakuna huduma ya kulipia.
- Siri haziko kwenye repo; hazichapishwi kwenye logs.
- Dedupe: `state/posted.json`; `--force` ndiyo huweza kurudia.
- Cron ikichelewa > dakika 150 tangu muda wa kazi → `skipped_stale` (hapana
  kuchapisha maudhui ya zamani).
- Kosa la jukwaa moja halizuii jukwaa lingine; workflow inaishia exit 1.
- Muziki/maudhui: `Kali Fusion Overture.mp3` pekee (utekelezaji wa content).
- Facebook Profile binafsi haina API; roboti ya PC inabaki backup.

## Mapungufu yanayojulikana

- Token ya Meta huhitaji kuimarishwa kila ~siku 60.
- TikTok refresh token hubadilika kila refresh; workflow huiandika upya kwa
  `SECRETS_PAT`.
- TikTok bila audit = post za `SELF_ONLY`.
- IG inakubali JPEG pekee; `prepare_ig.py` hutengeneza `.jpg` kando ya `.png`.
- Media inabaki kwenye git history; safisha `content/` ya zamani kadri inavyokua.
- GitHub cron huanza dakika 3–20 baadaye; mpangilio wa jukwaa huhifadhiwa kwa
  muda kamili ndani ya job.
