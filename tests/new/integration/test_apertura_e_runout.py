"""Acchito, chi apre e runout, dal servizio alla route (ADR-056).

Tre cose si difendono qui, e sono tre difetti diversi:

1. **Chi ha aperto si scrive sul triangolo, non si ricalcola.** Se domani il
   direttore cambia la regola di apertura della gara, i triangoli già giocati
   devono continuare a dire chi li ha aperti — altrimenti cambierebbe anche
   quali sono stati break and run, cioè un numero nel profilo dei giocatori.
2. **L'acchito sono due domande.** Chi vince può mandare al tavolo
   l'avversario: se il codice deducesse il secondo dal primo, quella scelta
   non esisterebbe.
3. **Il runout è un interruttore, e la sigla la deduce il server.** Nessun
   secondo flag da tenere allineato a mano.
"""

from __future__ import annotations

import uuid
from datetime import date, timedelta

import pytest

from models import Gara, Match, User
from models.base import db, utc_now
from models.campionato.models import Campionato
from models.exceptions import ConflictError, ValidationError
from models.individual_match.match_models import IndividualMatch, IndividualRack
from models.individual_match.individual_rack_service import IndividualRackService
from models.live_event import EventScope, events_since
from models.match.break_rules import BreakRule, StartRule
from models.match.models import Rack
from models.match.scoring_service import ScoringService
from models.status_enum import Discipline, MatchStatus
from models.user.role_enum import UserRole


def _giocatori(db_session, quanti=2):
    batch = str(uuid.uuid4())[:8]
    utenti = []
    for i in range(quanti):
        u = User(
            username=f"ro{i}_{batch}",
            email=f"ro{i}_{batch}@test.com",
            role=UserRole.PLAYER.value,
        )
        u.set_password("test123")
        utenti.append(u)
    db_session.add_all(utenti)
    db_session.commit()
    return utenti


def _match_di_gara(db_session, giocatori, *, break_rule=None, start_rule=None):
    """Un match dentro una gara, con le due regole dove le vuole l'ADR."""
    # Il campionato comincia dal primo giocatore, dichiarato: dal 2026-09-24
    # il default è l'acchito, e questi test lo chiedono solo dove serve.
    campionato = Campionato(
        name=f"C{uuid.uuid4().hex[:6]}",
        default_start_rule=StartRule.FIRST_PLAYER.value,
    )
    db_session.add(campionato)
    db_session.flush()

    gara = Gara(
        campionato_id=campionato.id,
        number=1,
        date=date.today() + timedelta(days=1),
        discipline=Discipline.NINE_BALL.value,
        distance=5,
        is_race_to=True,
        break_rule=break_rule.value if break_rule else None,
        start_rule=start_rule.value if start_rule else None,
    )
    db_session.add(gara)
    db_session.flush()

    match = Match(
        gara_id=gara.id,
        round_number=1,
        player1_id=giocatori[0].id,
        player2_id=giocatori[1].id,
        status=MatchStatus.PLAYING.value,
        table_assignment="1",
        match_distance=5,
        is_race_to=True,
    )
    db_session.add(match)
    db_session.commit()
    return campionato, gara, match


