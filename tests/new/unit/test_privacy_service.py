"""Unit tests for user privacy service.

Tests the PrivacyService class methods for managing user privacy settings
and hidden elements (matches, inscriptions, campionati).
"""

import pytest
import uuid

from models.exceptions import ValidationError
from models.player.visibility_service import PlayerVisibilityService
from models.user.privacy_models import (
    UserPrivacySetting,
    HiddenMatch,
    HiddenInscription,
    HiddenCampionato,
)
from models.user.privacy_service import PrivacyService
from models.user.visibilita import CAMPI, Visibilita
from models.base import utc_now


@pytest.fixture
def test_player(db_session):
    """Create a test player."""
    from models import User
    from models.user.role_enum import UserRole

    unique_id = str(uuid.uuid4())[:8]
    player = User(
        username=f"privacy_test_{unique_id}",
        email=f"privacy_{unique_id}@test.com",
        role=UserRole.PLAYER.value,
    )
    player.set_password("test123")
    db_session.add(player)
    db_session.commit()
    return player


@pytest.fixture
def test_gara(db_session):
    """Create a test gara."""
    from models import Gara
    from models.status_enum import GaraStatus

    unique_id = str(uuid.uuid4())[:8]
    gara = Gara(
        name=f"Test Gara {unique_id}",
        number=1,
        date=utc_now().date(),
        discipline="8_ball",
        distance=5,
        is_race_to=True,
        status=GaraStatus.INSCRIPTION.value,
    )
    db_session.add(gara)
    db_session.commit()
    return gara


@pytest.fixture
def test_campionato(db_session):
    """Create a test campionato."""
    from models import Campionato

    unique_id = str(uuid.uuid4())[:8]
    campionato = Campionato(
        name=f"Test Campionato {unique_id}",
    )
    db_session.add(campionato)
    db_session.commit()
    return campionato


@pytest.fixture
def test_match(db_session, test_player, test_gara):
    """Create a test match."""
    from models import Match

    # Create another player for the match
    from models import User
    from models.user.role_enum import UserRole

    unique_id = str(uuid.uuid4())[:8]
    player2 = User(
        username=f"opponent_{unique_id}",
        email=f"opponent_{unique_id}@test.com",
        role=UserRole.PLAYER.value,
    )
    player2.set_password("test123")
    db_session.add(player2)
    db_session.commit()

    match = Match(
        gara_id=test_gara.id,
        player1_id=test_player.id,
        player2_id=player2.id,
        round_number=1,
    )
    db_session.add(match)
    db_session.commit()
    return match


@pytest.fixture
def test_inscription(db_session, test_player, test_gara):
    """Create a test inscription."""
    from models import Inscription

    inscription = Inscription(
        user_id=test_player.id,
        gara_id=test_gara.id,
    )
    db_session.add(inscription)
    db_session.commit()
    return inscription


class TestLaScala:
    """L'ordine dei cerchi **è** la regola: qui sta scritto per esteso."""

    @pytest.mark.parametrize(
        "aperto_a, chi_guarda, vede",
        [
            (Visibilita.SOLO_IO, Visibilita.SOLO_IO, True),
            (Visibilita.SOLO_IO, Visibilita.REGISTRATI, False),
            (Visibilita.SOLO_IO, Visibilita.TUTTI, False),
            (Visibilita.REGISTRATI, Visibilita.SOLO_IO, True),
            (Visibilita.REGISTRATI, Visibilita.REGISTRATI, True),
            (Visibilita.REGISTRATI, Visibilita.TUTTI, False),
            (Visibilita.TUTTI, Visibilita.SOLO_IO, True),
            (Visibilita.TUTTI, Visibilita.REGISTRATI, True),
            (Visibilita.TUTTI, Visibilita.TUTTI, True),
        ],
    )
    def test_un_cerchio_comprende_quelli_piu_stretti(self, aperto_a, chi_guarda, vede):
        assert aperto_a.comprende(chi_guarda) is vede

    def test_i_contatti_non_si_aprono_a_chi_non_ha_un_account(self):
        for campo, regola in CAMPI.items():
            aperto_a_tutti = Visibilita.TUTTI in regola.livelli
            assert aperto_a_tutti is (campo not in ("email", "phone")), campo


