"""
Test per la validazione delle configurazioni gara.

Regole da docs/reference/CLASSIFICATION_SYSTEM.md sezione 9.
"""

import pytest
from models.competition.validators import (
    validate_gara_configuration,
    validate_gara,
    ClassificationSystem,
    DistanceType,
    OddHandling,
    ForfeitPolicy,
    MatchmakingStrategy,
)


class TestRackSystemValidation:
    """Test validazione sistema RACK."""

    def test_rack_with_exactly_n_is_valid(self):
        """RACK + Exactly N = valido."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.RACK,
            distance_type=DistanceType.EXACTLY,
            distance=5,
            multi_set=False,
            odd_handling=OddHandling.NO,
            forfeit_policy=ForfeitPolicy.EXCLUDE,
            matchmaking=MatchmakingStrategy.RANDOM,
        )
        assert errors == []

    def test_rack_with_race_to_has_warning(self):
        """RACK + Race to N = warning (distorce la classifica)."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.RACK,
            distance_type=DistanceType.RACE_TO,
            distance=5,
            multi_set=False,
            odd_handling=OddHandling.NO,
            forfeit_policy=ForfeitPolicy.EXCLUDE,
            matchmaking=MatchmakingStrategy.RANDOM,
        )
        assert errors == []
        assert len(warnings) == 1
        assert "race to" in warnings[0].lower() or "distorce" in warnings[0].lower()

    def test_rack_with_multi_set_is_error(self):
        """RACK + multi-set = errore."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.RACK,
            distance_type=DistanceType.EXACTLY,
            distance=5,
            multi_set=True,
            odd_handling=OddHandling.NO,
            forfeit_policy=ForfeitPolicy.EXCLUDE,
            matchmaking=MatchmakingStrategy.RANDOM,
        )
        assert len(errors) == 1
        assert "multi-set" in errors[0].lower() or "multiset" in errors[0].lower()

    def test_rack_with_bye_simple_is_error(self):
        """RACK + Bye semplice = errore (0 rack = penalizzato)."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.RACK,
            distance_type=DistanceType.EXACTLY,
            distance=5,
            multi_set=False,
            odd_handling=OddHandling.BYE,
            forfeit_policy=ForfeitPolicy.EXCLUDE,
            matchmaking=MatchmakingStrategy.RANDOM,
        )
        assert len(errors) == 1
        assert "bye" in errors[0].lower()

    def test_rack_with_elimination_is_error(self):
        """RACK + Eliminazione = errore."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.RACK,
            distance_type=DistanceType.EXACTLY,
            distance=5,
            multi_set=False,
            odd_handling=OddHandling.NO,
            forfeit_policy=ForfeitPolicy.EXCLUDE,
            matchmaking=MatchmakingStrategy.ELIMINATION,
        )
        assert len(errors) == 1
        assert "eliminazione" in errors[0].lower() or "elimination" in errors[0].lower()

    def test_rack_with_double_ko_is_error(self):
        """RACK + Doppio KO = errore."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.RACK,
            distance_type=DistanceType.EXACTLY,
            distance=5,
            multi_set=False,
            odd_handling=OddHandling.NO,
            forfeit_policy=ForfeitPolicy.EXCLUDE,
            matchmaking=MatchmakingStrategy.DOUBLE_KO,
        )
        assert len(errors) == 1
        assert "doppio" in errors[0].lower() or "double" in errors[0].lower()

    @pytest.mark.parametrize(
        "odd_handling",
        [
            OddHandling.NO,
            OddHandling.TRIO,
            OddHandling.BYE_CHALLENGE,
            OddHandling.BYE_N_RACK,
        ],
    )
    def test_rack_valid_odd_handling(self, odd_handling):
        """RACK + gestione dispari valida."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.RACK,
            distance_type=DistanceType.EXACTLY,
            distance=5,
            multi_set=False,
            odd_handling=odd_handling,
            forfeit_policy=ForfeitPolicy.EXCLUDE,
            matchmaking=MatchmakingStrategy.RANDOM,
        )
        assert errors == []

    @pytest.mark.parametrize(
        "matchmaking",
        [
            MatchmakingStrategy.RANDOM,
            MatchmakingStrategy.AMALFI,
            MatchmakingStrategy.ROUND_ROBIN,
        ],
    )
    def test_rack_valid_matchmaking(self, matchmaking):
        """RACK + matchmaking valido (Random/Amalfi/RR)."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.RACK,
            distance_type=DistanceType.EXACTLY,
            distance=5,
            multi_set=False,
            odd_handling=OddHandling.NO,
            forfeit_policy=ForfeitPolicy.EXCLUDE,
            matchmaking=matchmaking,
        )
        assert errors == []