class TestChiHaApertoSiScriveSulTriangolo:
    def test_a_turno_alterna_i_triangoli(self, db_session):
        gioc = _giocatori(db_session)
        _, _, match = _match_di_gara(db_session, gioc, break_rule=BreakRule.ALTERNATE)

        for _ in range(4):
            ScoringService.add_rack_for_player(
                match_id=match.id, user_id=gioc[0].id, winner_id=gioc[0].id
            )
        db_session.commit()

        aperture = [
            r.break_player_id
            for r in Rack.query.filter_by(match_id=match.id)
            .order_by(Rack.rack_number)
            .all()
        ]
        assert aperture == [gioc[0].id, gioc[1].id, gioc[0].id, gioc[1].id]

    def test_spacca_chi_ha_vinto_segue_i_risultati(self, db_session):
        gioc = _giocatori(db_session)
        _, _, match = _match_di_gara(
            db_session, gioc, break_rule=BreakRule.WINNER_BREAKS
        )

        for vincitore in (gioc[0], gioc[1], gioc[1]):
            ScoringService.add_rack_for_player(
                match_id=match.id, user_id=gioc[0].id, winner_id=vincitore.id
            )
        db_session.commit()

        aperture = [
            r.break_player_id
            for r in Rack.query.filter_by(match_id=match.id)
            .order_by(Rack.rack_number)
            .all()
        ]
        # Primo: apre il primo giocatore. Poi apre chi ha vinto quello prima.
        assert aperture == [gioc[0].id, gioc[0].id, gioc[1].id]

    def test_cambiare_la_regola_dopo_non_riscrive_il_passato(self, db_session):
        """È il motivo per cui `break_player_id` si persiste invece di dedurlo
        a ogni lettura: un triangolo già giocato non deve cambiare padrone."""
        gioc = _giocatori(db_session)
        _, gara, match = _match_di_gara(
            db_session, gioc, break_rule=BreakRule.ALTERNATE
        )

        for _ in range(2):
            ScoringService.add_rack_for_player(
                match_id=match.id, user_id=gioc[0].id, winner_id=gioc[0].id
            )
        db_session.commit()
        prima = [
            r.break_player_id
            for r in Rack.query.filter_by(match_id=match.id)
            .order_by(Rack.rack_number)
            .all()
        ]

        gara.break_rule = BreakRule.LOSER_BREAKS.value
        db_session.commit()

        dopo = [
            r.break_player_id
            for r in Rack.query.filter_by(match_id=match.id)
            .order_by(Rack.rack_number)
            .all()
        ]
        assert dopo == prima

    def test_la_gara_eredita_dal_campionato(self, db_session):
        """La gara segue il campionato; la partita già nata tiene la sua regola.

        Emendato il 2026-09-29 (ADR-075): la regola si fissa sulla partita
        quando nasce, quindi un cambio del campionato vale per le partite che
        nasceranno, non per quelle già in gioco.
        """
        gioc = _giocatori(db_session)
        campionato, gara, match = _match_di_gara(db_session, gioc, break_rule=None)
        prima = match.effective_break_rule
        campionato.default_break_rule = BreakRule.ALTERNATE_TWO.value
        db_session.commit()

        assert gara.break_rule is None  # NULL = eredita
        assert gara.effective_break_rule is BreakRule.ALTERNATE_TWO
        assert db_session.get(Match, match.id).effective_break_rule is prima

    def test_con_l_acchito_non_registrato_non_si_inventa_chi_apre(self, db_session):
        """`None`, non un ripiego: è il segnale che fa comparire le domande."""
        gioc = _giocatori(db_session)
        _, _, match = _match_di_gara(db_session, gioc, start_rule=StartRule.LAG)

        assert match.needs_lag is True
        assert match.breaker_of_first_rack is None

        ScoringService.add_rack_for_player(
            match_id=match.id, user_id=gioc[0].id, winner_id=gioc[0].id
        )
        db_session.commit()

        rack = Rack.query.filter_by(match_id=match.id).one()
        assert rack.break_player_id is None
        assert rack.is_break_and_run is False


