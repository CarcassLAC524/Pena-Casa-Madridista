#!/usr/bin/env python3
"""Génère le site de la Peña Casa Madridista avec les vrais matchs et classements.

Source : API football-data.org v4 (offre gratuite).
Utilisation :
  FOOTBALL_DATA_TOKEN=xxxx python3 scripts/build.py            -> écrit _site/
  python3 scripts/build.py --fixtures tests/fixtures            -> test hors ligne
Fichiers modifiables à la main :
  data/lieux.json   lieu où la peña regarde chaque match ("AAAA-MM-JJ": "texte")
  data/coupe.json   matchs de Coupe du Roi (non couverts par l'offre gratuite)
  data/emissions.json   épisodes de Parlons Real (vidéos Facebook en direct)
  data/historia.json   épisodes de Historia que hiciste (vidéos YouTube)
  data/actualites.json   publications Facebook épinglées (si le secret FACEBOOK_PAGE_TOKEN manque)
  data/analyses.json   analyses vidéo des matchs (Facebook), reliées au match par sa date
  data/intervenants.json   intervenants de Parlons Real (photo dans site/img/intervenants/)
"""
import html, json, os, re, shutil, sys, time, urllib.parse, urllib.request, urllib.error
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "_site")
TZ = ZoneInfo("Africa/Casablanca")  # heure officielle du Maroc
API = "https://api.football-data.org/v4"
RM_ID = 86  # Real Madrid CF chez football-data.org

COMP = {"PD": ("LIGA", "LaLiga"), "CL": ("LDC", "Ligue des champions"), "CDR": ("CDR", "Coupe du Roi")}
# Noms affichés en français (les autres viennent de l'API)
NOMS = {
    "Barça": "FC Barcelone", "FC Barcelona": "FC Barcelone", "Atleti": "Atlético de Madrid",
    "Sevilla FC": "Séville FC", "Sevilla": "Séville FC", "Valencia": "Valence CF", "Valencia CF": "Valence CF",
    "Mallorca": "Majorque", "RCD Mallorca": "Majorque", "Celta": "Celta de Vigo", "Betis": "Real Betis",
    "Bayern": "Bayern Munich", "FC Bayern München": "Bayern Munich", "PSG": "Paris SG", "Paris Saint-Germain FC": "Paris SG",
    "Napoli": "Naples", "Man City": "Manchester City", "Man United": "Manchester United",
    "Leverkusen": "Bayer Leverkusen", "Frankfurt": "Eintracht Francfort", "Dortmund": "Borussia Dortmund",
    "Brugge": "Club Bruges", "Club Brugge KV": "Club Bruges", "København": "FC Copenhague", "Sporting CP": "Sporting CP",
}
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
MOIS_C = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
JOURS_C = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."]
E = html.escape


def get(path, fixtures, token):
    if fixtures:
        name = path.strip("/").replace("/", "_").split("?")[0] + ".json"
        with open(os.path.join(fixtures, name), encoding="utf-8") as f:
            return json.load(f)
    req = urllib.request.Request(API + path, headers={"X-Auth-Token": token})
    for essai in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429 and essai < 2:  # limite de 10 requêtes / minute
                time.sleep(65)
                continue
            raise


def nom(team):
    if not team:
        return "À déterminer"
    for k in (team.get("shortName"), team.get("name")):
        if k and k in NOMS:
            return NOMS[k]
    return team.get("shortName") or team.get("name") or "À déterminer"