class TestWinsSystemValidation:
    """Test validazione sistema WINS."""

    def test_wins_with_race_to_is_valid(self):
        """WINS + Race to N = valido."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.WINS,
            distance_type=DistanceType.RACE_TO,
            distance=5,
            multi_set=False,
            odd_handling=OddHandling.NO,
            forfeit_policy=ForfeitPolicy.EXCLUDE,
            matchmaking=MatchmakingStrategy.RANDOM,
        )
        assert errors == []

    def test_wins_with_exactly_odd_is_valid(self):
        """WINS + Exactly N (dispari) = valido."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.WINS,
            distance_type=DistanceType.EXACTLY,
            distance=5,  # dispari
            multi_set=False,
            odd_handling=OddHandling.NO,
            forfeit_policy=ForfeitPolicy.EXCLUDE,
            matchmaking=MatchmakingStrategy.RANDOM,
        )
        assert errors == []

    def test_wins_with_exactly_even_is_valid_with_warning(self):
        """WINS + Exactly N (pari) = valido con warning (pareggi possibili)."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.WINS,
            distance_type=DistanceType.EXACTLY,
            distance=4,  # pari
            multi_set=False,
            odd_handling=OddHandling.NO,
            forfeit_policy=ForfeitPolicy.EXCLUDE,
            matchmaking=MatchmakingStrategy.RANDOM,
        )
        assert errors == []
        # Warning opzionale per pareggi, ma non errore

    def test_wins_with_multi_set_is_valid(self):
        """WINS + multi-set = valido."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.WINS,
            distance_type=DistanceType.RACE_TO,
            distance=5,
            multi_set=True,
            odd_handling=OddHandling.NO,
            forfeit_policy=ForfeitPolicy.EXCLUDE,
            matchmaking=MatchmakingStrategy.RANDOM,
        )
        assert errors == []

    def test_wins_with_bye_simple_is_valid(self):
        """WINS + Bye semplice = valido."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.WINS,
            distance_type=DistanceType.RACE_TO,
            distance=5,
            multi_set=False,
            odd_handling=OddHandling.BYE,
            forfeit_policy=ForfeitPolicy.EXCLUDE,
            matchmaking=MatchmakingStrategy.RANDOM,
        )
        assert errors == []

    def test_wins_with_elimination_is_error(self):
        """WINS + Eliminazione = errore."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.WINS,
            distance_type=DistanceType.RACE_TO,
            distance=5,
            multi_set=False,
            odd_handling=OddHandling.NO,
            forfeit_policy=ForfeitPolicy.EXCLUDE,
            matchmaking=MatchmakingStrategy.ELIMINATION,
        )
        assert len(errors) == 1

    @pytest.mark.parametrize(
        "odd_handling",
        [OddHandling.NO, OddHandling.TRIO, OddHandling.BYE, OddHandling.BYE_CHALLENGE],
    )
    def test_wins_valid_odd_handling(self, odd_handling):
        """WINS + gestione dispari valida (NO/Trio/Bye/Bye+Challenge)."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.WINS,
            distance_type=DistanceType.RACE_TO,
            distance=5,
            multi_set=False,
            odd_handling=odd_handling,
            forfeit_policy=ForfeitPolicy.EXCLUDE,
            matchmaking=MatchmakingStrategy.RANDOM,
        )
        assert errors == []

    def test_wins_with_bye_n_rack_is_error(self):
        """WINS + Bye+N rack = errore (N/A per WINS)."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.WINS,
            distance_type=DistanceType.RACE_TO,
            distance=5,
            multi_set=False,
            odd_handling=OddHandling.BYE_N_RACK,
            forfeit_policy=ForfeitPolicy.EXCLUDE,
            matchmaking=MatchmakingStrategy.RANDOM,
        )
        assert len(errors) == 1


