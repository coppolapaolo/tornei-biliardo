"""I filtri dello storico stanno chiusi finché non servono (ADR-111)."""

import re

import pytest


def _aperti(client, query: str) -> bool:
    pagina = client.get(f"/player/history{query}").get_data(as_text=True)
    cassetto = re.search(r'<details class="c7-card c7-fold mb-4"([^>]*)>', pagina)
    assert cassetto, "manca il cassetto dei filtri"
    return "open" in cassetto.group(1)


@pytest.mark.integration
@pytest.mark.parametrize(
    "query, aperti",
    [("", False), ("?tab=gare", False), ("?date_from=2026-01-01", True)],
)
def test_i_filtri_si_aprono_solo_quando_restringono(
    logged_in_client, db_session, query, aperti
):
    assert _aperti(logged_in_client()[0], query) is aperti