def local(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(TZ)


LOGOS = {}  # nom affiché -> blason (champ "crest" de football-data.org)


def retenir_logo(team):
    if team and team.get("crest"):
        LOGOS.setdefault(nom(team), team["crest"])


def logo(n, cls="lg"):
    """Blason officiel du club si on le connaît, sinon ses initiales."""
    url = LOGOS.get(n)
    if url:
        return f'<img class="{cls}" src="{E(url)}" alt="" loading="lazy" width="64" height="64">'
    return f'<span class="{cls} ini">{E(initiales(n))}</span>'


def initiales(n):
    mots = [m for m in n.replace("-", " ").split() if len(m) > 2 or m[:1].isupper()]
    return "".join(m[0] for m in mots[:2]).upper() or n[:2].upper()


def tour(m):
    if m.get("matchday") and m.get("stage") in (None, "REGULAR_SEASON", "LEAGUE_STAGE"):
        return f"J{m['matchday']}"
    etapes = {"PLAYOFFS": "Barrages", "LAST_16": "Huitièmes de finale", "QUARTER_FINALS": "Quarts de finale",
              "SEMI_FINALS": "Demi-finales", "FINAL": "Finale"}
    return etapes.get(m.get("stage"), m.get("stage") or "")


def resultat(m):
    w = (m.get("score") or {}).get("winner")
    if w == "DRAW":
        return "N"
    home = m["homeTeam"].get("id") == RM_ID
    return "V" if (w == "HOME_TEAM") == home else "D"


def charger_matchs(fixtures, token):
    data = get(f"/teams/{RM_ID}/matches", fixtures, token)
    out = []
    for m in data.get("matches", []):
        code = (m.get("competition") or {}).get("code")
        if code not in COMP:
            continue
        ft = (m.get("score") or {}).get("fullTime") or {}
        retenir_logo(m.get("homeTeam"))
        retenir_logo(m.get("awayTeam"))
        fini = m.get("status") == "FINISHED"
        out.append({"utc": m["utcDate"], "c": code, "r": tour(m), "h": nom(m["homeTeam"]), "a": nom(m["awayTeam"]),
                    "s": [ft.get("home"), ft.get("away")] if fini else None, "res": resultat(m) if fini else None,
                    "status": m.get("status")})
    # Coupe du Roi : saisie manuelle
    try:
        with open(os.path.join(ROOT, "data", "coupe.json"), encoding="utf-8") as f:
            for m in json.load(f):
                s = m.get("score")
                for cle, equipe in (("logo_domicile", "domicile"), ("logo_exterieur", "exterieur")):
                    if m.get(cle):
                        LOGOS[m[equipe]] = m[cle]
                out.append({"utc": m["date_utc"], "c": "CDR", "r": m.get("tour", ""), "h": m["domicile"], "a": m["exterieur"],
                            "s": s, "res": m.get("resultat") if s else None, "status": "FINISHED" if s else "SCHEDULED"})
    except FileNotFoundError:
        pass
    out.sort(key=lambda m: m["utc"])
    return out


def lieux():
    try:
        with open(os.path.join(ROOT, "data", "lieux.json"), encoding="utf-8") as f:
            return {k: v for k, v in json.load(f).items() if not k.startswith("_")}
    except FileNotFoundError:
        return {}

FB_PAGE = "https://www.facebook.com/PenaCasaMadridista"


def url_video_facebook(lien):
    """Adresse de la vidéo utilisable par le lecteur Facebook, ou None.

    Accepte l'adresse de la vidéo (.../videos/123..., .../reel/123..., ...watch/?v=123...) ou un lien
    de partage court (facebook.com/share/v/...), que l'on essaie de suivre.
    """
    lien = (lien or "").strip()
    if "/share/" in lien or "fb.watch" in lien:
        try:
            req = urllib.request.Request(lien, headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "fr"})
            with urllib.request.urlopen(req, timeout=20) as r:
                corps = r.read(400000).decode("utf-8", "ignore")
                lien = r.geturl()
            og = re.search(r'property="og:url" content="([^"]+)"', corps)
            if "/videos/" not in lien and og:
                lien = html.unescape(og.group(1))
        except Exception:
            pass
    m = (re.search(r"/videos/(?:[^/?#]+/)?(\d{6,})", lien) or re.search(r"/reel/(\d{6,})", lien)
         or re.search(r"[?&]v=(\d{6,})", lien))
    return f"{FB_PAGE}/videos/{m.group(1)}/" if m else None


def lecteur(url):
    q = urllib.parse.urlencode({"href": url, "show_text": "false", "width": "1280"})
    return "https://www.facebook.com/plugins/video.php?" + q


def id_youtube(lien):
    """Identifiant d'une vidéo YouTube (youtu.be/..., watch?v=..., /live/..., /shorts/...), ou None."""
    m = re.search(r"(?:youtu\.be/|[?&]v=|/(?:live|shorts|embed)/)([A-Za-z0-9_-]{11})", (lien or "").strip())
    return m.group(1) if m else None


PLATEFORMES = {
    # nom: (fonction lien -> (lecteur, adresse publique) ou None, libellé du bouton)
    "facebook": (lambda l: (lambda u: (lecteur(u), u) if u else None)(url_video_facebook(l)), "Voir sur Facebook"),
    "youtube": (lambda l: (lambda i: (f"https://www.youtube-nocookie.com/embed/{i}?rel=0",
                                      f"https://www.youtube.com/watch?v={i}") if i else None)(id_youtube(l)),
                "Voir sur YouTube"),
}