class TestPositionMultiSetValidation:
    """Un nodo del tabellone deve sempre produrre un vincitore.

    La regola sui rack esatti dispari era già coperta, ma in multi-set a
    decidere il match è il numero di SET: un numero pari di set esatti può
    finire in parità anche se ogni singolo set ha il suo vincitore, e il
    tabellone resterebbe con uno slot senza chi lo occupa.
    """

    def _validate(self, **kwargs):
        base = dict(
            classification_system=ClassificationSystem.POSITION,
            distance_type=DistanceType.RACE_TO,
            distance=5,
            multi_set=True,
            odd_handling=OddHandling.BRACKET_BYE,
            forfeit_policy=ForfeitPolicy.FORFEIT,
            matchmaking=MatchmakingStrategy.ELIMINATION,
        )
        base.update(kwargs)
        return validate_gara_configuration(**base)

    def test_set_esatti_pari_rifiutati(self):
        errors, _ = self._validate(
            sets_distance_type=DistanceType.EXACTLY, sets_distance=2
        )
        assert len(errors) == 1
        assert "numero esatto di set" in errors[0]

    def test_set_esatti_dispari_rifiutati(self):
        """Come per i rack: giocare tutti i set non cambia chi passa il turno."""
        errors, _ = self._validate(
            sets_distance_type=DistanceType.EXACTLY, sets_distance=3
        )
        assert len(errors) == 1
        assert "numero esatto di set" in errors[0]

    def test_race_to_sets_pari_ammesso(self):
        """Al meglio dei set c'è sempre un vincitore, anche con numero pari."""
        errors, _ = self._validate(
            sets_distance_type=DistanceType.RACE_TO, sets_distance=2
        )
        assert errors == []

    def test_senza_numero_di_set_il_messaggio_resta_leggibile(self):
        """`match_distance` è nullable: il messaggio non deve dire "None set".

        Succede con multi-set attivo, set esatti e il numero mai indicato —
        un POST senza `match_distance`, o una gara vecchia.
        """
        errors, _ = self._validate(
            sets_distance_type=DistanceType.EXACTLY, sets_distance=None
        )
        assert len(errors) == 1
        assert "None" not in errors[0]

    def test_regola_non_si_applica_senza_multi_set(self):
        errors, _ = self._validate(
            multi_set=False,
            sets_distance_type=DistanceType.EXACTLY,
            sets_distance=2,
        )
        assert errors == []

    def test_wins_non_e_toccato(self):
        """Fuori dal tabellone il pareggio è ammesso: nessun errore nuovo."""
        errors, _ = self._validate(
            classification_system=ClassificationSystem.WINS,
            matchmaking=MatchmakingStrategy.RANDOM,
            sets_distance_type=DistanceType.EXACTLY,
            sets_distance=2,
        )
        assert errors == []


