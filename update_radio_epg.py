#!/usr/bin/env python3
"""Rigenera radio-lazio/epg.xml dai palinsesti pubblici.

Fonti:
- Radiosei: https://myradioonline.it/radiosei/palinsesto (7 giorni, orari e conduttori)
- Radio Laziale: https://www.radiolaziale.com/palinsesto (solo il giorno corrente,
  gli stessi 5 appuntamenti vengono ripetuti nei giorni feriali successivi,
  come nel vecchio file; sabato e domenica non sono pubblicati)

Uso: python update_radio_epg.py
Scrive radio-lazio/epg.xml accanto allo script.
"""
import html
import re
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path
from xml.sax.saxutils import escape

HEADERS = {"User-Agent": "Mozilla/5.0 (epg-altervista radio updater)"}
OUT = Path(__file__).resolve().parent / "radio-lazio" / "epg.xml"


def fetch(url):
    req = urllib.request.Request(url, headers=HEADERS)
    return urllib.request.urlopen(req, timeout=30).read().decode("utf-8", errors="ignore")


def fmt(dt):
    return dt.strftime("%Y%m%d%H%M%S +0100")


def normalize_end(start, end):
    """La fonte a volte ancora endDate al primo giorno del palinsesto:
    se la fine non è dopo l'inizio, riusa la sua ora sul giorno giusto."""
    if end > start:
        return end
    candidate = datetime.combine(start.date(), end.time(), tzinfo=start.tzinfo)
    if candidate <= start:
        candidate += timedelta(days=1)
    return candidate


def radiosei():
    data = fetch("https://myradioonline.it/radiosei/palinsesto")
    pat = re.compile(
        r'itemprop="startDate" content="([^"]+)">[^<]*</span>'
        r'<span itemprop="name">([^<]+)</span>'
        r'<meta itemprop="endDate" content="([^"]+)">.*?'
        r'<div class="schedule-program-descr[^>]*" itemprop="description">(.*?)</div>',
        re.S,
    )
    progs = []
    for start_s, name, end_s, desc in pat.findall(data):
        start = datetime.fromisoformat(start_s)
        end = normalize_end(start, datetime.fromisoformat(end_s) + timedelta(seconds=1))
        desc = html.unescape(re.sub(r"<[^>]+>", "", desc)).strip()
        progs.append((start, end, html.unescape(name).strip(), desc))
    progs.sort(key=lambda p: p[0])
    # Il programma in onda adesso è in un blocco LIVE separato e manca
    # dall'elenco normale: se c'è un buco, riempilo con quel titolo.
    live = re.search(r'LIVE - (\d{2}:\d{2}) - </span><span>([^<]+)</span>', data)
    if live:
        for i in range(len(progs) - 1):
            if progs[i][1] <= progs[i + 1][0] and progs[i][1] < progs[i + 1][0]:
                gap_start, gap_end = progs[i][1], progs[i + 1][0]
                hh, mm = map(int, live.group(1).split(":"))
                if gap_start.hour == hh and gap_start.minute == mm:
                    progs.insert(i + 1, (gap_start, gap_end, html.unescape(live.group(2)).strip(), ""))
                    break
    return progs