def emissions(fichier="emissions.json", plateforme="facebook", nom="Parlons Real", vide="", note=""):
    try:
        with open(os.path.join(ROOT, "data", fichier), encoding="utf-8") as f:
            eps = [e for e in json.load(f) if isinstance(e, dict) and e.get("lien")]
    except FileNotFoundError:
        eps = []
    eps.sort(key=lambda e: (str(e.get("date", "")), e.get("episode") or 0), reverse=True)
    if not eps:
        return f'<div class="empty soon"><b>Épisodes bientôt disponibles</b>{vide}</div>'
    convertir, voir = PLATEFORMES[plateforme]
    items, premier = "", None
    for e in eps:
        res = convertir(e["lien"])
        if not res:
            print(f"Attention : lien {plateforme} non reconnu pour l'épisode {e.get('episode', '?')} ({fichier}) : {e['lien']}")
        n = e.get("episode")
        titre = e.get("titre") or (f"Épisode {n}" if n else nom)
        quand = ""
        try:
            d = datetime.strptime(str(e.get("date", "")), "%Y-%m-%d")
            quand = f"{JOURS[d.weekday()]} {d.day} {MOIS[d.month-1]} {d.year}"
        except ValueError:
            pass
        num = f'<span class="n">#{E(str(n))}</span>' if n else '<span class="n">▶</span>'
        txt = f'<span>{E(titre)}<small>{E(quand.capitalize())}</small></span><span class="t">{E(e.get("duree", ""))}</span>'
        if res:
            src, url = res
            if premier is None:
                premier = (src, titre, quand, url)
            on = " on" if premier[0] == src else ""
            items += (f'<li><button type="button" class="ep{on}" data-src="{E(src)}" data-t="{E(titre)}" '
                      f'data-d="{E(quand.capitalize())}" data-u="{E(url)}">{num}{txt}</button></li>')
        else:
            items += f'<li><a class="ep" href="{E(e["lien"])}" target="_blank" rel="noopener">{num}{txt}</a></li>'
    if premier:
        src, titre, quand, url = premier
        joueur = (f'<figure class="player"><div class="vid"><iframe class="pv" src="{E(src)}" title="{E(titre)}" loading="lazy" '
                  'allow="autoplay; clipboard-write; encrypted-media; picture-in-picture; web-share" allowfullscreen></iframe></div>'
                  f'<figcaption><b class="pv-t">{E(titre)}</b><span class="pv-d">{E(quand.capitalize())}</span>'
                  f'<a class="pv-u" href="{E(url)}" target="_blank" rel="noopener">{voir}</a></figcaption></figure>')
    else:
        joueur = '<div class="ph big" data-v="4"></div>'
    return (f'<div class="show">{joueur}<div><h2 style="font-size:32px">Derniers épisodes</h2>'
            f'<ul class="eps">{items}</ul>{note}</div></div>')


def url_publication_facebook(lien):
    """Adresse d'une publication Facebook ; suit les liens de partage courts (facebook.com/share/p/...)."""
    lien = (lien or "").strip()
    if "/share/" in lien:
        try:
            req = urllib.request.Request(lien, headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "fr"})
            with urllib.request.urlopen(req, timeout=20) as r:
                corps = r.read(400000).decode("utf-8", "ignore")
                lien = r.geturl()
            og = re.search(r'property="og:url" content="([^"]+)"', corps)
            if "/share/" in lien and og:
                lien = html.unescape(og.group(1))
        except Exception:
            pass
    return lien.split("?")[0].split("#")[0]


GRAPH = "https://graph.facebook.com/v26.0"


def publications_facebook(fixtures):
    """Dernières publications de la page, via l'API Graph (jeton de page en secret FACEBOOK_PAGE_TOKEN).

    Renvoie None si le jeton manque ou si Facebook ne répond pas : on garde alors data/actualites.json.
    """
    champs = ("message,created_time,permalink_url,full_picture,status_type,"
              "attachments{media_type,type,title,url}")
    if fixtures:
        chemin = os.path.join(fixtures, "facebook_posts.json")
        if not os.path.exists(chemin):
            return None
        with open(chemin, encoding="utf-8") as f:
            return json.load(f).get("data", [])
    jeton = os.environ.get("FACEBOOK_PAGE_TOKEN", "").strip()
    if not jeton:
        return None
    url = f"{GRAPH}/me/posts?" + urllib.parse.urlencode({"fields": champs, "limit": "12", "access_token": jeton})
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return json.load(r).get("data", [])
    except urllib.error.HTTPError as e:
        try:
            msg = json.load(e).get("error", {}).get("message", "")
        except Exception:
            msg = ""
        print(f"Attention : Facebook a refusé la lecture des publications (erreur {e.code}) {msg[:160]}")
    except Exception as e:
        print(f"Attention : Facebook injoignable ({type(e).__name__})")
    return None


