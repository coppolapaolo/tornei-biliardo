"""La calibrazione dell'ELO gira sul database vero e i suoi numeri decidono."""

from __future__ import annotations

import hashlib
import json
import sqlite3

import pytest

from models.rating import rack_engine
from scripts import calibrazione_elo as script

pytestmark = pytest.mark.unit

SCHEMA = """
CREATE TABLE gara (
    id INTEGER PRIMARY KEY, is_prova, has_handicap, attende_garanzia, handicap_type,
    garanzia_fino_al);
CREATE TABLE gara_contesa (gara_id);
CREATE TABLE giudizio_gara (gara_id, user_id, non_giocata);
CREATE TABLE categoria (id INTEGER PRIMARY KEY, name TEXT);
CREATE TABLE inscription (id INTEGER PRIMARY KEY, user_id, categoria_id);
CREATE TABLE player_rating (user_id, rating_system, rating_value);
CREATE TABLE match (
    id INTEGER PRIMARY KEY, gara_id, player1_id, player2_id, player1_score,
    player2_score, player1_handicap, player2_handicap, is_race_to, is_trio,
    is_multi_set, winner_id, has_handicap, status, categories_snapshot, ended_at);
CREATE TABLE rack (id INTEGER PRIMARY KEY, match_id, is_deleted);
CREATE TABLE individual_match (
    id INTEGER PRIMARY KEY, player1_id, player2_id, player1_score,
    player2_score, is_race_to, is_multi_set);
CREATE TABLE match_rating_history (
    id INTEGER PRIMARY KEY, match_id, individual_match_id, user_id,
    rating_system, old_rating, new_rating, delta, robustness_increment);
INSERT INTO gara VALUES (1, 0, 1, 0, 'al_tavolo', NULL),
    (2, 0, 1, 0, 'triangoli', NULL);
INSERT INTO categoria VALUES (1, 'A'), (2, 'C');
"""


class Circolo:
    """Un database con quel che serve, riempito una partita alla volta."""

    def __init__(self, percorso):
        self.percorso = percorso
        self.db = sqlite3.connect(percorso)
        self.db.executescript(SCHEMA)
        self.elo = {}
        self.giocati = {}

    def partita(
        self,
        uno,
        due,
        punti,
        *,
        in_elo=True,
        vantaggi=(0, 0),
        categorie=None,
        a_tavolino=False,
    ):
        vinti = (punti[0] - vantaggi[0], punti[1] - vantaggi[1])
        riga = self.db.execute(
            "INSERT INTO match (gara_id, player1_id, player2_id, player1_score,"
            " player2_score, player1_handicap, player2_handicap, is_race_to, is_trio,"
            " status, categories_snapshot, winner_id)"
            " VALUES (1,?,?,?,?,?,?,0,0,'completed',?,?)",
            (uno, due, *punti, *vantaggi, categorie and json.dumps(categorie), uno),
        ).lastrowid
        if not a_tavolino:
            self.db.execute("INSERT INTO rack VALUES (NULL, ?, 0)", (riga,))
        if in_elo:
            elo = [self.elo.get(u, rack_engine.PARTENZA) for u in (uno, due)]
            giocati = [self.giocati.get(u, 0) for u in (uno, due)]
            delta = rack_engine.variazione(*elo, *vinti, *giocati)
            for u, prima, d in ((uno, elo[0], delta), (due, elo[1], -delta)):
                self.db.execute(
                    "INSERT INTO match_rating_history VALUES"
                    " (NULL,?,NULL,?,'ELO',?,?,?,?)",
                    (riga, u, prima, prima + d, d, sum(vinti)),
                )
                self.elo[u] = prima + d
                self.giocati[u] = self.giocati.get(u, 0) + sum(vinti)
        self.db.commit()
        return riga

    def leggi(self):
        db = script.fotografia(self.percorso)
        try:
            return script.leggi_partite(db, "ELO")
        finally:
            db.close()


@pytest.fixture
def circolo(tmp_path):
    c = Circolo(tmp_path / "app.db")
    yield c
    c.db.close()


def test_la_previsione_usa_l_elo_di_prima_della_partita(circolo):
    circolo.partita(1, 2, (5, 0))
    dopo_la_prima = circolo.elo[1] - circolo.elo[2]
    circolo.partita(2, 1, (3, 2))

    (prima, seconda), scartate = circolo.leggi()

    assert scartate == 0
    assert (prima.differenza, prima.esperienza) == (0, 0)
    assert seconda.differenza == pytest.approx(dopo_la_prima)
    # Vista da chi aveva l'ELO più alto, comunque sia scritta la partita.
    assert (seconda.forte, seconda.vinti, seconda.persi) == (1, 2, 3)
    assert (seconda.esperienza, seconda.esatti) == (5, True)