class TestLivelli:
    def test_chi_non_ha_scelto_mostra_solo_l_elo(self, db_session, test_player):
        """GDPR: si condivide per scelta. L'Elo è l'eccezione dichiarata."""
        livelli = PrivacyService.livelli_di(test_player.id)

        aperti = {c for c, v in livelli.items() if v is not Visibilita.SOLO_IO}
        assert aperti == {"elo"}
        assert livelli["elo"] is Visibilita.REGISTRATI
        assert UserPrivacySetting.query.count() == 0, "leggere non scrive"

    def test_la_riga_nasce_con_gli_stessi_predefiniti(self, db_session, test_player):
        prima = PrivacyService.livelli_di(test_player.id)
        PrivacyService.aggiorna_livelli(test_player.id, {})
        assert UserPrivacySetting.query.count() == 1
        assert PrivacyService.livelli_di(test_player.id) == prima

    def test_si_cambiano_solo_i_campi_scelti(self, db_session, test_player):
        PrivacyService.aggiorna_livelli(
            test_player.id, {"statistics": Visibilita.TUTTI}
        )
        PrivacyService.aggiorna_livelli(
            test_player.id, {"phone": Visibilita.REGISTRATI}
        )
        livelli = PrivacyService.livelli_di(test_player.id)
        assert livelli["statistics"] is Visibilita.TUTTI
        assert livelli["phone"] is Visibilita.REGISTRATI
        assert livelli["email"] is Visibilita.SOLO_IO

    def test_oltre_il_massimo_non_cambia_niente(self, db_session, test_player):
        with pytest.raises(ValidationError):
            PrivacyService.aggiorna_livelli(
                test_player.id,
                {"statistics": Visibilita.TUTTI, "email": Visibilita.TUTTI},
            )
        livelli = PrivacyService.livelli_di(test_player.id)
        assert livelli["statistics"] is Visibilita.SOLO_IO
        assert livelli["email"] is Visibilita.SOLO_IO

    def test_la_persona_vede_sempre_il_suo(self, db_session, test_player):
        assert PrivacyService.can_view_field(test_player, test_player.id, "email")
        assert not PrivacyService.can_view_field(None, test_player.id, "email")

    def test_un_campo_che_non_esiste_non_passa_in_silenzio(
        self, db_session, test_player
    ):
        with pytest.raises(KeyError):
            PrivacyService.can_view_field(None, test_player.id, "boh")


class TestPrivacyServiceHideMatch:
    """Tests for hiding/showing individual matches."""

    def test_hide_match_success(self, db_session, test_player, test_match):
        """Should hide a match the user participated in."""
        result = PlayerVisibilityService.hide_match(test_player.id, test_match.id)

        # Returns HiddenMatch instance
        assert result is not None
        assert isinstance(result, HiddenMatch)
        hidden = HiddenMatch.query.filter_by(
            user_id=test_player.id, match_id=test_match.id
        ).first()
        assert hidden is not None

    def test_hide_match_already_hidden(self, db_session, test_player, test_match):
        """Should return existing HiddenMatch if already hidden (idempotent)."""
        existing = HiddenMatch(user_id=test_player.id, match_id=test_match.id)
        db_session.add(existing)
        db_session.commit()

        result = PlayerVisibilityService.hide_match(test_player.id, test_match.id)

        # Returns the existing record
        assert result is not None
        assert result.id == existing.id

    def test_hide_match_not_participant_raises_error(
        self, db_session, test_player, test_gara
    ):
        """Should raise ValueError if user is not a participant in the match."""
        from models import User, Match
        from models.user.role_enum import UserRole

        # Create two other players for a match that doesn't include test_player
        unique_id = str(uuid.uuid4())[:8]
        other1 = User(
            username=f"other1_{unique_id}",
            email=f"other1_{unique_id}@test.com",
            role=UserRole.PLAYER.value,
        )
        other2 = User(
            username=f"other2_{unique_id}",
            email=f"other2_{unique_id}@test.com",
            role=UserRole.PLAYER.value,
        )
        other1.set_password("test123")
        other2.set_password("test123")
        db_session.add_all([other1, other2])
        db_session.commit()

        other_match = Match(
            gara_id=test_gara.id,
            player1_id=other1.id,
            player2_id=other2.id,
            round_number=1,
        )
        db_session.add(other_match)
        db_session.commit()

        with pytest.raises(
            ValueError, match="Only match participants can hide a match"
        ):
            PlayerVisibilityService.hide_match(test_player.id, other_match.id)

    def test_show_match_success(self, db_session, test_player, test_match):
        """Should unhide a previously hidden match."""
        db_session.add(HiddenMatch(user_id=test_player.id, match_id=test_match.id))
        db_session.commit()

        result = PlayerVisibilityService.show_match(test_player.id, test_match.id)

        assert result is True
        hidden = HiddenMatch.query.filter_by(
            user_id=test_player.id, match_id=test_match.id
        ).first()
        assert hidden is None

    def test_show_match_not_hidden(self, db_session, test_player, test_match):
        """Should return False if not hidden (nothing to unhide)."""
        result = PlayerVisibilityService.show_match(test_player.id, test_match.id)

        # Returns False when nothing was deleted
        assert result is False