def carte_publication(p):
    lien = p.get("permalink_url") or FB_PAGE
    att = ((p.get("attachments") or {}).get("data") or [{}])[0]
    texte = (p.get("message") or att.get("title") or "").strip()
    image = p.get("full_picture")
    if not texte and not image:
        return ""
    video = "video" in (att.get("media_type") or "") or "video" in (p.get("status_type") or "")
    quand = ""
    try:
        d = datetime.strptime(p["created_time"], "%Y-%m-%dT%H:%M:%S%z").astimezone(TZ)
        quand = f"{d.day} {MOIS[d.month-1]} {d.year}"
    except (KeyError, ValueError):
        pass
    img = ""
    if image:
        img = (f'<a class="nimg{" vid" if video else ""}" href="{E(lien)}" target="_blank" rel="noopener" aria-label="Voir sur Facebook">'
               f'<img src="{E(image)}" alt="" loading="lazy" referrerpolicy="no-referrer"></a>')
    corps = f'<p>{E(texte).replace(chr(10), "<br>")}</p>' if texte else ""
    return (f'<article class="nc">{img}<div class="tx"><span class="meta">{quand}</span>{corps}'
            f'<a class="more" href="{E(lien)}" target="_blank" rel="noopener">{"Regarder" if video else "Lire"} sur Facebook</a></div></article>')


def actualites(fixtures=None):
    posts = publications_facebook(fixtures)
    if posts:
        cartes = "".join(carte_publication(p) for p in posts)
        if cartes:
            return (f'<div class="ncs">{cartes}</div><p class="note" style="text-align:center">Mis à jour automatiquement depuis '
                    f'<a href="{FB_PAGE}" target="_blank" rel="noopener">la page Facebook de la peña</a>.</p>')
    try:
        with open(os.path.join(ROOT, "data", "actualites.json"), encoding="utf-8") as f:
            items = [a for a in json.load(f) if isinstance(a, dict) and a.get("lien")]
    except FileNotFoundError:
        items = []
    items.sort(key=lambda a: str(a.get("date", "")), reverse=True)
    if not items:
        return ('<div class="empty soon"><b>Actualités bientôt disponibles</b> Suivez la peña sur '
                f'<a href="{FB_PAGE}" target="_blank" rel="noopener">sa page Facebook</a>.</div>')
    h = ""
    for a in items:
        url = url_publication_facebook(a["lien"])
        titre = a.get("titre") or "Publication de la peña"
        h += (f'<article class="post"><div class="fb-post" data-href="{E(url)}" data-width="500" data-show-text="true" data-lazy="true">'
              f'<blockquote cite="{E(url)}" class="fb-xfbml-parse-ignore"><a href="{E(url)}" target="_blank" rel="noopener">'
              f'{E(titre)}</a><small>Voir la publication sur Facebook</small></blockquote></div></article>')
    return (f'<div class="posts">{h}</div><p class="note" style="text-align:center">Toute l\'actualité de la peña sur '
            f'<a href="{FB_PAGE}" target="_blank" rel="noopener">sa page Facebook</a>.</p>')


def analyses(ms):
    """Analyses vidéo de la peña (data/analyses.json), reliées au match du Real joué à la date "match"."""
    try:
        with open(os.path.join(ROOT, "data", "analyses.json"), encoding="utf-8") as f:
            items = [a for a in json.load(f) if isinstance(a, dict) and a.get("lien")]
    except FileNotFoundError:
        items = []
    items.sort(key=lambda a: str(a.get("match", "")), reverse=True)
    if not items:
        return ('<div class="empty soon"><b>Analyses bientôt disponibles</b> Retrouvez les vidéos de la peña sur '
                f'<a href="{FB_PAGE}" target="_blank" rel="noopener">sa page Facebook</a>.</div>')
    par_jour = {local(m["utc"]).strftime("%Y-%m-%d"): m for m in ms}
    h = ""
    for a in items:
        m = par_jour.get(str(a.get("match", "")))
        if m:
            d = local(m["utc"])
            r = m["r"]
            r = f"{r[1:]}e journée" if re.fullmatch(r"J\d+", r or "") else r
            meta = [COMP[m["c"]][1], r, date_longue(d)]
            dom, ext = m["h"], m["a"]
            score = f'{m["s"][0]} – {m["s"][1]}' if m["s"] else "–"
        else:
            meta = [a.get("competition", ""), a.get("tour", "")]
            try:
                meta.append(date_longue(datetime.strptime(str(a.get("match")), "%Y-%m-%d")))
            except ValueError:
                pass
            dom, ext, score = a.get("domicile", ""), a.get("exterieur", ""), a.get("score", "–")
            if a.get("match"):
                print(f"Attention : aucun match du Real trouvé le {a.get('match')} pour l'analyse « {a.get('titre', '')} »")
        if a.get("lieu"):
            meta.append(a["lieu"])
        meta = " · ".join(x for x in meta if x)
        url = url_video_facebook(a["lien"])
        vertical = a.get("format") == "vertical"
        if url:
            joueur = (f'<div class="anvid{" vert" if vertical else ""}"><iframe src="{E(lecteur(url))}" title="{E(a.get("titre", "Analyse"))}" '
                      'loading="lazy" allow="autoplay; clipboard-write; encrypted-media; picture-in-picture; web-share" allowfullscreen></iframe></div>')
        else:
            url = a["lien"]
            joueur = ""
        duree = f' · {E(a["duree"])}' if a.get("duree") else ""
        h += (f'<article class="anv{" vert" if vertical else ""}">{joueur}<div>'
              f'<div class="scoreboard"><span class="meta">{E(meta)}</span>'
              f'<div class="sbm"><b>{logo(dom, "crest")}{E(dom)}</b><span class="fin">{E(score)}</span><b>{logo(ext, "crest")}{E(ext)}</b></div></div>'
              f'<div class="ana"><span class="meta" style="color:var(--goldd);font-weight:700;font-size:14px">L\'analyse vidéo de la peña{duree}</span>'
              f'<h2>{E(a.get("titre", ""))}</h2><p>{E(a.get("texte", ""))}</p>'
              f'<a class="more" href="{E(url)}" target="_blank" rel="noopener">Voir sur Facebook</a></div></div></article>')
    return h