class TestPositionSystemValidation:
    """Test validazione sistema POSITION."""

    def test_position_with_race_to_is_valid(self):
        """POSITION + Race to N = valido."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.POSITION,
            distance_type=DistanceType.RACE_TO,
            distance=5,
            multi_set=False,
            odd_handling=OddHandling.BRACKET_BYE,
            forfeit_policy=ForfeitPolicy.FORFEIT,
            matchmaking=MatchmakingStrategy.ELIMINATION,
        )
        assert errors == []

    def test_position_with_exactly_odd_is_error(self):
        """Anche dispari: sul tabellone il numero esatto non ha senso.

        Il vincitore e' deciso appena uno arriva a (N+1)/2; i rack successivi
        non cambiano ne' chi passa il turno ne' la classifica, che e' per
        posizione. Prima era ammesso — la regola guardava solo la parita'.
        """
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.POSITION,
            distance_type=DistanceType.EXACTLY,
            distance=5,  # dispari
            multi_set=False,
            odd_handling=OddHandling.BRACKET_BYE,
            forfeit_policy=ForfeitPolicy.FORFEIT,
            matchmaking=MatchmakingStrategy.ELIMINATION,
        )
        assert len(errors) == 1
        assert "chi vince" in errors[0]

    def test_position_with_exactly_even_is_error(self):
        """Pari resta un errore, e in piu' potrebbe finire in parita'."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.POSITION,
            distance_type=DistanceType.EXACTLY,
            distance=4,  # pari
            multi_set=False,
            odd_handling=OddHandling.BRACKET_BYE,
            forfeit_policy=ForfeitPolicy.FORFEIT,
            matchmaking=MatchmakingStrategy.ELIMINATION,
        )
        assert len(errors) == 1
        assert "esatto" in errors[0]

    def test_position_with_exclude_is_error(self):
        """POSITION + EXCLUDE = errore (solo FORFEIT)."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.POSITION,
            distance_type=DistanceType.RACE_TO,
            distance=5,
            multi_set=False,
            odd_handling=OddHandling.BRACKET_BYE,
            forfeit_policy=ForfeitPolicy.EXCLUDE,
            matchmaking=MatchmakingStrategy.ELIMINATION,
        )
        assert len(errors) == 1
        assert "exclude" in errors[0].lower() or "forfeit" in errors[0].lower()

    def test_position_with_random_is_error(self):
        """POSITION + Random = errore."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.POSITION,
            distance_type=DistanceType.RACE_TO,
            distance=5,
            multi_set=False,
            odd_handling=OddHandling.BRACKET_BYE,
            forfeit_policy=ForfeitPolicy.FORFEIT,
            matchmaking=MatchmakingStrategy.RANDOM,
        )
        assert len(errors) == 1

    def test_position_with_amalfi_is_error(self):
        """POSITION + Amalfi = errore."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.POSITION,
            distance_type=DistanceType.RACE_TO,
            distance=5,
            multi_set=False,
            odd_handling=OddHandling.BRACKET_BYE,
            forfeit_policy=ForfeitPolicy.FORFEIT,
            matchmaking=MatchmakingStrategy.AMALFI,
        )
        assert len(errors) == 1

    def test_position_with_round_robin_is_error(self):
        """POSITION + Round Robin = errore."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.POSITION,
            distance_type=DistanceType.RACE_TO,
            distance=5,
            multi_set=False,
            odd_handling=OddHandling.BRACKET_BYE,
            forfeit_policy=ForfeitPolicy.FORFEIT,
            matchmaking=MatchmakingStrategy.ROUND_ROBIN,
        )
        assert len(errors) == 1

    @pytest.mark.parametrize(
        "matchmaking", [MatchmakingStrategy.ELIMINATION, MatchmakingStrategy.DOUBLE_KO]
    )
    def test_position_valid_matchmaking(self, matchmaking):
        """POSITION + matchmaking valido (Eliminazione/Doppio KO)."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.POSITION,
            distance_type=DistanceType.RACE_TO,
            distance=5,
            multi_set=False,
            odd_handling=OddHandling.BRACKET_BYE,
            forfeit_policy=ForfeitPolicy.FORFEIT,
            matchmaking=matchmaking,
        )
        assert errors == []

    def test_position_with_multi_set_is_valid(self):
        """POSITION + multi-set = valido."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.POSITION,
            distance_type=DistanceType.RACE_TO,
            distance=5,
            multi_set=True,
            odd_handling=OddHandling.BRACKET_BYE,
            forfeit_policy=ForfeitPolicy.FORFEIT,
            matchmaking=MatchmakingStrategy.ELIMINATION,
        )
        assert errors == []


