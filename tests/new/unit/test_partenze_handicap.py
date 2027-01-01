"""La stima delle partenze ritrova il divario con cui le partite sono nate."""

from __future__ import annotations

import random

import pytest

from models.rating import rack_engine
from scripts import partenze_handicap as script
from tests.new.unit.test_calibrazione_elo import Circolo

pytestmark = pytest.mark.unit

ALLA_PARI, AL_TAVOLO, TRIANGOLI = "alla pari", "al tavolo", "triangoli"


@pytest.fixture
def circolo(tmp_path):
    c = Circolo(tmp_path / "app.db")
    c.db.execute("DELETE FROM categoria")
    for n, nome in enumerate("ABC", 1):
        c.db.execute("INSERT INTO categoria VALUES (?,?)", (n, nome))
    yield c
    c.db.close()


def _riempi(circolo, sopra_c, wild, modi=(ALLA_PARI, AL_TAVOLO, TRIANGOLI)):
    """Sei giocatori per categoria, che valgono tutti la loro categoria."""
    caso = random.Random(3)
    giocatori = {n * 10 + k: nome for n, nome in enumerate("ABC") for k in range(6)}
    for u, nome in giocatori.items():
        circolo.db.execute(
            "INSERT INTO inscription VALUES (NULL,?,?)", (u, "ABC".index(nome) + 1)
        )
    for _ in range(900):
        uno, due = caso.sample(sorted(giocatori), 2)
        c1, c2 = giocatori[uno], giocatori[due]
        modo = caso.choice(modi) if c1 != c2 else ALLA_PARI
        differenza = sopra_c[c1] - sopra_c[c2]
        if modo == AL_TAVOLO:
            differenza -= wild * ("ABC".index(c2) - "ABC".index(c1))
        q = rack_engine.probabilita_rack(differenza, 0)
        vinti = sum(caso.random() < q for _ in range(5))
        riga = circolo.partita(uno, due, (vinti, 5 - vinti), in_elo=modo == ALLA_PARI)
        if modo == TRIANGOLI:
            circolo.db.execute(
                "UPDATE match SET gara_id = 2, player1_handicap = 1,"
                " player1_score = player1_score + 1 WHERE id = ?",
                (riga,),
            )
    circolo.db.commit()


def _stima(circolo, modello, una_sola=False):
    db = script.fotografia(circolo.percorso)
    try:
        giocate, categoria = script.leggi(db, ["A", "B", "C"])
    finally:
        db.close()

    def misura(punti):
        return script.scarto(
            giocate, script.differenze(modello, punti, giocate, categoria, una_sola)
        )

    return script.stima(misura, {nome: 0.0 for nome in modello.nomi})


def test_ritrova_le_partenze_e_la_wild_ball(circolo):
    _riempi(circolo, {"A": 260, "B": 90, "C": 0}, wild=80)

    punti, _ = _stima(circolo, script.per_categoria(["A", "B", "C"], "C"))

    assert punti["A"] == pytest.approx(260, abs=50)
    assert punti["B"] == pytest.approx(90, abs=50)
    assert punti["wild"] == pytest.approx(80, abs=40)


def test_con_categorie_equidistanti_basta_un_numero(circolo):
    _riempi(circolo, {"A": 240, "B": 120, "C": 0}, wild=80)

    uno, scarto_uno = _stima(circolo, script.per_livello(["A", "B", "C"], "C"))
    _, scarto_tre = _stima(circolo, script.per_categoria(["A", "B", "C"], "C"))

    assert uno["livello"] == pytest.approx(120, abs=30)
    assert scarto_uno - scarto_tre < script.SOGLIA


def test_la_wild_ball_non_insegna_niente_alle_forze(circolo):
    _riempi(circolo, {"A": 200, "B": 100, "C": 0}, wild=100, modi=(AL_TAVOLO,))
    db = script.fotografia(circolo.percorso)
    giocate, categoria = script.leggi(db, ["A", "B", "C"])
    db.close()
    al_tavolo = [g for g in giocate if g.modo == AL_TAVOLO]
    modello = script.per_livello(["A", "B", "C"], "C")

    previste = script.differenze(
        modello, {"livello": 100.0, "wild": 0.0}, al_tavolo, categoria, False
    )

    assert al_tavolo
    assert set(previste) <= {-200, -100, 100, 200}


def test_stampa_i_due_modelli_senza_scrivere(circolo, capsys):
    _riempi(circolo, {"A": 200, "B": 100, "C": 0}, wild=100)

    assert script.main(["--database", str(circolo.percorso)]) == 0

    testo = capsys.readouterr().out
    assert testo.count("un numero per livello: scarto") == 2
    assert testo.count("un valore per categoria: scarto") == 2
    assert "tutti partono uguali" in testo


def test_senza_partite_fra_categorie_lo_dice(circolo, capsys):
    assert script.main(["--database", str(circolo.percorso)]) == 0
    assert "niente da stimare" in capsys.readouterr().out