def radio_laziale():
    data = fetch("https://www.radiolaziale.com/palinsesto")
    # Un blocco per trasmissione: data, fascia oraria, titolo, nomi in <strong>
    block_pat = re.compile(
        r'(\d{2}/\d{2}/\d{4})</a>.*?(?:<i class="fal fa-clock"></i>)\s*(\d{2}:\d{2})\s*-\s*(\d{2}:\d{2})'
        r'.*?<h4 class="podcast-title">\s*<a[^>]*>([^<]+)</a>.*?<h5[^>]*>Trasmissione condotta:</h5>(.*?)'
        r'(?=<div class="podcast-content">|Sostieni la Passione)',
        re.S,
    )
    today = []
    for date_s, sh, eh, title, hosts_html in block_pat.findall(data):
        hosts = ", ".join(
            html.unescape(h).strip()
            for h in re.findall(r"<strong>([^<]+)</strong>", hosts_html)
        )
        today.append((sh, eh, title.strip(), hosts))
    if not today:
        raise SystemExit("Palinsesto Radio Laziale non trovato")
    # Ripeti gli stessi appuntamenti nei giorni feriali dei prossimi 7 giorni.
    start_day = datetime.strptime(today and date_s or "", "%d/%m/%Y").date() if False else date.today()
    # La data è nel primo blocco: ricavala di nuovo
    m = re.search(r"(\d{2}/\d{2}/\d{4})</a>", data)
    if m:
        start_day = datetime.strptime(m.group(1), "%d/%m/%Y").date()
    progs = []
    for offset in range(7):
        d = start_day + timedelta(days=offset)
        if d.weekday() >= 5:  # sabato e domenica: non pubblicati
            continue
        for sh, eh, title, hosts in today:
            s = datetime(d.year, d.month, d.day, int(sh[:2]), int(sh[3:]))
            e = datetime(d.year, d.month, d.day, int(eh[:2]), int(eh[3:]))
            progs.append((s, e, title, hosts))
    return progs


def main():
    rs = radiosei()
    rl = radio_laziale()
    print(f"Radiosei: {len(rs)} programmi, {rs[0][0].date()} -> {rs[-1][0].date()}")
    print(f"Radio Laziale: {len(rl)} programmi, {rl[0][0].date()} -> {rl[-1][0].date()}")
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<tv generator-info-name="Radio Lazio - palinsesti indicativi" generator-info-url="https://www.radiosei.it/palinsesto">',
        '  <channel id="Radiosei.it"><display-name lang="it">Radiosei 98.1 FM</display-name><icon src="https://is1-ssl.mzstatic.com/image/thumb/Purple211/v4/36/20/08/36200868-2df6-7f83-4bef-e047563fe975/AppIcon-0-0-1x_U007epad-0-1-85-220.png/1200x630wa.jpg"/></channel>',
        '  <channel id="RadioLaziale.it"><display-name lang="it">Radio Laziale 88.1 FM</display-name><icon src="https://net-storage.tcccdn.com/storage/lalaziosiamonoi.it/img_notizie/thumb3/52/52af2619fc09678cade82d281c86b864-40902-377o281o1248o1152z0bf2.jpeg"/></channel>',
    ]
    for start, end, name, desc in rs:
        d = "Palinsesto indicativo, non in tempo reale. Gli orari potrebbero cambiare. Fonte: https://myradioonline.it/radiosei/palinsesto"
        if desc:
            d = f"{desc}. {d}"
        lines.append(
            f'  <programme start="{fmt(start)}" stop="{fmt(end)}" channel="Radiosei.it">'
            f"<title lang=\"it\">{escape(name)}</title><desc lang=\"it\">{escape(d)}</desc>"
            f'<category lang="it">Sport</category></programme>'
        )
    for start, end, name, hosts in rl:
        d = (
            f"{hosts}. Palinsesto indicativo, non in tempo reale. "
            "Gli orari potrebbero cambiare. Fonte: https://www.radiolaziale.com/palinsesto"
            if hosts
            else "Palinsesto indicativo, non in tempo reale. Gli orari potrebbero cambiare. Fonte: https://www.radiolaziale.com/palinsesto"
        )
        lines.append(
            f'  <programme start="{fmt(start)}" stop="{fmt(end)}" channel="RadioLaziale.it">'
            f"<title lang=\"it\">{escape(name)}</title><desc lang=\"it\">{escape(d)}</desc>"
            f'<category lang="it">Sport</category></programme>'
        )
    lines.append("</tv>")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Scritto {OUT} ({len(rs) + len(rl)} programmi)")


if __name__ == "__main__":
    main()