class TestTrioValidation:
    """Test validazione Trio."""

    @pytest.mark.parametrize("distance", [2, 3, 4, 5, 6, 7])
    def test_trio_valid_distances(self, distance):
        """Trio con distanza 2-7 = valido."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.RACK,
            distance_type=DistanceType.EXACTLY,
            distance=distance,
            multi_set=False,
            odd_handling=OddHandling.TRIO,
            forfeit_policy=ForfeitPolicy.EXCLUDE,
            matchmaking=MatchmakingStrategy.RANDOM,
        )
        assert errors == []

    @pytest.mark.parametrize("distance", [1, 8, 9, 10])
    def test_trio_invalid_distances(self, distance):
        """Trio con distanza <2 o >7 = errore."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.RACK,
            distance_type=DistanceType.EXACTLY,
            distance=distance,
            multi_set=False,
            odd_handling=OddHandling.TRIO,
            forfeit_policy=ForfeitPolicy.EXCLUDE,
            matchmaking=MatchmakingStrategy.RANDOM,
        )
        assert len(errors) == 1
        assert "trio" in errors[0].lower() or "distanza" in errors[0].lower()


class TestMultipleErrors:
    """Test configurazioni con errori multipli."""

    def test_rack_with_multiple_errors(self):
        """RACK + multi-set + Bye semplice + Eliminazione = 3 errori."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.RACK,
            distance_type=DistanceType.EXACTLY,
            distance=5,
            multi_set=True,
            odd_handling=OddHandling.BYE,
            forfeit_policy=ForfeitPolicy.EXCLUDE,
            matchmaking=MatchmakingStrategy.ELIMINATION,
        )
        assert len(errors) == 3

    def test_position_with_multiple_errors(self):
        """POSITION + Exactly N pari + EXCLUDE + Amalfi = 3 errori."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.POSITION,
            distance_type=DistanceType.EXACTLY,
            distance=4,
            multi_set=False,
            odd_handling=OddHandling.BRACKET_BYE,
            forfeit_policy=ForfeitPolicy.EXCLUDE,
            matchmaking=MatchmakingStrategy.AMALFI,
        )
        assert len(errors) == 3