def galerie():
    """Vidéos de la galerie (data/galerie.json) : YouTube ou Facebook, la plus récente en premier."""
    try:
        with open(os.path.join(ROOT, "data", "galerie.json"), encoding="utf-8") as f:
            vids = [v for v in json.load(f) if isinstance(v, dict) and v.get("lien")]
    except FileNotFoundError:
        vids = []
    vids.sort(key=lambda v: str(v.get("date", "")), reverse=True)
    larges, verticales = "", ""
    for v in vids:
        plateforme = "youtube" if id_youtube(v["lien"]) else "facebook"
        convertir, voir = PLATEFORMES[plateforme]
        res = convertir(v["lien"])
        if not res:
            print(f"Attention : vidéo de galerie non reconnue : {v['lien']}")
            continue
        src, url = res
        quand = ""
        try:
            d = datetime.strptime(str(v.get("date", "")), "%Y-%m-%d")
            quand = f"{d.day} {MOIS[d.month-1]} {d.year}"
        except ValueError:
            pass
        meta = " · ".join(x for x in [quand, v.get("source", ""), v.get("duree", "")] if x)
        vert = v.get("format") == "vertical"
        carte = (f'<figure class="gv{" vert" if vert else ""}"><div class="gvf"><iframe src="{E(src)}" title="{E(v.get("titre", "Vidéo"))}" loading="lazy" '
                 'allow="autoplay; clipboard-write; encrypted-media; picture-in-picture; web-share" allowfullscreen></iframe></div>'
                 f'<figcaption><b>{E(v.get("titre", ""))}</b><small>{E(meta)}</small>'
                 f'<a class="more" href="{E(url)}" target="_blank" rel="noopener">{voir}</a></figcaption></figure>')
        if vert:
            verticales += carte
        else:
            larges += carte
    if not (larges or verticales):
        return '<div class="empty soon"><b>Vidéos bientôt disponibles</b></div>'
    h = f'<div class="gvids">{larges}</div>' if larges else ""
    if verticales:
        h += f'<h3 class="gsub">Reels de la peña</h3><div class="gvids vert">{verticales}</div>'
    return h


def intervenants(page="parlons-real", emission="Parlons Real"):
    try:
        with open(os.path.join(ROOT, "data", "intervenants.json"), encoding="utf-8") as f:
            gens = [g for g in json.load(f) if isinstance(g, dict) and g.get("nom")
                    and page in g.get("emissions", ["parlons-real"])]
    except FileNotFoundError:
        gens = []
    if not gens:
        return ""
    cartes = ""
    for g in gens:
        nom = g["nom"]
        if g.get("photo"):
            photo = f'<img class="av" src="{E(g["photo"])}" alt="{E(nom)}" width="160" height="160" loading="lazy">'
        else:
            photo = f'<span class="av">{E(initiales(nom))}</span>'
        role = f'<small>{E(g["role"])}</small>' if g.get("role") else ""
        liens = "".join(
            f'<a href="{E(r["lien"])}" target="_blank" rel="noopener"><b>{E(r.get("nom", ""))}</b> {E(r.get("compte", ""))}</a>'
            for r in g.get("reseaux", []) if isinstance(r, dict) and r.get("lien"))
        cartes += f'<article class="host">{photo}<h3>{E(nom)}</h3>{role}<div class="soc">{liens}</div></article>'
    return (f'<section class="band soft"><div class="in"><div class="rule"></div><h2 style="font-size:32px">Les intervenants</h2>'
            f'<p class="note" style="margin-top:6px">Ceux qui font vivre {E(emission)}.</p>'
            f'<div class="hosts">{cartes}</div></div></section>')