def test_il_vantaggio_non_e_un_triangolo_vinto(circolo):
    circolo.partita(1, 2, (3, 4), vantaggi=(0, 2))

    (partita,), _ = circolo.leggi()

    assert sorted((partita.vinti, partita.persi)) == [2, 3]


def test_un_punteggio_che_non_torna_con_l_elo_resta_fuori(circolo):
    riga = circolo.partita(1, 2, (5, 0))
    circolo.db.execute("UPDATE match SET player1_score = 1 WHERE id = ?", (riga,))
    circolo.db.commit()

    assert circolo.leggi() == ([], 1)


def test_contano_anche_i_triangoli_visti_dall_elo(circolo):
    """A pari ELO un 3-3 e un 1-1 non muovono niente: il delta non basta."""
    riga = circolo.partita(1, 2, (3, 3))
    circolo.db.execute(
        "UPDATE match SET player1_score = 1, player2_score = 1 WHERE id = ?", (riga,)
    )
    circolo.db.commit()

    assert circolo.leggi() == ([], 1)


@pytest.mark.parametrize(
    "cambio",
    ["UPDATE match SET is_multi_set = 1", "UPDATE gara SET attende_garanzia = 1"],
)
def test_le_partite_senza_un_elo_di_prima_o_a_set_restano_fuori(circolo, cambio):
    circolo.partita(1, 2, (5, 0))
    circolo.db.execute(cambio)
    circolo.db.commit()

    assert circolo.leggi() == ([], 1)


def test_un_trio_collega_i_suoi_giocatori(circolo, capsys):
    circolo.partita(1, 2, (3, 2))
    circolo.partita(4, 5, (3, 2))
    for u in (2, 3, 4):
        circolo.db.execute(
            "INSERT INTO match_rating_history VALUES"
            " (NULL,99,NULL,?,'ELO',1200,1200,0,4)",
            (u,),
        )
    circolo.db.commit()

    script.stampa_gruppi(circolo.db, "ELO")

    assert "[5]" in capsys.readouterr().out


@pytest.mark.parametrize("vera", [0.5, 1.0, 2.0])
def test_la_pendenza_ritrova_quanto_sono_grandi_le_differenze(vera):
    partite = []
    for differenza in (40, 80, 160):
        quota = rack_engine.probabilita_rack(vera * differenza, 0)
        vinti = round(1_000_000 * quota)
        partite.append(
            script.Partita(1, 2, differenza, vinti, 1_000_000 - vinti, 0, True)
        )

    assert script.pendenza(partite) == pytest.approx(vera, abs=0.001)


def test_le_categorie_che_l_elo_non_collega_si_vedono(circolo, capsys):
    for u, categoria in ((1, 1), (2, 1), (3, 2), (4, 2)):
        circolo.db.execute("INSERT INTO inscription VALUES (NULL,?,?)", (u, categoria))
    circolo.partita(1, 2, (3, 2), categorie={"1": 1, "2": 1})
    circolo.partita(3, 4, (3, 2), categorie={"3": 2, "4": 2})
    circolo.partita(3, 1, (1, 4), in_elo=False, categorie={"1": 1, "3": 2})
    circolo.partita(
        3, 1, (5, 0), in_elo=False, categorie={"1": 1, "3": 2}, a_tavolino=True
    )
    for u, valore in circolo.elo.items():
        circolo.db.execute("INSERT INTO player_rating VALUES (?,'ELO',?)", (u, valore))
    circolo.db.commit()
    prima = hashlib.sha256(circolo.percorso.read_bytes()).hexdigest()

    assert script.main(["--database", str(circolo.percorso)]) == 0

    stampato = capsys.readouterr().out
    assert "Gruppi collegati (giocatori): [2, 2]" in stampato
    assert "A-C al tavolo   1 partite" in stampato and "vinti 80%" in stampato
    assert hashlib.sha256(circolo.percorso.read_bytes()).hexdigest() == prima


def test_la_connessione_e_in_sola_lettura(circolo):
    db = script.apri(circolo.percorso)
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        db.execute("DELETE FROM match")
    db.close()