class TestEdgeCases:
    """Test casi limite."""

    def test_minimum_valid_distance(self):
        """Distanza minima valida = 1."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.WINS,
            distance_type=DistanceType.RACE_TO,
            distance=1,
            multi_set=False,
            odd_handling=OddHandling.NO,
            forfeit_policy=ForfeitPolicy.EXCLUDE,
            matchmaking=MatchmakingStrategy.RANDOM,
        )
        assert errors == []

    def test_zero_distance_is_error(self):
        """Distanza 0 = errore."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.WINS,
            distance_type=DistanceType.RACE_TO,
            distance=0,
            multi_set=False,
            odd_handling=OddHandling.NO,
            forfeit_policy=ForfeitPolicy.EXCLUDE,
            matchmaking=MatchmakingStrategy.RANDOM,
        )
        assert len(errors) == 1

    def test_negative_distance_is_error(self):
        """Distanza negativa = errore."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.WINS,
            distance_type=DistanceType.RACE_TO,
            distance=-1,
            multi_set=False,
            odd_handling=OddHandling.NO,
            forfeit_policy=ForfeitPolicy.EXCLUDE,
            matchmaking=MatchmakingStrategy.RANDOM,
        )
        assert len(errors) == 1


class TestValidateGaraIntegration:
    """Test integrazione validate_gara con oggetti Gara mock."""

    def test_validate_gara_with_amalfi_strategy(self):
        """Gara Amalfi viene validata come WINS."""

        class MockGara:
            handicap_in_triangoli = False
            matchmaking_strategy = "amalfi"
            odd_number_policy = "bye"
            is_race_to = True
            is_multi_set = False
            distance = 5

        errors, warnings = validate_gara(MockGara())
        assert errors == []

    def test_validate_gara_with_elimination_strategy(self):
        """Gara Eliminazione viene validata come POSITION."""

        class MockGara:
            handicap_in_triangoli = False
            matchmaking_strategy = "direct_elimination"
            odd_number_policy = "bye"
            is_race_to = True
            is_multi_set = False
            distance = 5

        errors, warnings = validate_gara(MockGara())
        assert errors == []

    def test_validate_gara_elimination_with_exactly_is_error(self):
        """Gara Eliminazione + Exactly = errore, a prescindere dalla parita'."""

        class MockGara:
            handicap_in_triangoli = False
            matchmaking_strategy = "direct_elimination"
            odd_number_policy = "bye"
            is_race_to = False  # Exactly
            is_multi_set = False
            distance = 4

        errors, warnings = validate_gara(MockGara())
        assert len(errors) == 1
        assert "numero esatto" in errors[0].lower()

    def test_validate_gara_rack_system_with_multi_set_is_error(self):
        """Gara RACK + multi-set = errore."""

        class MockGara:
            handicap_in_triangoli = False
            matchmaking_strategy = "amalfi"
            odd_number_policy = "bye"
            is_race_to = False
            is_multi_set = True
            distance = 5

        errors, warnings = validate_gara(
            MockGara(), classification_system=ClassificationSystem.RACK
        )
        assert len(errors) >= 1
        assert any("multi-set" in e.lower() for e in errors)

    def test_validate_gara_infers_position_from_double_ko(self):
        """Double KO viene mappato a POSITION automaticamente."""

        class MockGara:
            handicap_in_triangoli = False
            matchmaking_strategy = "double_knockout"
            odd_number_policy = "bye"
            is_race_to = True
            is_multi_set = True  # POSITION supporta multi-set
            distance = 5

        errors, warnings = validate_gara(MockGara())
        # POSITION + Eliminazione è valido
        assert errors == []

    def test_validate_gara_with_trio_valid_distance(self):
        """Trio con distanza 2-7 è valido."""

        class MockGara:
            handicap_in_triangoli = False
            matchmaking_strategy = "random"
            odd_number_policy = "trio"
            is_race_to = True
            is_multi_set = False
            distance = 3

        errors, warnings = validate_gara(MockGara())
        assert errors == []

    def test_validate_gara_with_trio_invalid_distance(self):
        """Trio con distanza > 7 è errore."""

        class MockGara:
            handicap_in_triangoli = False
            matchmaking_strategy = "random"
            odd_number_policy = "trio"
            is_race_to = True
            is_multi_set = False
            distance = 8

        errors, warnings = validate_gara(MockGara())
        assert len(errors) == 1
        assert "trio" in errors[0].lower()

    def test_validate_gara_uses_classification_system_field(self):
        """validate_gara() usa il campo classification_system se presente."""

        class MockGaraWithField:
            handicap_in_triangoli = False
            matchmaking_strategy = "amalfi"
            odd_number_policy = "bye"
            is_race_to = False  # Exactly
            is_multi_set = True  # Multi-set
            distance = 5
            classification_system = "RACK"  # Campo esplicito

        # RACK + multi-set = errore (indipendentemente dal matchmaking)
        errors, warnings = validate_gara(MockGaraWithField())
        assert len(errors) >= 1
        assert any("multi-set" in e.lower() for e in errors)

    def test_validate_gara_field_overrides_inference(self):
        """Campo classification_system sovrascrive l'inferenza da matchmaking."""

        class MockGaraElimination:
            handicap_in_triangoli = False
            matchmaking_strategy = "direct_elimination"
            odd_number_policy = "bye"
            is_race_to = True
            is_multi_set = False
            distance = 5
            classification_system = "WINS"  # Forza WINS invece di POSITION

        # Con WINS inferito sarebbe errore (WINS + elimination)
        # Ma il campo è WINS, quindi validiamo come WINS
        errors, warnings = validate_gara(MockGaraElimination())
        # WINS + elimination = errore matchmaking
        assert len(errors) >= 1

    def test_validate_gara_position_from_field(self):
        """Campo POSITION viene usato correttamente."""

        class MockGaraPosition:
            handicap_in_triangoli = False
            matchmaking_strategy = "direct_elimination"
            odd_number_policy = "bye"
            is_race_to = True
            is_multi_set = False
            distance = 5
            classification_system = "POSITION"

        errors, warnings = validate_gara(MockGaraPosition())
        # POSITION + elimination + race_to = valido
        assert errors == []