class TestAcchito:
    def test_chi_vince_puo_mandare_al_tavolo_l_avversario(self, db_session):
        """«Regole generali pool» 1.2: chi vince l'acchito **sceglie chi** apre."""
        gioc = _giocatori(db_session)
        _, _, match = _match_di_gara(db_session, gioc, start_rule=StartRule.LAG)

        ScoringService.register_lag(
            match_id=match.id,
            lag_winner_id=gioc[0].id,
            first_break_player_id=gioc[1].id,
        )
        db_session.commit()

        assert match.lag_winner_id == gioc[0].id
        assert match.breaker_of_first_rack == gioc[1].id
        assert match.needs_lag is False

    def test_non_si_registra_a_partita_cominciata(self, db_session):
        gioc = _giocatori(db_session)
        _, _, match = _match_di_gara(db_session, gioc, start_rule=StartRule.LAG)

        ScoringService.add_rack_for_player(
            match_id=match.id, user_id=gioc[0].id, winner_id=gioc[0].id
        )
        db_session.commit()

        with pytest.raises(ConflictError):
            ScoringService.register_lag(
                match_id=match.id,
                lag_winner_id=gioc[0].id,
                first_break_player_id=gioc[0].id,
            )

    def test_senza_acchito_la_domanda_non_si_pone(self, db_session):
        gioc = _giocatori(db_session)
        _, _, match = _match_di_gara(
            db_session, gioc, start_rule=StartRule.FIRST_PLAYER
        )

        assert match.needs_lag is False
        assert match.breaker_of_first_rack == gioc[0].id

        with pytest.raises(ValidationError):
            ScoringService.register_lag(
                match_id=match.id,
                lag_winner_id=gioc[0].id,
                first_break_player_id=gioc[0].id,
            )

    def test_chi_non_gioca_non_puo_aprire(self, db_session):
        gioc = _giocatori(db_session, 3)
        _, _, match = _match_di_gara(db_session, gioc[:2], start_rule=StartRule.LAG)

        with pytest.raises(ValidationError):
            ScoringService.register_lag(
                match_id=match.id,
                lag_winner_id=gioc[0].id,
                first_break_player_id=gioc[2].id,
            )


class TestRunout:
    def test_e_un_interruttore(self, db_session):
        gioc = _giocatori(db_session)
        _, _, match = _match_di_gara(db_session, gioc, break_rule=BreakRule.ALTERNATE)
        rack = ScoringService.add_rack_for_player(
            match_id=match.id, user_id=gioc[0].id, winner_id=gioc[0].id
        )
        db_session.commit()

        assert ScoringService.toggle_run_out(match.id, rack.id)["is_run_out"] is True
        db_session.commit()
        assert ScoringService.toggle_run_out(match.id, rack.id)["is_run_out"] is False
        db_session.commit()

    def test_la_sigla_si_deduce_da_chi_apriva(self, db_session):
        """B se aveva aperto lui, R se ha chiuso rispondendo. Un flag solo."""
        gioc = _giocatori(db_session)
        _, _, match = _match_di_gara(db_session, gioc, break_rule=BreakRule.ALTERNATE)

        # Triangolo 1: apre p1 (regola di inizio «primo giocatore») e vince p1.
        primo = ScoringService.add_rack_for_player(
            match_id=match.id, user_id=gioc[0].id, winner_id=gioc[0].id
        )
        # Triangolo 2: apre p2 (alternate) ma vince p1.
        secondo = ScoringService.add_rack_for_player(
            match_id=match.id, user_id=gioc[0].id, winner_id=gioc[0].id
        )
        db_session.commit()

        assert ScoringService.toggle_run_out(match.id, primo.id)["is_break_and_run"]
        db_session.commit()
        assert not ScoringService.toggle_run_out(match.id, secondo.id)[
            "is_break_and_run"
        ]

    def test_un_triangolo_annullato_non_si_marca(self, db_session):
        gioc = _giocatori(db_session)
        _, _, match = _match_di_gara(db_session, gioc, break_rule=BreakRule.ALTERNATE)
        rack = ScoringService.add_rack_for_player(
            match_id=match.id, user_id=gioc[0].id, winner_id=gioc[0].id
        )
        db_session.commit()
        ScoringService.remove_rack_for_player(match.id, gioc[0].id, gioc[0].id)
        db_session.commit()

        from models.exceptions import NotFoundError

        with pytest.raises(NotFoundError):
            ScoringService.toggle_run_out(match.id, rack.id)