def ligne_match(m, lieu):
    d = local(m["utc"])
    jour = f'<div class="d">{JOURS_C[d.weekday()]}<b>{d.day}</b>{MOIS_C[d.month-1]}</div>'
    titre = f'<div class="m"><span class="tm">{logo(m["h"])}{E(m["h"])} – {logo(m["a"])}{E(m["a"])}</span><small><span class="cbadge c-{COMP[m["c"]][0]}">{COMP[m["c"]][1]}</span>{E(m["r"])}</small></div>'
    if m["s"]:
        droite = f'<div class="res"><span class="sc">{m["s"][0]} – {m["s"][1]}</span><span class="wdl {m["res"]}">{m["res"]}</span></div>'
        pill = ""
    else:
        heure = "Horaire à confirmer" if m["status"] == "SCHEDULED" and d.hour == 0 else d.strftime("%H:%M")
        droite = f'<div class="h">{heure}</div>'
        pill = f'<span class="pill{" r" if m["c"] == "CL" else ""}">{E(lieu)}</span>' if lieu else ""
    return f'<div class="row" data-c="{COMP[m["c"]][0]}">{jour}{titre}{droite}{pill}</div>'


def liste(ms, lx):
    h, cur = "", None
    for m in ms:
        d = local(m["utc"])
        mo = (d.year, d.month)
        if mo != cur:
            if cur:
                h += "</div></div>"
            h += f'<div class="mgroup"><h3 class="month">{MOIS[d.month-1]} {d.year}</h3><div class="fx">'
            cur = mo
        h += ligne_match(m, lx.get(d.strftime("%Y-%m-%d"), ""))
    return h + ("</div></div>" if cur else "")


def date_longue(d):
    return f"{JOURS[d.weekday()]} {d.day} {MOIS[d.month-1]}"


def rendu_calendrier(ms, lx):
    a_venir = [m for m in ms if not m["s"] and m["status"] not in ("CANCELLED",)]
    joues = [m for m in ms if m["s"]][::-1]
    fx = (f'<div id="fx-next">{liste(a_venir, lx)}</div><div id="fx-past" hidden>{liste(joues, lx)}</div>'
          '<div class="empty" id="fx-empty" hidden>Aucun match dans cette compétition pour l\'instant.</div>')
    if not a_venir:
        nxt = '<div class="l"><span class="comp">Prochain match</span><b>Le calendrier sera publié prochainement.</b></div>'
        return fx, nxt, nxt.replace('class="l"', 'class="l" style="padding:0"'), ""
    n = a_venir[0]
    d = local(n["utc"])
    lieu = lx.get(d.strftime("%Y-%m-%d"), "")
    comp = f'{COMP[n["c"]][1]} · {E(n["r"])}'
    equipes = (f'<div class="teams"><div>{logo(n["h"], "crest")}<b>{E(n["h"])}</b></div><span class="vs">contre</span>'
               f'<div>{logo(n["a"], "crest")}<b>{E(n["a"])}</b></div></div>')
    infos = f'<div class="minfo"><span><b>{date_longue(d)}</b></span><span><b>{d.strftime("%H:%M")}</b> heure du Maroc</span></div>'
    cd = ('<div class="cd"><span class="lab">Coup d\'envoi dans</span><div><b id="cd-j">–</b><small>jours</small></div>'
          '<div><b id="cd-h">–</b><small>heures</small></div><div><b id="cd-m">–</b><small>min</small></div><div><b id="cd-s">–</b><small>s</small></div>'
          + (f'<span class="where">Avec la peña : <b>{E(lieu)}</b></span>' if lieu else "") + "</div>")
    nxt = f'<div class="l" data-kick="{n["utc"]}"><span class="comp">Prochain match · {comp}</span>{equipes}{infos}</div>{cd}'
    home = (f'<a class="mcard" href="#calendrier" style="text-decoration:none"><span class="comp">Prochain match · {comp}</span>'
            f'<div class="teams"><b>{logo(n["h"])}{E(n["h"])}</b><span class="vs">contre</span><b>{logo(n["a"])}{E(n["a"])}</b></div>'
            f'<div class="minfo"><span>{date_longue(d).capitalize()}</span><span><b>{d.strftime("%H:%M")}</b> heure du Maroc</span>'
            + (f'<span>Diffusion : <b>{E(lieu)}</b></span>' if lieu else "") + "</div></a>")
    hero = (f'<b>{E(n["h"])} – {E(n["a"])} · {JOURS_C[d.weekday()]} {d.day} {MOIS_C[d.month-1]}, {d.strftime("%H:%M")}</b>')
    return fx, nxt, home, hero


