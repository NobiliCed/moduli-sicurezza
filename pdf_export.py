"""Generazione del PDF di una scheda, nello stile del sistema grafico Nobili (Atlante)."""

import os
from datetime import datetime

from fpdf import FPDF, FontFace
from fpdf.enums import XPos, YPos

import etichette as E

CARTELLA_STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
FONT_DIR = os.path.join(CARTELLA_STATIC, "fonts")
LOGO = os.path.join(CARTELLA_STATIC, "logo-dark.png")

INK = (12, 11, 11)
STONE = (78, 75, 74)
ASH = (131, 128, 127)
PEACH = (234, 190, 176)
LINE = (214, 212, 210)
PAPER2 = (242, 241, 239)

F = "Nobili"  # famiglia registrata (Liberation Sans, metrica Helvetica/Arial)


def data_it(valore):
    """'2026-07-23' -> '23/07/2026'; '2026-07-23T09:24:21' -> '23/07/2026 09:24'."""
    if not valore:
        return ""
    testo = str(valore).strip()
    for formato, uscita in (("%Y-%m-%dT%H:%M:%S", "%d/%m/%Y %H:%M"),
                            ("%Y-%m-%d %H:%M", "%d/%m/%Y %H:%M"),
                            ("%Y-%m-%d", "%d/%m/%Y")):
        try:
            return datetime.strptime(testo, formato).strftime(uscita)
        except ValueError:
            continue
    return testo


def _t(valore):
    if valore in (None, "", [], {}):
        return "-"
    return str(valore)