class TestSfideIndividuali:
    """Lì il match **è** la radice: nessuna gara da cui ereditare."""

    def _sfida(self, db_session, gioc, **kwargs):
        match = IndividualMatch(
            player1_id=gioc[0].id,
            player2_id=gioc[1].id,
            scheduled_at=utc_now(),
            status=MatchStatus.IN_PROGRESS,
            discipline=Discipline.NINE_BALL.value,
            distance=5,
            is_race_to=True,
            **{"start_rule": StartRule.FIRST_PLAYER.value, **kwargs},
        )
        db.session.add(match)
        db.session.commit()
        return match

    def test_la_regola_la_porta_il_match(self, db_session):
        gioc = _giocatori(db_session)
        match = self._sfida(db_session, gioc, break_rule=BreakRule.ALTERNATE_TWO.value)

        assert match.effective_break_rule is BreakRule.ALTERNATE_TWO

        for _ in range(4):
            IndividualRackService.add_rack_for_player(
                match_id=match.id, user_id=gioc[0].id, winner_id=gioc[0].id
            )
        db_session.commit()

        aperture = [
            r.break_player_id
            for r in IndividualRack.query.filter_by(match_id=match.id)
            .order_by(IndividualRack.rack_number)
            .all()
        ]
        assert aperture == [gioc[0].id, gioc[0].id, gioc[1].id, gioc[1].id]

    def test_l_acchito_vale_anche_qui(self, db_session):
        gioc = _giocatori(db_session)
        match = self._sfida(db_session, gioc, start_rule=StartRule.LAG.value)

        assert match.needs_lag is True
        IndividualRackService.register_lag(
            match_id=match.id,
            user_id=gioc[0].id,
            lag_winner_id=gioc[1].id,
            first_break_player_id=gioc[0].id,
        )
        db_session.commit()

        assert match.breaker_of_first_rack == gioc[0].id

    def test_segnare_dice_chi_apre_il_prossimo_triangolo(self, app, db_session):
        """Il tabellone non si ricarica a ogni triangolo: per spostare la
        pastiglia SPACCA gli serve la risposta del server, sia sul telefono di
        chi segna sia, nell'evento, su quello dell'avversario (issue #300).

        Con «spacca chi ha vinto» niente altro sul tabellone lo dice.
        """
        gioc = _giocatori(db_session)
        match = self._sfida(db_session, gioc, break_rule=BreakRule.WINNER_BREAKS.value)
        match_id = match.id
        ids = [g.id for g in gioc]

        client = app.test_client()
        client.post(
            "/auth/login",
            data={"username": gioc[0].username, "password": "test123"},
        )
        for vincitore in (ids[1], ids[0]):
            risposta = client.post(
                f"/match/matches/{match_id}/racks/add", json={"winner_id": vincitore}
            )
            assert risposta.get_json()["next_break_player_id"] == vincitore
            evento = events_since(EventScope.INDIVIDUAL_MATCH, match_id, 0)[-1]
            assert evento["data"]["next_break_player_id"] == vincitore
            # Il bersaglio di «Annulla» e il numero del trattino da marcare.
            for dati in (risposta.get_json(), evento["data"]):
                assert dati["winner_id"] == vincitore
                assert (
                    dati["rack_id"]
                    == db.session.query(db.func.max(IndividualRack.id))
                    .filter_by(match_id=match_id)
                    .scalar()
                )