def test_senza_database_lo_dice(tmp_path, capsys):
    assert script.main(["--database", str(tmp_path / "manca.db")]) == 1
    assert "Nessun database" in capsys.readouterr().err
    assert not (tmp_path / "manca.db").exists()


def _due_categorie(circolo):
    for u, categoria in ((1, 1), (2, 2)):
        circolo.db.execute("INSERT INTO inscription VALUES (NULL,?,?)", (u, categoria))
        circolo.db.execute("INSERT INTO player_rating VALUES (?,'ELO',1200)", (u,))


def test_gli_aiuti_diversi_non_si_mescolano(circolo, capsys):
    _due_categorie(circolo)
    con_categorie = {"in_elo": False, "categorie": {"1": 1, "2": 2}}
    for punti, vantaggi in (((16, 16), (0, 8)), ((8, 4), (0, 0))):
        # La seconda non ha vantaggio: forse è nata prima del cambio di tipo.
        in_triangoli = circolo.partita(1, 2, punti, vantaggi=vantaggi, **con_categorie)
        circolo.db.execute("UPDATE match SET gara_id = 2 WHERE id = ?", (in_triangoli,))
    circolo.partita(1, 2, (12, 12), **con_categorie)
    alla_pari = circolo.partita(1, 2, (20, 5), in_elo=False)
    circolo.db.execute("UPDATE match SET has_handicap = 0 WHERE id = ?", (alla_pari,))
    # Con l'handicap e senza categoria non si indovina: resta fuori.
    circolo.partita(1, 2, (30, 0), in_elo=False)
    circolo.db.commit()

    script.main(["--database", str(circolo.percorso)])

    righe = [r for r in capsys.readouterr().out.splitlines() if r.startswith("  A-C")]
    al_tavolo, pari, triangoli = righe
    assert "al tavolo   1 partite   24 tr." in al_tavolo
    # Senza categorie sulla partita vale l'ultima del giocatore.
    assert "alla pari   1 partite" in pari and "divario +200" in pari
    # 16 a 8 senza il vantaggio: due a uno, cioè cento punti.
    assert "triangoli   1 partite   24 tr." in triangoli
    assert "divario +100" in triangoli


def test_il_vantaggio_scritto_vale_piu_del_tipo_di_oggi(circolo):
    """La gara è tornata «al tavolo», la partita resta quella che era."""
    circolo.partita(1, 2, (3, 4), vantaggi=(0, 2), in_elo=False)

    (partita,) = script.partite_giocate(script.fotografia(circolo.percorso))

    assert script.come_si_e_giocata(partita) == "triangoli"


@pytest.mark.parametrize(
    "fino_al, contesa, non_giocata_da, quante",
    [
        ("2020-01-01 00:00:00", False, None, 1),
        ("2020-01-01 00:00:00", False, 9, 1),
        ("2020-01-01 00:00:00", False, 2, 0),
        ("2020-01-01 00:00:00", True, None, 0),
        ("2999-01-01 00:00:00", False, None, 0),
        (None, False, None, 0),
    ],
)
def test_le_gare_senza_garanzia_seguono_le_regole_dell_elo(
    circolo, fino_al, contesa, non_giocata_da, quante
):
    circolo.partita(1, 2, (3, 2), in_elo=False)
    circolo.db.execute(
        "UPDATE gara SET attende_garanzia = 1, garanzia_fino_al = ?", (fino_al,)
    )
    if contesa:
        circolo.db.execute("INSERT INTO gara_contesa VALUES (1)")
    circolo.db.execute("INSERT INTO giudizio_gara VALUES (1, ?, 1)", (non_giocata_da,))
    circolo.db.commit()

    partite = script.partite_giocate(script.fotografia(circolo.percorso))

    assert len(list(partite)) == quante


def test_con_pochi_triangoli_il_divario_non_si_dice():
    def una(vinti, persi):
        return [script.Partita(1, 2, 0, vinti, persi, 0, True)]

    assert script._descrivi_divario(una(8, 4)) == "pochi"
    assert script._descrivi_divario(una(40, 0)) == "pochi"


def test_contro_chi_e_stato_fatto_l_elo(circolo):
    circolo.partita(1, 2, (3, 2))
    circolo.partita(1, 3, (6, 4))
    circolo.partita(1, 9, (3, 2))

    conti = script.avversari_per_categoria(circolo.db, "ELO", {1: "A", 2: "A", 3: "C"})

    assert conti == {1: (5, 10, 5), 2: (5, 0, 0), 3: (0, 10, 0)}
