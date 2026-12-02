# Mwongozo wa usanidi — Ngosha Social

Hatua hizi hufanyika **mara moja**. Baada ya hapo, GitHub Actions huchapisha
kila siku saa 07:30, 13:00 na 20:00 EAT bila PC kuwaka.

---

## 0. Repo

Repo: `dullahngosha/ngosha-social` (public).

Kwa nini public: Instagram inahitaji URL ya umma ya media; repo public inatoa
**jsDelivr** (`cdn.jsdelivr.net/gh/dullahngosha/ngosha-social@main/...`) yenye
content-type sahihi (`video/mp4`) na dakika za Actions bila kikomo. Maudhui
yanachapishwa hadharani kwenye mitandao hivyo hata hivyo; siri haziko kwenye repo.

---

## 1. Facebook Page + Instagram Business

1. Hakikisha Instagram ni **Business/Creator** na imeunganishwa na Facebook Page
   (Page → Settings → Linked accounts → Instagram).
2. developers.facebook.com → **Create app** → type **Business**.
3. Add products: **Instagram Graph API** na **Facebook Login for Business**.
4. Graph API Explorer (developers.facebook.com/tools/explorer):
   - Chagua app yako.
   - Ruhusa: `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`,
     `instagram_basic`, `instagram_content_publish`, `business_management`.
   - Generate Access Token → ingia ukubali.
5. **Njia rahisi (inayopendekezwa)** — weka page token, Page ID na IG ID kwa
   script moja (inauliza App ID, App Secret na token fupi kwa getpass):
   ```
   py -3.13 tools/meta_setup.py --repo dullahngosha/ngosha-social
   ```
   Script inabadilisha token kuwa ya siku ~60, inachagua Page, inathibitisha
   IG Business, na kuweka `META_PAGE_TOKEN`, `META_PAGE_ID`,
   `META_IG_USER_ID`, `META_GRAPH_VERSION`. Ongeza `--dry-run` kuona tu.

6. **Njia ya mkono (hiari)** — kama unataka kubonyeza mwenyewe:
   ```
   GET /me/accounts?fields=id,name,instagram_business_account
   ```
   `id` = **META_PAGE_ID**; `instagram_business_account.id` = **META_IG_USER_ID**.
   Kisha badilisha token:
   ```
   GET /oauth/access_token?grant_type=fb_exchange_token
       &client_id={APP_ID}&client_secret={APP_SECRET}
       &fb_exchange_token={TOKEN_FUPI}
   ```
   na `GET /{PAGE_ID}?fields=access_token` kwa token ya Page, kisha:
   ```
   gh secret set META_PAGE_TOKEN --repo dullahngosha/ngosha-social
   gh variable set META_PAGE_ID --body "<page_id>" --repo dullahngosha/ngosha-social
   gh variable set META_IG_USER_ID --body "<ig_user_id>" --repo dullahngosha/ngosha-social
   gh variable set META_GRAPH_VERSION --body "v21.0" --repo dullahngosha/ngosha-social
   ```

Token ya Meta huisha ~siku 60. Rekodi tarehe ya kuisha na iandike upya kabla.

---

## 2. YouTube (Ngosha Multimedia)

1. console.cloud.google.com → project → **Enable YouTube Data API v3**.
2. OAuth consent screen → External → **In production** (sivyo token inaisha
   siku 7). Scope: `https://www.googleapis.com/auth/youtube.upload`.
3. Credentials → Create OAuth client ID → **Desktop app** (au Web app wenye
   redirect `http://localhost:8765/`).
4. Kwenye PC:
   ```
   set YT_CLIENT_ID=...
   set YT_CLIENT_SECRET=...
   py -3.13 tools/yt_auth.py
   ```
5. Weka token:
   ```
   gh secret set YT_CLIENT_ID --repo dullahngosha/ngosha-social
   gh secret set YT_CLIENT_SECRET --repo dullahngosha/ngosha-social
   gh secret set YT_REFRESH_TOKEN --repo dullahngosha/ngosha-social < yt_refresh_token.txt
   ```

Quota: `videos.insert` = 1,600 units; 10,000/siku = video 6 kwa siku. Ratiba
yetu ni video 2 kwa siku (asubuhi/jioni) + slideshow 1 mchana = 3 — ndani ya kikomo.

---

## 3. TikTok (@ngoshachatbot)

1. developers.tiktok.com → app → **Login Kit** + **Content Posting API**.
2. Redirect URI: `http://localhost:8765/`.
3. Scopes: `user.info.basic`, `video.publish`, `video.upload`.
4. Kwenye PC:
   ```
   set TIKTOK_CLIENT_KEY=...
   set TIKTOK_CLIENT_SECRET=...
   py -3.13 tools/tiktok_auth.py
   ```
5. Weka:
   ```
   gh secret set TIKTOK_CLIENT_KEY --repo dullahngosha/ngosha-social
   gh secret set TIKTOK_CLIENT_SECRET --repo dullahngosha/ngosha-social
   gh secret set TIKTOK_REFRESH_TOKEN --repo dullahngosha/ngosha-social
   gh variable set TIKTOK_USERNAME --body "ngoshachatbot" --repo dullahngosha/ngosha-social
   ```

Bila **audit** ya Content Posting API, post huwa `SELF_ONLY` (haonekani kwa
umma). Omba audit kwenye developer portal. Workflow husasisha refresh token
mpya yenyewe kwa `SECRETS_PAT`.

### SECRETS_PAT (rotation)

GitHub → Settings → Developer settings → Personal access tokens → **Tokens
(classic)** → Generate new token → scope `secrets: write` (na `repo` kwa repo
ya private). Weka:
```
gh secret set SECRETS_PAT --repo dullahngosha/ngosha-social
```

---

## 4. Media za umma (IG)

Variable:
```
gh variable set MEDIA_PUBLIC_BASE \
  --body "https://cdn.jsdelivr.net/gh/dullahngosha/ngosha-social@main" \
  --repo dullahngosha/ngosha-social
```

Repo ikiwa private, hii haitafanya kazi — tumia host ya umma (Cloudflare R2
free tier au GitHub Pages) na uweke base yake.

---

## 5. Weka kila kitu kwa script (njia rahisi)

```
py -3.13 tools/setup_secrets.py --repo dullahngosha/ngosha-social
```

Inauliza kila siri kwa getpass; Enter = ruka. Haiandiki disk.

---

## 6. Majaribio

Actions → **social-publish** → Run workflow:

| Jaribio | date | slot | platforms | dry_run |
|---|---|---|---|---|
| 1 | siku ya kesho | asubuhi | all | ✅ |
| 2 | siku ya kesho | asubuhi | fb | ⬜ |
| 3 | siku ya kesho | asubuhi | ig | ⬜ |
| 4 | siku ya kesho | asubuhi | yt | ⬜ |
| 5 | siku ya kesho | asubuhi | tiktok | ⬜ |

Angalia `reports/YYYY-MM-DD.md` na links. Kila kosa huandikwa kwenye
`logs/YYYY-MM-DD.jsonl`.

## 7. Uendeshaji wa kila siku

- Siku mpya: nakili folda → `content/`, endesha `tools/prepare_ig.py` na
  `tools/validate_posts.py`, commit, push.
- Dedupe ni `state/posted.json`; post iliyofanikiwa hairudiwi.
- Cron ikichelewa > dakika 150 → `skipped_stale`.
- Kosa la jukwaa moja halizuii lingine.
- Ripoti ya siku: `reports/YYYY-MM-DD.md`.