class TestRunoutNelProfilo:
    """«Runout: 26, di cui 9 break and run»: insieme e sottoinsieme."""

    def test_somma_le_due_fonti_senza_arbitrarle(self, db_session):
        from models.partite.lettura import partite_di
        from models.player.runout_stats import Runout, runout_di

        gioc = _giocatori(db_session)
        _, _, match = _match_di_gara(db_session, gioc, break_rule=BreakRule.ALTERNATE)

        primo = ScoringService.add_rack_for_player(
            match_id=match.id, user_id=gioc[0].id, winner_id=gioc[0].id
        )
        secondo = ScoringService.add_rack_for_player(
            match_id=match.id, user_id=gioc[0].id, winner_id=gioc[0].id
        )
        db_session.commit()
        ScoringService.toggle_run_out(match.id, primo.id)  # B: apriva lui
        ScoringService.toggle_run_out(match.id, secondo.id)  # R: rispondeva
        db_session.commit()

        # A partita in corso i triangoli non contano ancora: solo una partita
        # di torneo conclusa è certificata (ADR-083).
        assert runout_di(gioc[0].id, partite_di(gioc[0].id)) == Runout(0, 0)
        match.status = MatchStatus.CLOSED_UNILATERALLY.value
        db_session.commit()

        voci = partite_di(gioc[0].id)
        dal_tabellone = runout_di(gioc[0].id, voci)
        assert dal_tabellone == Runout(2, 1)

        # Il tally TPA si somma: i due segnapunti non convivono mai sulla
        # stessa partita, quindi non c'è niente da arbitrare.
        con_tpa = runout_di(gioc[0].id, voci, {"run_outs": 17, "break_and_runs": 9})
        assert con_tpa == Runout(2 + 26, 1 + 9)

    def test_i_due_contatori_del_tpa_sono_disgiunti(self, db_session):
        """`run_outs + break_and_runs`, non `run_outs`.

        Nel motore TPA `is_run_out = not is_break_and_run and …`: chi leggesse
        `tally.run_outs` come «runout totali» mostrerebbe 17 invece di 26.
        """
        from models.player.runout_stats import runout_di

        gioc = _giocatori(db_session)
        somma = runout_di(gioc[0].id, [], {"run_outs": 17, "break_and_runs": 9})
        assert somma.totale == 26
        assert somma.break_and_run == 9

    def test_chi_non_ha_marcato_niente_non_ha_runout(self, db_session):
        from models.partite.lettura import partite_di
        from models.player.runout_stats import Runout, runout_di

        gioc = _giocatori(db_session)
        assert runout_di(gioc[0].id, partite_di(gioc[0].id)) == Runout(0, 0)