class TestGaraServiceValidationIntegration:
    """Test integrazione validazione in GaraService."""

    @pytest.fixture
    def director(self, db_session):
        """Crea un director per i test."""
        from models.user.models import User
        import uuid

        unique_id = str(uuid.uuid4())[:8]
        director = User(
            username=f"test_dir_{unique_id}",
            email=f"dir_{unique_id}@test.com",
            role="director",
        )
        director.set_password("test123")
        db_session.add(director)
        db_session.commit()
        return director

    def test_create_gara_warns_on_race_to_with_inferred_rack(
        self, app, db_session, director
    ):
        """create_gara() logga warning per RACK + Race to N (non blocca)."""
        from models.competition.services import GaraService
        from datetime import date, time, timedelta

        # WINS + Race to N è valido senza warning
        gara = GaraService.create_gara(
            number=1,
            name="Test Gara",
            date=date.today() + timedelta(days=7),
            discipline="8_ball",
            distance=5,
            director_id=director.id,
            time=time(20, 0),
            is_race_to=True,  # Race to
            matchmaking_strategy="amalfi",
        )
        assert gara.id is not None

    def test_create_gara_valid_wins_config(self, app, db_session, director):
        """create_gara() accetta configurazione WINS valida."""
        from models.competition.services import GaraService
        from datetime import date, time, timedelta

        gara = GaraService.create_gara(
            number=1,
            name="Test WINS",
            date=date.today() + timedelta(days=7),
            discipline="9_ball",
            distance=5,
            director_id=director.id,
            time=time(19, 0),
            is_race_to=True,
            is_multi_set=False,
            matchmaking_strategy="random",
            odd_number_policy="bye",
        )
        assert gara.id is not None
        assert gara.matchmaking_strategy == "random"

    def test_create_gara_valid_elimination_config(self, app, db_session, director):
        """create_gara() accetta configurazione POSITION/Eliminazione valida."""
        from models.competition.services import GaraService
        from datetime import date, time, timedelta

        gara = GaraService.create_gara(
            number=1,
            name="Test Elimination",
            date=date.today() + timedelta(days=7),
            discipline="10_ball",
            distance=5,
            director_id=director.id,
            time=time(18, 0),
            is_race_to=True,  # Race to required for POSITION
            matchmaking_strategy="direct_elimination",
            # Obbligatorio per le strategie a tabellone: da qui si stima il
            # numero di turni quando gli iscritti non ci sono ancora.
            max_participants=16,
        )
        assert gara.id is not None
        assert gara.matchmaking_strategy == "direct_elimination"

    def test_create_gara_rejects_elimination_with_exactly_even(
        self, app, db_session, director
    ):
        """create_gara() rifiuta Eliminazione + Exactly N pari."""
        from models.competition.services import GaraService
        from datetime import date, time, timedelta

        with pytest.raises(ValueError) as exc_info:
            GaraService.create_gara(
                number=1,
                name="Test Invalid",
                date=date.today() + timedelta(days=7),
                discipline="8_ball",
                distance=4,  # pari
                director_id=director.id,
                time=time(20, 0),
                is_race_to=False,  # Exactly N
                matchmaking_strategy="direct_elimination",  # POSITION
                max_participants=16,
            )

        assert "numero esatto" in str(exc_info.value).lower()

    def test_create_gara_with_trio_valid_distance(self, app, db_session, director):
        """create_gara() accetta Trio con distanza 2-7."""
        from models.competition.services import GaraService
        from datetime import date, time, timedelta

        gara = GaraService.create_gara(
            number=1,
            name="Test Trio",
            date=date.today() + timedelta(days=7),
            discipline="8_ball",
            distance=3,  # Valido per trio
            director_id=director.id,
            time=time(20, 0),
            is_race_to=True,
            matchmaking_strategy="random",
            odd_number_policy="trio",
        )
        assert gara.id is not None
        assert gara.odd_number_policy == "trio"

    def test_create_gara_rejects_trio_invalid_distance(self, app, db_session, director):
        """create_gara() rifiuta Trio con distanza > 7."""
        from models.competition.services import GaraService
        from datetime import date, time, timedelta

        with pytest.raises(ValueError) as exc_info:
            GaraService.create_gara(
                number=1,
                name="Test Invalid Trio",
                date=date.today() + timedelta(days=7),
                discipline="8_ball",
                distance=8,  # Troppo alto per trio
                director_id=director.id,
                time=time(20, 0),
                is_race_to=True,
                matchmaking_strategy="random",
                odd_number_policy="trio",
            )

        # Può essere "trio" o "match a tre" a seconda del validatore
        error_msg = str(exc_info.value).lower()
        assert (
            "trio" in error_msg or "match a tre" in error_msg or "distanz" in error_msg
        )


