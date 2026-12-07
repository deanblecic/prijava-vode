"""Mjesečni izvještaj zgrade u PDF-u: tablica potrošnje i fotografija vodomjera uz svako očitanje.

PDF je odabran jer slike stoje točno uz podatke na koje se odnose, a datoteka se jednako
otvara i ispisuje na svakom računalu i mobitelu. Fotografije se umanjuju prije ugradnje,
da izvještaj zgrade s pedesetak stanova ostane nekoliko MB, a ne stotinjak.
"""
from decimal import Decimal
from pathlib import Path

from django.utils import timezone
from fpdf import FPDF
from PIL import Image, ImageOps

from .models import Ocitanje

FONTOVI = Path(__file__).resolve().parent / "fonts"
NAJVECA_STRANICA_SLIKE = 1200  # px; dovoljno za čitanje brojeva s vodomjera i na ispisu
KVALITETA_JPEG = 80

STUPCI = [
    ("Stan", 14, "L"),
    ("Ime i prezime", 48, "L"),
    ("Datum", 22, "L"),
    ("Prethodno (m³)", 28, "R"),
    ("Novo (m³)", 26, "R"),
    ("Razlika (m³)", 26, "R"),
    ("Status", 26, "L"),
]


class Dokument(FPDF):
    def __init__(self, naslov):
        super().__init__(orientation="P", unit="mm", format="A4")
        self.naslov_dokumenta = naslov
        self.add_font("DejaVu", "", str(FONTOVI / "DejaVuSans.ttf"))
        self.add_font("DejaVu", "B", str(FONTOVI / "DejaVuSans-Bold.ttf"))
        self.set_margins(10, 12, 10)
        self.set_auto_page_break(True, margin=15)
        self.set_title(naslov)
        self.set_creator("Prijava vode")

    def footer(self):
        self.set_y(-11)
        self.set_font("DejaVu", "", 7.5)
        self.set_text_color(120)
        self.cell(0, 5, self.naslov_dokumenta, align="L")
        self.set_x(self.l_margin)
        self.cell(0, 5, f"Stranica {self.page_no()}/{{nb}}", align="R")
        self.set_text_color(0)


def skrati(pdf, tekst, sirina):
    """Tekst koji ne stane u ćeliju skraćuje se s trotočkom."""
    tekst = str(tekst)
    if pdf.get_string_width(tekst) <= sirina:
        return tekst
    while tekst and pdf.get_string_width(tekst + "…") > sirina:
        tekst = tekst[:-1]
    return tekst + "…"


def broj(vrijednost):
    return f"{vrijednost:.3f}".replace(".", ",")


def opis_statusa(o):
    dijelovi = [o.get_status_display()]
    if o.zakasnjelo:
        dijelovi.append("zakašnjelo")
    return ", ".join(dijelovi)


def ucitaj_sliku(ocitanje):
    """Umanjena i pravilno okrenuta fotografija, ili None ako je nema ili se ne može otvoriti."""
    if not ocitanje.fotografija:
        return None
    try:
        with ocitanje.fotografija.open("rb") as f:
            slika = ImageOps.exif_transpose(Image.open(f))
            slika.thumbnail((NAJVECA_STRANICA_SLIKE, NAJVECA_STRANICA_SLIKE))
            return slika.convert("RGB")
    except (OSError, ValueError):
        return None


def tablica(pdf, redovi):
    visina = 6.5
    pdf.set_font("DejaVu", "B", 8.5)
    pdf.set_fill_color(230, 238, 246)
    for naziv, sirina, poravnanje in STUPCI:
        pdf.cell(sirina, visina, naziv, border=1, align=poravnanje, fill=True)
    pdf.ln(visina)
    pdf.set_font("DejaVu", "", 8.5)
    for r in redovi:
        o = r["ocitanje"]
        if o:
            vrijednosti = [
                r["stan"].broj_stana, r["vlasnici"] or "–",
                f"{timezone.localtime(o.datum_ocitanja):%d.%m.%Y.}",
                broj(o.prethodno_stanje), broj(o.novo_stanje), broj(o.razlika), opis_statusa(o),
            ]
        else:
            vrijednosti = [r["stan"].broj_stana, r["vlasnici"] or "–", "", "", "", "", "Nije predano"]
        if pdf.will_page_break(visina):
            pdf.add_page()
        for (_, sirina, poravnanje), vrijednost in zip(STUPCI, vrijednosti):
            pdf.cell(sirina, visina, skrati(pdf, vrijednost, sirina - 2), border=1, align=poravnanje)
        pdf.ln(visina)