class TestLeRouteDelTabellone:
    """Le due route nuove: acchito e runout, dal telefono al server.

    Il livello serve perché fra il gesto e il servizio ci sono tre cose che i
    test di dominio non attraversano: il decoratore dei permessi, la matrice
    dell'ADR-028 e la forma della risposta JSON — quella che il tabellone
    legge per scrivere la sigla sul trattino senza ricaricare.
    """

    def _login(self, client, utente):
        return client.post(
            "/auth/login",
            data={"username": utente.username, "password": "test123"},
            follow_redirects=True,
        )

    def test_il_giocatore_registra_l_acchito(self, app, db_session):
        gioc = _giocatori(db_session)
        _, _, match = _match_di_gara(db_session, gioc, start_rule=StartRule.LAG)

        client = app.test_client()
        self._login(client, gioc[0])
        risposta = client.post(
            f"/player/match/{match.id}/lag",
            data={
                "lag_winner_id": gioc[0].id,
                "first_break_player_id": gioc[1].id,
            },
        )

        assert risposta.status_code == 200
        assert risposta.get_json()["success"] is True
        assert db.session.get(Match, match.id).first_break_player_id == gioc[1].id

    def test_la_pagina_chiede_l_acchito_e_poi_smette(self, app, db_session):
        """Il giro intero: la domanda c'è, si risponde, e ricaricando sparisce.

        Alla gara 3 della Ronin Cup (16/09/2026) il tabellone «non andava
        avanti» dopo la prima risposta. Questo test tiene fermo il lato
        server del giro — risposta salvata, domanda che non ritorna — e i due
        agganci della pagina: il modulo che fa proseguire toccando i nomi, e
        nessun «Comincia» da cui dipendere (ADR-056, emendamento 2026-09-17).
        """
        gioc = _giocatori(db_session)
        _, _, match = _match_di_gara(db_session, gioc, start_rule=StartRule.LAG)

        client = app.test_client()
        self._login(client, gioc[0])

        prima = client.get(f"/admin/match/{match.id}").get_data(as_text=True)
        assert 'id="boardLag"' in prima
        assert "js/board_acchito.js" in prima
        assert "data-lag-reset" in prima
        assert "data-lag-go" not in prima

        client.post(
            f"/player/match/{match.id}/lag",
            data={"lag_winner_id": gioc[0].id, "first_break_player_id": gioc[0].id},
        )

        dopo = client.get(f"/admin/match/{match.id}").get_data(as_text=True)
        assert 'id="boardLag"' not in dopo

    def test_una_partita_segnata_dalla_vista_verticale_sa_chi_ha_aperto(
        self, app, db_session
    ):
        """Issue #241: chi non girava il telefono non incontrava mai l'acchito,
        e nessun triangolo della partita poteva risultare break and run.

        Finché non si risponde i `+1` non ci sono; dopo, ogni triangolo dice
        chi lo ha aperto e dall'elenco si marca il runout.
        """
        gioc = _giocatori(db_session)
        _, _, match = _match_di_gara(
            db_session, gioc, start_rule=StartRule.LAG, break_rule=BreakRule.ALTERNATE
        )
        match_id, primo, secondo = match.id, gioc[0].id, gioc[1].id

        client = app.test_client()
        self._login(client, gioc[0])
        pagina = f"/admin/match/{match_id}"

        prima = client.get(pagina).get_data(as_text=True)
        assert 'id="acchitoVerticale"' in prima
        assert "c7-rackpad__plus" not in prima

        client.post(
            f"/player/match/{match_id}/lag",
            data={"lag_winner_id": primo, "first_break_player_id": secondo},
        )
        eventi = [e["type"] for e in events_since(EventScope.MATCH, match_id, 0)]
        assert "lag_registered" in eventi

        durante = client.get(pagina).get_data(as_text=True)
        assert 'id="acchitoVerticale"' not in durante
        assert "c7-rackpad__plus" in durante
        assert "c7-rackpad__pill" in durante

        for _ in range(5):
            client.post(
                f"/player/match/{match_id}/racks/add", data={"winner_id": primo}
            )
        rack = Rack.query.filter_by(match_id=match_id).order_by(Rack.rack_number).all()
        assert [r.break_player_id for r in rack] == [
            secondo,
            primo,
            secondo,
            primo,
            secondo,
        ]

        client.post(f"/player/match/{match_id}/racks/{rack[1].id}/runout")
        dopo = client.get(pagina).get_data(as_text=True)
        marcati = dopo.split("c7-racklist__run is-runout")[1:]
        assert len(marcati) == 1
        riga = marcati[0].split("</button>")[0]
        assert f'data-rack-id="{rack[1].id}"' in riga
        assert riga.endswith(">B")

    def test_chi_guarda_legge_i_runout_ma_non_li_marca(self, app, db_session):
        gioc = _giocatori(db_session, 3)
        gioc[2].role = UserRole.ADMIN.value
        _, _, match = _match_di_gara(
            db_session, gioc[:2], start_rule=StartRule.FIRST_PLAYER
        )
        rack = ScoringService.add_rack_for_player(
            match_id=match.id, user_id=gioc[0].id, winner_id=gioc[0].id
        )
        ScoringService.toggle_run_out(match.id, rack.id)
        db_session.commit()

        client = app.test_client()
        self._login(client, gioc[2])
        pagina = client.get(f"/admin/match/{match.id}").get_data(as_text=True)
        assert f'data-runout-di="{rack.id}"' in pagina
        assert "c7-racklist__run" not in pagina

    def test_chi_non_gioca_non_registra_l_acchito(self, app, db_session):
        gioc = _giocatori(db_session, 3)
        _, _, match = _match_di_gara(db_session, gioc[:2], start_rule=StartRule.LAG)

        client = app.test_client()
        self._login(client, gioc[2])
        risposta = client.post(
            f"/player/match/{match.id}/lag",
            data={
                "lag_winner_id": gioc[0].id,
                "first_break_player_id": gioc[0].id,
            },
        )

        assert risposta.status_code in (302, 403)
        assert db.session.get(Match, match.id).first_break_player_id is None

    def test_il_trattino_marca_e_la_risposta_porta_la_sigla(self, app, db_session):
        """`letter` viaggia nella risposta perché la sigla la decide il server:
        dipende da chi apriva, e dedurla nel JavaScript sarebbe la terza copia
        della regola."""
        gioc = _giocatori(db_session)
        _, _, match = _match_di_gara(db_session, gioc, break_rule=BreakRule.ALTERNATE)
        rack = ScoringService.add_rack_for_player(
            match_id=match.id, user_id=gioc[0].id, winner_id=gioc[0].id
        )
        db_session.commit()
        rack_id = rack.id

        client = app.test_client()
        self._login(client, gioc[0])

        marca = client.post(f"/player/match/{match.id}/racks/{rack_id}/runout")
        assert marca.status_code == 200
        # Il primo triangolo lo apre il primo giocatore, e l'ha vinto lui.
        assert marca.get_json() == {
            "success": True,
            "is_run_out": True,
            "is_break_and_run": True,
            "letter": "B",
        }

        smarca = client.post(f"/player/match/{match.id}/racks/{rack_id}/runout")
        assert smarca.get_json()["is_run_out"] is False
        assert smarca.get_json()["letter"] == ""

    def test_segnare_in_gara_porta_quello_che_serve_al_tabellone(self, app, db_session):
        """Il tabellone della gara non si ricarica a ogni triangolo (issue
        #464): risposta ed evento dicono la stessa cosa, e l'evento dice anche
        chi ha segnato, perché la sua pagina non si ricarichi."""
        gioc = _giocatori(db_session)
        _, _, match = _match_di_gara(
            db_session, gioc, break_rule=BreakRule.WINNER_BREAKS
        )
        match.table_assignment = "1"
        db_session.commit()
        match_id, ids = match.id, [g.id for g in gioc]
        client = app.test_client()
        self._login(client, gioc[0])

        risposta = client.post(
            f"/player/match/{match_id}/racks/add", data={"winner_id": ids[1]}
        ).get_json()

        evento = events_since(EventScope.MATCH, match_id, 0)[-1]
        assert evento["type"] == "rack_added"
        assert evento["data"]["autore"] == ids[0]
        for dati in (risposta, evento["data"]):
            assert dati["can_add"] is True
            assert dati["winner_id"] == dati["next_break_player_id"] == ids[1]
            assert (dati["player1_racks"], dati["player2_racks"]) == (0, 1)

    def test_un_triangolo_di_un_altra_partita_non_si_marca(self, app, db_session):
        """L'id del triangolo arriva dal client: non basta che esista."""
        gioc = _giocatori(db_session)
        _, _, mio = _match_di_gara(db_session, gioc, break_rule=BreakRule.ALTERNATE)
        _, _, altrui = _match_di_gara(db_session, gioc, break_rule=BreakRule.ALTERNATE)
        rack_altrui = ScoringService.add_rack_for_player(
            match_id=altrui.id, user_id=gioc[0].id, winner_id=gioc[0].id
        )
        db_session.commit()

        client = app.test_client()
        self._login(client, gioc[0])
        risposta = client.post(f"/player/match/{mio.id}/racks/{rack_altrui.id}/runout")

        assert risposta.status_code == 400
        assert db.session.get(Rack, rack_altrui.id).is_run_out is False