class TestPrivacyServiceHideInscription:
    """Tests for hiding/showing inscriptions."""

    def test_hide_inscription_success(self, db_session, test_player, test_inscription):
        """Should hide an inscription the user owns."""
        result = PlayerVisibilityService.hide_inscription(
            test_player.id, test_inscription.id
        )

        # Returns HiddenInscription instance
        assert result is not None
        assert isinstance(result, HiddenInscription)
        hidden = HiddenInscription.query.filter_by(
            user_id=test_player.id, inscription_id=test_inscription.id
        ).first()
        assert hidden is not None

    def test_hide_inscription_not_owner_raises_error(
        self, db_session, test_player, test_gara
    ):
        """Should raise ValueError if user doesn't own the inscription."""
        from models import User, Inscription
        from models.user.role_enum import UserRole

        unique_id = str(uuid.uuid4())[:8]
        other = User(
            username=f"other_{unique_id}",
            email=f"other_{unique_id}@test.com",
            role=UserRole.PLAYER.value,
        )
        other.set_password("test123")
        db_session.add(other)
        db_session.commit()

        other_inscription = Inscription(
            user_id=other.id,
            gara_id=test_gara.id,
        )
        db_session.add(other_inscription)
        db_session.commit()

        with pytest.raises(
            ValueError, match="Only the inscribed user can hide an inscription"
        ):
            PlayerVisibilityService.hide_inscription(
                test_player.id, other_inscription.id
            )

    def test_show_inscription_success(self, db_session, test_player, test_inscription):
        """Should unhide a previously hidden inscription."""
        db_session.add(
            HiddenInscription(
                user_id=test_player.id, inscription_id=test_inscription.id
            )
        )
        db_session.commit()

        result = PlayerVisibilityService.show_inscription(
            test_player.id, test_inscription.id
        )

        assert result is True
        hidden = HiddenInscription.query.filter_by(
            user_id=test_player.id, inscription_id=test_inscription.id
        ).first()
        assert hidden is None


class TestPrivacyServiceHideCampionato:
    """Tests for hiding/showing campionati."""

    def test_hide_campionato_success(
        self, db_session, test_player, test_campionato, test_gara, test_inscription
    ):
        """Should hide a campionato the user participates in."""
        # Link gara to campionato
        test_gara.campionato_id = test_campionato.id
        db_session.commit()

        result = PlayerVisibilityService.hide_campionato(
            test_player.id, test_campionato.id
        )

        # Returns HiddenCampionato instance
        assert result is not None
        assert isinstance(result, HiddenCampionato)
        hidden = HiddenCampionato.query.filter_by(
            user_id=test_player.id, campionato_id=test_campionato.id
        ).first()
        assert hidden is not None

    def test_show_campionato_success(
        self, db_session, test_player, test_campionato, test_gara, test_inscription
    ):
        """Should unhide a previously hidden campionato."""
        test_gara.campionato_id = test_campionato.id
        db_session.add(
            HiddenCampionato(user_id=test_player.id, campionato_id=test_campionato.id)
        )
        db_session.commit()

        result = PlayerVisibilityService.show_campionato(
            test_player.id, test_campionato.id
        )

        assert result is True
        hidden = HiddenCampionato.query.filter_by(
            user_id=test_player.id, campionato_id=test_campionato.id
        ).first()
        assert hidden is None


class TestPrivacyServiceHelpers:
    """Tests for helper methods."""

    def test_get_hidden_ids_returns_all_hidden_elements(
        self,
        db_session,
        test_player,
        test_match,
        test_inscription,
        test_campionato,
        test_gara,
    ):
        """Should return dict with all hidden IDs."""
        test_gara.campionato_id = test_campionato.id

        db_session.add(HiddenMatch(user_id=test_player.id, match_id=test_match.id))
        db_session.add(
            HiddenInscription(
                user_id=test_player.id, inscription_id=test_inscription.id
            )
        )
        db_session.add(
            HiddenCampionato(user_id=test_player.id, campionato_id=test_campionato.id)
        )
        db_session.commit()

        hidden = PlayerVisibilityService.get_hidden_ids(test_player.id)

        assert test_match.id in hidden["matches"]
        assert test_inscription.id in hidden["inscriptions"]
        assert test_campionato.id in hidden["campionati"]

    def test_is_match_hidden_returns_correct_status(
        self, db_session, test_player, test_match
    ):
        """Should correctly identify hidden vs visible matches."""
        db_session.add(HiddenMatch(user_id=test_player.id, match_id=test_match.id))
        db_session.commit()

        assert (
            PlayerVisibilityService.is_match_hidden(test_player.id, test_match.id)
            is True
        )
        assert PlayerVisibilityService.is_match_hidden(test_player.id, 99999) is False

    def test_is_inscription_hidden_returns_correct_status(
        self, db_session, test_player, test_inscription
    ):
        """Should correctly identify hidden vs visible inscriptions."""
        db_session.add(
            HiddenInscription(
                user_id=test_player.id, inscription_id=test_inscription.id
            )
        )
        db_session.commit()

        assert (
            PlayerVisibilityService.is_inscription_hidden(
                test_player.id, test_inscription.id
            )
            is True
        )
        assert (
            PlayerVisibilityService.is_inscription_hidden(test_player.id, 99999)
            is False
        )

    def test_is_campionato_hidden_returns_correct_status(
        self, db_session, test_player, test_campionato
    ):
        """Should correctly identify hidden vs visible campionati."""
        db_session.add(
            HiddenCampionato(user_id=test_player.id, campionato_id=test_campionato.id)
        )
        db_session.commit()

        assert (
            PlayerVisibilityService.is_campionato_hidden(
                test_player.id, test_campionato.id
            )
            is True
        )
        assert (
            PlayerVisibilityService.is_campionato_hidden(test_player.id, 99999) is False
        )