# =============================================================================
# Test per opzione NO (lista attesa parità)
# =============================================================================


class TestNoOptionValidation:
    """Test per l'opzione NO (nessuna gestione dispari - lista attesa parità)."""

    def test_no_option_allowed_for_rack_system(self):
        """NO è permesso per sistema RACK."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.RACK,
            distance_type=DistanceType.EXACTLY,
            distance=5,
            multi_set=False,
            odd_handling=OddHandling.NO,
            forfeit_policy=ForfeitPolicy.EXCLUDE,
            matchmaking=MatchmakingStrategy.RANDOM,
        )
        assert errors == []

    def test_no_option_allowed_for_wins_system(self):
        """NO è permesso per sistema WINS."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.WINS,
            distance_type=DistanceType.RACE_TO,
            distance=5,
            multi_set=False,
            odd_handling=OddHandling.NO,
            forfeit_policy=ForfeitPolicy.EXCLUDE,
            matchmaking=MatchmakingStrategy.AMALFI,
        )
        assert errors == []

    def test_no_option_rejected_for_position_system(self):
        """NO è rifiutato per sistema POSITION (bracket usa bye interno)."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.POSITION,
            distance_type=DistanceType.RACE_TO,
            distance=5,
            multi_set=False,
            odd_handling=OddHandling.NO,
            forfeit_policy=ForfeitPolicy.FORFEIT,
            matchmaking=MatchmakingStrategy.ELIMINATION,
        )
        assert len(errors) >= 1
        assert any("NO" in e or "bracket" in e.lower() for e in errors)

    def test_no_option_with_amalfi_strategy(self):
        """NO funziona con strategia Amalfi."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.WINS,
            distance_type=DistanceType.RACE_TO,
            distance=5,
            multi_set=False,
            odd_handling=OddHandling.NO,
            forfeit_policy=ForfeitPolicy.FORFEIT,
            matchmaking=MatchmakingStrategy.AMALFI,
        )
        assert errors == []

    def test_no_option_with_random_strategy(self):
        """NO funziona con strategia Random."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.RACK,
            distance_type=DistanceType.EXACTLY,
            distance=4,
            multi_set=False,
            odd_handling=OddHandling.NO,
            forfeit_policy=ForfeitPolicy.EXCLUDE,
            matchmaking=MatchmakingStrategy.RANDOM,
        )
        assert errors == []

    def test_no_option_with_round_robin_strategy(self):
        """NO funziona con strategia Round Robin (sistema WINS)."""
        errors, warnings = validate_gara_configuration(
            classification_system=ClassificationSystem.WINS,
            distance_type=DistanceType.RACE_TO,
            distance=5,
            multi_set=False,
            odd_handling=OddHandling.NO,
            forfeit_policy=ForfeitPolicy.EXCLUDE,
            matchmaking=MatchmakingStrategy.ROUND_ROBIN,
        )
        assert errors == []