def kartica(pdf, x, y, sirina, visina, r):
    """Jedno očitanje: stan, vlasnik i stanja iznad fotografije vodomjera."""
    o = r["ocitanje"]
    pdf.set_draw_color(190)
    pdf.rect(x, y, sirina, visina)
    pdf.set_xy(x + 2, y + 2)
    pdf.set_font("DejaVu", "B", 10)
    pdf.cell(sirina - 4, 5.5, skrati(pdf, f"Stan {r['stan'].broj_stana} – {r['vlasnici'] or '–'}", sirina - 4))
    pdf.set_font("DejaVu", "", 8.5)
    retci = [
        f"Očitano {timezone.localtime(o.datum_ocitanja):%d.%m.%Y. u %H:%M} · {opis_statusa(o)}",
        f"Prethodno {broj(o.prethodno_stanje)} · novo {broj(o.novo_stanje)} · razlika {broj(o.razlika)} m³",
    ]
    if o.rucno_ispravljeno:
        procitano = f"aplikacija je pročitala {broj(o.ocr_vrijednost)}" if o.ocr_vrijednost is not None \
            else "broj nije pročitan s fotografije"
        retci.append(f"Upisano ručno ({procitano})")
    if o.napomena:
        retci.append(f"Napomena: {o.napomena}")
    vrh = y + 8
    for redak in retci:
        pdf.set_xy(x + 2, vrh)
        pdf.cell(sirina - 4, 4.5, skrati(pdf, redak, sirina - 4))
        vrh += 4.5
    vrh_slike = vrh + 1.5
    prostor = (x + 2, vrh_slike, sirina - 4, y + visina - 2 - vrh_slike)
    slika = ucitaj_sliku(o)
    if slika is None:
        pdf.set_text_color(130)
        pdf.set_xy(prostor[0], prostor[1] + prostor[3] / 2 - 3)
        pdf.cell(prostor[2], 6, "Fotografija nije dostupna" if o.fotografija else "Bez fotografije", align="C")
        pdf.set_text_color(0)
    else:
        pdf.image(slika, *prostor, keep_aspect_ratio=True)


def napravi_pdf(zgrada, mjesec, redovi):
    """PDF kao bytes: naslovna tablica za cijelu zgradu, zatim četiri očitanja s fotografijom po stranici."""
    naslov = f"Očitanja vode {mjesec:%m/%Y} – {zgrada.ulica} {zgrada.kucni_broj}, {zgrada.grad}"
    pdf = Dokument(naslov)
    pdf.add_page()

    pdf.set_font("DejaVu", "B", 15)
    pdf.cell(0, 8, f"Mjesečni izvještaj o potrošnji vode – {mjesec:%m/%Y}", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("DejaVu", "", 10)
    pdf.cell(0, 5.5, f"{zgrada.adresa} ({zgrada.oznaka})", new_x="LMARGIN", new_y="NEXT")

    predana = [r["ocitanje"] for r in redovi if r["ocitanje"]]
    ukupno = sum((o.razlika for o in predana if o.status != Ocitanje.Status.ODBIJENO), Decimal(0))
    pdf.set_text_color(90)
    pdf.cell(
        0, 5.5,
        f"Predalo {len(predana)} od {len(redovi)} stanova · ukupna potrošnja {broj(ukupno)} m³ "
        f"(bez odbijenih) · izrađeno {timezone.localtime():%d.%m.%Y. u %H:%M}",
        new_x="LMARGIN", new_y="NEXT",
    )
    pdf.set_text_color(0)
    pdf.ln(3)
    tablica(pdf, redovi)
    pdf.set_font("DejaVu", "B", 8.5)
    sirina_prije = sum(s for _, s, _ in STUPCI[:5])
    pdf.cell(sirina_prije, 6.5, "Ukupno", border=1)
    pdf.cell(STUPCI[5][1], 6.5, broj(ukupno), border=1, align="R")
    pdf.cell(STUPCI[6][1], 6.5, "", border=1)

    s_ocitanjem = [r for r in redovi if r["ocitanje"]]
    if s_ocitanjem:
        sirina, visina, razmak = 92.5, 128, 5
        for i, r in enumerate(s_ocitanjem):
            if i % 4 == 0:
                pdf.add_page()
                pdf.set_font("DejaVu", "B", 11)
                pdf.cell(0, 6, f"Fotografije vodomjera – {mjesec:%m/%Y}", new_x="LMARGIN", new_y="NEXT")
            stupac, red = i % 2, (i % 4) // 2
            kartica(pdf, 10 + stupac * (sirina + razmak), 20 + red * (visina + razmak), sirina, visina, r)
    return bytes(pdf.output())
