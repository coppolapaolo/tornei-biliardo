"""Unit tests for permission system."""

import pytest
import uuid

from models import User
from models.user.models import DirectorAssignment
from models.user.role_enum import UserRole
from models.user.permissions import PermissionChecker
from models.campionato.services import TournamentService
from models.competition.direzione import puo_gestire_gara
from models.competition.services import GaraService


@pytest.mark.unit
class TestPermissionChecker:
    """Test PermissionChecker functionality."""

    def test_admin_permissions(self, db_session):
        """Test admin has all permissions."""
        unique_id = str(uuid.uuid4())[:8]
        admin = User(
            username=f"admin_{unique_id}",
            email=f"admin_{unique_id}@test.com",
            role=UserRole.ADMIN.value,
        )
        admin.set_password("admin123")
        db_session.add(admin)
        db_session.commit()

        # Admin should be able to manage any campionato
        assert PermissionChecker.can_manage_campionato(admin, 1) is True
        assert PermissionChecker.can_manage_campionato(admin, 999) is True

        # Admin should be able to manage any competition
        assert puo_gestire_gara(admin, 1) is True
        assert puo_gestire_gara(admin, 999) is True

        assert PermissionChecker.can_create_campionato(admin) is True

    def test_director_permissions(self, db_session):
        """Test director permissions."""
        unique_id = str(uuid.uuid4())[:8]
        director = User(
            username=f"director_{unique_id}",
            email=f"director_{unique_id}@test.com",
            role=UserRole.DIRECTOR.value,
        )
        director.set_password("testpass123")
        db_session.add(director)
        db_session.commit()

        # Director should be able to create campionato
        assert PermissionChecker.can_create_campionato(director) is True

    def test_player_permissions(self, db_session):
        """Test player permissions."""
        unique_id = str(uuid.uuid4())[:8]
        player = User(
            username=f"player_{unique_id}",
            email=f"player_{unique_id}@test.com",
            role=UserRole.PLAYER.value,
        )
        player.set_password("testpass123")
        db_session.add(player)
        db_session.commit()

        # Player should not have management permissions
        assert PermissionChecker.can_create_campionato(player) is False

    def test_unauthenticated_user_permissions(self, db_session):
        """Test permissions for unauthenticated user."""
        # Test with None user
        assert PermissionChecker.can_manage_campionato(None, 1) is False
        assert puo_gestire_gara(None, 1) is False
        assert PermissionChecker.can_create_campionato(None) is False

    def test_campionato_management_permissions(self, db_session):
        """Test campionato management permissions."""
        # Create users
        unique_id = str(uuid.uuid4())[:8]
        admin = User(
            username=f"admin_{unique_id}",
            email=f"admin_{unique_id}@test.com",
            role=UserRole.ADMIN.value,
        )
        admin.set_password("testpass123")
        director1 = User(
            username=f"director1_{unique_id}",
            email=f"director1_{unique_id}@test.com",
            role=UserRole.DIRECTOR.value,
        )
        director1.set_password("testpass123")
        director2 = User(
            username=f"director2_{unique_id}",
            email=f"director2_{unique_id}@test.com",
            role=UserRole.DIRECTOR.value,
        )
        director2.set_password("testpass123")
        player = User(
            username=f"player_{unique_id}",
            email=f"player_{unique_id}@test.com",
            role=UserRole.PLAYER.value,
        )
        player.set_password("testpass123")
        db_session.add_all([admin, director1, director2, player])
        db_session.commit()

        # Create campionato using service
        tournament_service = TournamentService()
        campionato = tournament_service.create_campionato_with_director(
            name="Test Tournament",
            creator_user_id=director1.id,
            campionato_type="Amalfi",
        )

        # Admin should be able to manage any campionato
        assert PermissionChecker.can_manage_campionato(admin, campionato.id) is True

        # Director1 (creator) should be able to manage
        assert PermissionChecker.can_manage_campionato(director1, campionato.id) is True

        # Director2 (not assigned) should not be able to manage
        assert (
            PermissionChecker.can_manage_campionato(director2, campionato.id) is False
        )

        # Player should not be able to manage
        assert PermissionChecker.can_manage_campionato(player, campionato.id) is False

        # Add director2 as co-director
        tournament_service.add_director(campionato.id, director2.id, admin.id)

        # Now director2 should be able to manage
        assert PermissionChecker.can_manage_campionato(director2, campionato.id) is True

    def test_competition_management_permissions(self, db_session):
        """Test competition (gara) management permissions."""
        # Create users
        unique_id = str(uuid.uuid4())[:8]
        admin = User(
            username=f"admin_{unique_id}",
            email=f"admin_{unique_id}@test.com",
            role=UserRole.ADMIN.value,
        )
        admin.set_password("testpass123")
        director1 = User(
            username=f"director1_{unique_id}",
            email=f"director1_{unique_id}@test.com",
            role=UserRole.DIRECTOR.value,
        )
        director1.set_password("testpass123")
        director2 = User(
            username=f"director2_{unique_id}",
            email=f"director2_{unique_id}@test.com",
            role=UserRole.DIRECTOR.value,
        )
        director2.set_password("testpass123")
        player = User(
            username=f"player_{unique_id}",
            email=f"player_{unique_id}@test.com",
            role=UserRole.PLAYER.value,
        )
        player.set_password("testpass123")
        db_session.add_all([admin, director1, director2, player])
        db_session.commit()

        # Create standalone gara
        from datetime import date, timedelta

        gara = GaraService.create_gara(
            campionato_id=None,  # Standalone
            number=1,
            name="Test Competition",
            date=date.today() + timedelta(days=7),
            location="Test Location",
            description="Test description",
            rounds_count=3,
            min_participants=4,
            max_participants=16,
            entry_fee=15.0,
            discipline="palla 9",
            distance=7,
            is_race_to=True,
            director_id=director1.id,
        )

        # Admin should be able to manage any competition
        assert puo_gestire_gara(admin, gara.id) is True

        # Director1 (creator) should be able to manage
        assert puo_gestire_gara(director1, gara.id) is True

        # Director2 (not assigned) should not be able to manage
        assert puo_gestire_gara(director2, gara.id) is False

        # Player should not be able to manage
        assert puo_gestire_gara(player, gara.id) is False

        # Add director2 as co-director
        assignment = DirectorAssignment(
            user_id=director2.id,
            entity_type="gara",
            entity_id=gara.id,
            assigned_by_id=director1.id,
        )
        db_session.add(assignment)
        db_session.commit()

        # Now director2 should be able to manage
        assert puo_gestire_gara(director2, gara.id) is True

    def test_competition_in_campionato_permissions(self, db_session):
        """Test permissions for competitions within campionati."""
        # Create users
        unique_id = str(uuid.uuid4())[:8]
        admin = User(
            username=f"admin_{unique_id}",
            email=f"admin_{unique_id}@test.com",
            role=UserRole.ADMIN.value,
        )
        admin.set_password("testpass123")
        director1 = User(
            username=f"director1_{unique_id}",
            email=f"director1_{unique_id}@test.com",
            role=UserRole.DIRECTOR.value,
        )
        director1.set_password("testpass123")
        director2 = User(
            username=f"director2_{unique_id}",
            email=f"director2_{unique_id}@test.com",
            role=UserRole.DIRECTOR.value,
        )
        director2.set_password("testpass123")
        db_session.add_all([admin, director1, director2])
        db_session.commit()

        # Create campionato
        tournament_service = TournamentService()
        campionato = tournament_service.create_campionato_with_director(
            name="Test Tournament",
            creator_user_id=director1.id,
            campionato_type="Amalfi",
        )

        # Create gara within campionato
        from datetime import date, timedelta

        gara = GaraService.create_gara(
            campionato_id=campionato.id,
            number=1,
            name="Test Competition",
            date=date.today() + timedelta(days=7),
            location="Test Location",
            description="Test description",
            rounds_count=3,
            min_participants=4,
            max_participants=16,
            entry_fee=15.0,
            discipline="palla 9",
            distance=7,
            is_race_to=True,
        )

        # Admin should be able to manage
        assert puo_gestire_gara(admin, gara.id) is True

        # Director1 (campionato manager) should be able to manage
        assert puo_gestire_gara(director1, gara.id) is True

        # Director2 (not campionato manager) should not be able to manage
        assert puo_gestire_gara(director2, gara.id) is False