FORME = {"W": "V", "D": "N", "L": "D"}


def forme_html(f):
    if not f:
        return ""
    return '<span class="form">' + "".join(f'<span class="wdl {x}">{x}</span>' for x in f) + "</span>"


def zone_liga(p):
    return "var(--gold)" if p <= 4 else "var(--mauve)" if p <= 6 else "#7fb89a" if p == 7 else "var(--red)" if p >= 18 else ""


def zone_ucl(p):
    return "var(--gold)" if p <= 8 else "var(--mauve)" if p <= 24 else "var(--red)"


def table(data, zone, titre):
    std = [s for s in data.get("standings", []) if s.get("type") == "TOTAL"]
    rows = []
    for s in std:
        rows += s.get("table", [])
    has_form = any(r.get("form") for r in rows)
    head = ("<thead><tr><th>#</th><th>Club</th><th>J</th><th class=\"hide\">G</th><th class=\"hide\">N</th><th class=\"hide\">P</th>"
            "<th class=\"hide\">BP</th><th class=\"hide\">BC</th><th>Diff</th><th>Pts</th>" + ("<th class=\"hidem\">Forme</th>" if has_form else "") + "</tr></thead>")
    body = ""
    for r in rows:
        retenir_logo(r["team"])
    for r in rows:
        p = r["position"]
        z = zone(p)
        gd = r.get("goalDifference", 0)
        f = "".join(FORME.get(x, "") for x in (r.get("form") or "").split(","))
        rm = r["team"].get("id") == RM_ID
        body += (f'<tr{" class=\"rm\"" if rm else ""}{f" data-z style=\"--z:{z}\"" if z else ""}><td>{p}</td><td class="club">{logo(nom(r["team"]))}{E(nom(r["team"]))}</td>'
                 f'<td>{r["playedGames"]}</td><td class="hide">{r["won"]}</td><td class="hide">{r["draw"]}</td><td class="hide">{r["lost"]}</td>'
                 f'<td class="hide">{r["goalsFor"]}</td><td class="hide">{r["goalsAgainst"]}</td><td>{"+" if gd > 0 else ""}{gd}</td><td>{r["points"]}</td>'
                 + (f'<td class="hidem">{forme_html(f)}</td>' if has_form else "") + "</tr>")
    jours = max((r.get("playedGames") or 0) for r in rows) if rows else 0
    cap = titre + (f", après {jours} journée{'s' if jours > 1 else ''}" if jours else "")
    return f"<caption>{E(cap)}</caption>{head}<tbody>{body}</tbody>", rows


def buteurs(data, titre):
    """Classement des buteurs (football-data.org /competitions/{code}/scorers)."""
    lignes = (data or {}).get("scorers") or []
    if not lignes:
        return f'<p class="note">Classement des buteurs de {E(titre)} indisponible pour le moment.</p>'
    tirets = lambda v: "–" if v is None else str(v)
    corps, rang, prec = "", 0, None
    for i, s in enumerate(lignes):
        retenir_logo(s.get("team"))
        if s.get("goals") != prec:
            rang, prec = i + 1, s.get("goals")
        club = nom(s.get("team"))
        rm = (s.get("team") or {}).get("id") == RM_ID
        corps += (f'<tr{" class=\"rm\"" if rm else ""}><td>{rang}</td><td class="pl"><b>{E((s.get("player") or {}).get("name", ""))}</b></td>'
                  f'<td class="club">{logo(club)}<span class="hidem">{E(club)}</span></td><td class="hide">{tirets(s.get("playedMatches"))}</td>'
                  f'<td><b>{tirets(s.get("goals"))}</b></td><td>{tirets(s.get("assists"))}</td><td class="hide">{tirets(s.get("penalties"))}</td></tr>')
    return (f'<div class="scroll"><table class="big scorers"><caption>Meilleurs buteurs, {E(titre)}</caption>'
            '<thead><tr><th>#</th><th>Joueur</th><th>Club</th><th class="hide">MJ</th><th>Buts</th><th>Passes</th><th class="hide">Pen.</th></tr></thead>'
            f'<tbody>{corps}</tbody></table></div>')


def charger_buteurs(code, fixtures, token):
    try:
        return get(f"/competitions/{code}/scorers?limit=10", fixtures, token)
    except Exception as e:  # le reste du site doit se construire même sans buteurs
        print(f"Attention : buteurs {code} indisponibles ({e})")
        return {}