class SchedaPDF(FPDF):
    def __init__(self, codice, titolo, sottotitolo):
        super().__init__(format="A4")
        self.codice = codice
        self.titolo = titolo
        self.sottotitolo = sottotitolo
        self.set_margins(18, 16, 18)
        self.set_auto_page_break(True, margin=20)
        self.add_font(F, "", os.path.join(FONT_DIR, "LiberationSans-Regular.ttf"))
        self.add_font(F, "B", os.path.join(FONT_DIR, "LiberationSans-Bold.ttf"))
        self.set_title(f"{codice} {titolo}")
        self.set_author("Carlo Nobili S.p.A. Rubinetterie")
        self.alias_nb_pages()

    # --- testata e piè di pagina ---------------------------------------
    def header(self):
        y0 = self.t_margin
        if os.path.exists(LOGO):
            self.image(LOGO, x=self.w - self.r_margin - 30, y=y0, w=30)
        self.set_xy(self.l_margin, y0)
        self._etichetta(self.codice)
        self.set_x(self.l_margin)
        self.set_font(F, "B", 16)
        self.set_text_color(*INK)
        self.set_char_spacing(-0.3)
        self.cell(0, 8, self.titolo, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_char_spacing(0)
        self.set_font(F, "", 9)
        self.set_text_color(*STONE)
        self.multi_cell(self.epw - 34, 4.5, self.sottotitolo, align="L", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        y = max(self.get_y(), y0 + 10) + 3
        self.set_draw_color(*INK)
        self.set_line_width(0.3)
        self.line(self.l_margin, y, self.w - self.r_margin, y)
        self.set_y(y + 6)

    def footer(self):
        self.set_y(-13)
        self.set_draw_color(*LINE)
        self.set_line_width(0.2)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(2)
        self.set_font(F, "", 7)
        self.set_text_color(*ASH)
        self.cell(self.epw / 2, 4, "NOBILI · Sistema di gestione integrato UNI EN ISO 14001 e UNI ISO 45001")
        self.cell(self.epw / 2, 4, f"Pagina {self.page_no()} di {{nb}}", align="R")

    # --- elementi ------------------------------------------------------
    def _etichetta(self, testo, colore=ASH):
        self.set_font(F, "B", 7)
        self.set_text_color(*colore)
        self.set_char_spacing(1.1)
        self.cell(0, 4.5, testo.upper(), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_char_spacing(0)

    def sezione(self, titolo):
        if self.get_y() > self.h - 45:
            self.add_page()
        self.ln(3)
        y = self.get_y()
        self.set_fill_color(*PEACH)
        self.rect(self.l_margin, y + 0.6, 1.2, 3.6, style="F")
        self.set_fill_color(255, 255, 255)
        self.set_x(self.l_margin + 3.5)
        self._etichetta(titolo, INK)
        self.set_draw_color(*LINE)
        self.set_line_width(0.2)
        self.line(self.l_margin, self.get_y() + 0.8, self.w - self.r_margin, self.get_y() + 0.8)
        self.ln(2.5)

    def campi(self, coppie):
        """Elenco etichetta/valore su due colonne, con interruzione di pagina corretta."""
        etichetta = FontFace(family=F, emphasis="BOLD", size_pt=7, color=ASH)
        valore = FontFace(family=F, emphasis=None, size_pt=9.5, color=INK)
        self.set_font(F, "", 9.5)
        with self.table(
            col_widths=(52, self.epw - 52),
            borders_layout="NONE",
            first_row_as_headings=False,
            line_height=4.8,
            padding=(1.2, 2, 1.2, 0),
            text_align="LEFT",
            v_align="TOP",
            cell_fill_mode="NONE",
        ) as tabella:
            for nome, testo in coppie:
                riga = tabella.row()
                riga.cell(nome.upper(), style=etichetta)
                riga.cell(_t(testo), style=valore)
        self.ln(1)

    def tabella(self, intestazioni, righe, larghezze, vuoto="Nessuno indicato"):
        if not righe:
            self.set_font(F, "", 9.5)
            self.set_text_color(*ASH)
            self.cell(0, 6, vuoto, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            self.ln(1)
            return
        testa = FontFace(family=F, emphasis="BOLD", size_pt=7, color=ASH, fill_color=PAPER2)
        self.set_font(F, "", 9)
        self.set_text_color(*INK)
        self.set_draw_color(*LINE)
        self.set_line_width(0.2)
        with self.table(
            col_widths=larghezze,
            borders_layout="HORIZONTAL_LINES",
            headings_style=testa,
            line_height=4.8,
            padding=(1.4, 2),
            text_align="LEFT",
            v_align="TOP",
            cell_fill_mode="NONE",
        ) as tabella:
            riga = tabella.row()
            for h in intestazioni:
                riga.cell(h.upper())
            for r in righe:
                riga = tabella.row()
                for valore in r:
                    riga.cell(_t(valore))
        self.ln(2)

    def spunte(self, voci):
        """Elenco di voci Sì/No su due colonne."""
        self.set_font(F, "", 9.5)
        meta = self.epw / 2
        for i, (testo, attivo) in enumerate(voci):
            if i % 2 == 0 and i:
                self.ln(5.6)
            x = self.l_margin + (i % 2) * meta
            y = self.get_y()
            if y > self.h - 25:
                self.add_page()
                y = self.get_y()
            self.set_draw_color(*INK)
            self.set_line_width(0.25)
            if attivo:
                self.set_fill_color(*INK)
                self.rect(x, y + 1.2, 3, 3, style="DF")
            else:
                self.rect(x, y + 1.2, 3, 3, style="D")
            self.set_xy(x + 5, y)
            self.set_text_color(*(INK if attivo else ASH))
            self.cell(meta - 6, 5.4, testo)
        self.ln(8)


def genera_pdf(riga, dati):
    tipo = riga["tipo"]
    codice, titolo = E.TIPI_MODULO.get(tipo, ("", tipo))
    meta = f"Scheda n. {riga['id']} · inviata il {data_it(riga['data_invio'])}"
    if riga.get("compilato_da_nome") or riga.get("compilato_da"):
        meta += f" · compilata da {riga.get('compilato_da_nome') or riga.get('compilato_da')}"
    if riga.get("modificato_il"):
        meta += f" · modificata il {data_it(riga['modificato_il'])} da {riga.get('modificato_da') or '-'}"

    titolo_breve = "Scheda di addestramento" if tipo == "addestramento" else "Rilevazione infortuni e incidenti"
    pdf = SchedaPDF(codice, titolo_breve, meta)
    pdf.add_page()

    if tipo == "addestramento":
        _addestramento(pdf, dati)
    else:
        _infortuni(pdf, dati)
    return bytes(pdf.output())


def _addestramento(pdf, d):
    pdf.sezione("Dati generali")
    pdf.campi([
        ("Data compilazione", data_it(d.get("data_compilazione"))),
        ("Reparto", d.get("reparto")),
        ("Mansione", d.get("mansione")),
    ])

    pdf.sezione("Lavoratori in addestramento")
    pdf.tabella(
        ["Lavoratore", "Data assunzione", "Note", "Conferma ricezione"],
        [[l.get("nome"), data_it(l.get("data_assunzione")), l.get("note"), E.si_no(bool(l.get("conferma")))]
         for l in d.get("lavoratori", [])],
        (50, 30, pdf.epw - 115, 35),
    )

    ruolo = E.traduci(d.get("addestratore_ruolo"), E.RUOLI_ADDESTRATORE)
    if d.get("addestratore_ruolo") == "altro" and d.get("addestratore_ruolo_altro"):
        ruolo = d.get("addestratore_ruolo_altro")
    pdf.sezione("Specifiche dell'addestramento")
    pdf.campi([
        ("Motivazione", E.traduci(d.get("motivazione", []), E.MOTIVAZIONI)),
        ("Affiancamento a", d.get("addestratore_nome")),
        ("Ruolo addestratore", ruolo),
        ("Addestramento su", E.traduci(d.get("tipo_oggetto", []), E.TIPI_OGGETTO)),
        ("Descrizione", d.get("descrizione_oggetto")),
        ("A partire dal", data_it(d.get("data_inizio"))),
        ("Totale ore", d.get("ore_totali")),
        ("Note", d.get("note_addestramento")),
    ])

    pdf.sezione("Fasi di lavoro e attività illustrate")
    fasi = d.get("fasi_illustrate", {})
    pdf.spunte([(breve, bool(fasi.get(chiave))) for chiave, breve, _, _ in E.FASI])

    pdf.sezione("Esito dell'addestramento")
    pdf.campi([
        ("Esito", E.traduci(d.get("esito"), E.ESITI)),
        ("Prescrizioni", d.get("prescrizioni")),
        ("Conferma addestratore", "Confermato (art. 37 c. 5 D.Lgs. 81/08)" if d.get("conferma_addestratore") else "No"),
    ])


def _infortuni(pdf, d):
    pdf.sezione("Tipologia evento")
    pdf.campi([
        ("Data", data_it(d.get("data"))),
        ("Tipo di evento", ", ".join(E.tipi_evento(d))),
        ("Tipologia incidente", d.get("tipologia_incidente")),
        ("Matrice ambientale", E.traduci(d.get("matrice_ambientale", []), E.MATRICI)),
    ])

    accaduto = data_it(d.get("data_accaduto")) or ""
    if d.get("ora_accaduto"):
        accaduto = f"{accaduto} ore {d['ora_accaduto']}".strip()
    if not accaduto:
        accaduto = d.get("data_ora_accaduto")
    pdf.sezione("Dati dell'accaduto")
    pdf.campi([
        ("Nominativo coinvolto", d.get("nominativo_coinvolto")),
        ("Mansione/Reparto", d.get("mansione_reparto")),
        ("Data e ora", accaduto),
        ("Luogo", d.get("luogo")),
        ("Lavorazione svolta", d.get("tipo_lavorazione")),
        ("Lavoro abituale", E.si_no(d.get("lavoro_abituale"))),
        ("Descrizione", d.get("descrizione_accaduto")),
        ("Lesioni", d.get("lesioni")),
        ("Giorni infortunio/malattia", d.get("giorni_infortunio")),
        ("Ha abbandonato il posto", E.si_no(d.get("abbandonato_posto"))),
        ("Inviato al pronto soccorso", E.si_no(d.get("pronto_soccorso"))),
        ("Medicato in azienda", E.si_no(d.get("medicato_azienda"))),
        ("DPI correttamente indossati", E.si_no(d.get("dpi_indossati"))),
        ("Quali DPI", d.get("dpi_quali")),
    ])

    pdf.sezione("Personale coinvolto")
    pdf.tabella(
        ["Nominativo", "Reparto", "Mansione", "Ruolo nell'accaduto"],
        [[p.get("nominativo"), p.get("reparto"), p.get("mansione"), p.get("ruolo")]
         for p in d.get("personale_coinvolto", [])],
        (45, 35, 40, pdf.epw - 120),
    )

    pdf.sezione("Azioni correttive")
    pdf.tabella(
        ["Descrizione", "Tempi di attuazione", "Responsabile"],
        [[a.get("descrizione"), a.get("tempi"), a.get("responsabile")]
         for a in d.get("azioni_correttive", [])],
        (pdf.epw - 85, 40, 45),
        vuoto="Nessuna indicata",
    )

    pdf.sezione("Note e riferimenti aziendali")
    pdf.campi([
        ("Note", d.get("note")),
        ("Datore di lavoro", d.get("datore_lavoro")),
        ("Resp. Personale", d.get("resp_personale")),
        ("Dirigente", d.get("dirigente")),
        ("RSPP", d.get("rspp")),
        ("RLS", ", ".join(r for r in d.get("rls", []) if r)),
        ("Condivisione", "Scheda condivisa con i riferimenti indicati" if d.get("conferma_condivisione") else "No"),
    ])