def rendu_classements(liga, ucl, ms):
    t_liga, rl = table(liga, zone_liga, "LaLiga")
    t_ucl, ru = table(ucl, zone_ucl, "Ligue des champions")
    me = next((r for r in rl if r["team"].get("id") == RM_ID), None)
    mu = next((r for r in ru if r["team"].get("id") == RM_ID), None)
    forme = "".join(m["res"] for m in ms if m["s"])[-5:]
    strip = ""
    if me:
        sfx = "er" if me["position"] == 1 else "e"
        strip = (f'<div><small>Real Madrid en LaLiga</small><b>{me["position"]}<sup style="font-size:.5em">{sfx}</sup></b></div>'
                 f'<div><small>Points</small><b>{me["points"]}</b></div>'
                 f'<div><small>Buts marqués / encaissés</small><b>{me["goalsFor"]} / {me["goalsAgainst"]}</b></div>'
                 f'<div><small>Forme, toutes compétitions</small><b>{forme_html(forme)}</b></div>'
                 + (f'<div><small>Ligue des champions</small><b>{mu["position"]}<sup style="font-size:.5em">{"er" if mu["position"] == 1 else "e"}</sup></b></div>' if mu else "<div></div>"))
    mini = "<thead><tr><th>#</th><th>Club</th><th>J</th><th>Diff</th><th>Pts</th></tr></thead><tbody>"
    top = rl[:5]
    if me and me not in top:
        top = rl[:4] + [me]
    for r in top:
        gd = r.get("goalDifference", 0)
        mini += (f'<tr{" class=\"rm\"" if r["team"].get("id") == RM_ID else ""}><td>{r["position"]}</td><td class="club">{logo(nom(r["team"]))}{E(nom(r["team"]))}</td>'
                 f'<td>{r["playedGames"]}</td><td>{"+" if gd > 0 else ""}{gd}</td><td>{r["points"]}</td></tr>')
    return t_liga, t_ucl, strip, mini + "</tbody>"


def main():
    fixtures = None
    if "--fixtures" in sys.argv:
        fixtures = sys.argv[sys.argv.index("--fixtures") + 1]
    token = os.environ.get("FOOTBALL_DATA_TOKEN", "")
    if not fixtures and not token:
        sys.exit("Clé manquante : définir FOOTBALL_DATA_TOKEN")
    ms = charger_matchs(fixtures, token)
    liga = get("/competitions/PD/standings", fixtures, token)
    ucl = get("/competitions/CL/standings", fixtures, token)
    but_liga = charger_buteurs("PD", fixtures, token)
    but_ucl = charger_buteurs("CL", fixtures, token)
    for d in (liga, ucl):  # blasons des clubs, utiles aussi pour la Coupe du Roi
        for st in d.get("standings", []):
            for r in st.get("table", []):
                retenir_logo(r.get("team"))
    lx = lieux()
    fx, nxt, home, hero = rendu_calendrier(ms, lx)
    t_liga, t_ucl, strip, mini = rendu_classements(liga, ucl, ms)
    now = datetime.now(timezone.utc).astimezone(TZ)
    maj = f"Mis à jour le {now.day} {MOIS[now.month-1]} {now.year} à {now.strftime('%H:%M')} (heure du Maroc) · source football-data.org"
    with open(os.path.join(ROOT, "site", "index.html"), encoding="utf-8") as f:
        page = f.read()
    for k, v in {"FX": fx, "NEXT": nxt, "HOME_NEXT": home, "HERO_NEXT": hero, "LIGA": t_liga, "UCL": t_ucl, "BUT_LIGA": buteurs(but_liga, "LaLiga"), "BUT_UCL": buteurs(but_ucl, "Ligue des champions"),
                 "RMSTRIP": strip, "MINI": mini, "MAJ": E(maj), "EMISSIONS": emissions(
                     vide=f' Suivez nos directs sur <a href="{FB_PAGE}" target="_blank" rel="noopener">la page Facebook de la peña</a>.',
                     note=('<p class="note">Parlons Real passe en direct sur '
                           f'<a href="{FB_PAGE}" target="_blank" rel="noopener">la page Facebook de la peña</a>. '
                           'Les épisodes se regardent ici en replay.</p>')),
                 "HISTORIA": emissions("historia.json", "youtube", "Historia que hiciste",
                                       note='<p class="note">Les épisodes se regardent ici, avec le lecteur YouTube.</p>'), "INTERVENANTS": intervenants(), "ACTUALITES": actualites(fixtures), "ANALYSES": analyses(ms), "GALERIE": galerie(), "INTERVENANTS_HISTORIA": intervenants("historia", "Historia que hiciste")}.items():
        page = page.replace("{{" + k + "}}", v)
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    shutil.copytree(os.path.join(ROOT, "site"), OUT)
    with open(os.path.join(OUT, "index.html"), "w", encoding="utf-8") as f:
        f.write(page)
    print(f"OK : {len(ms)} matchs, {maj}")


if __name__ == "__main__":
    main()
