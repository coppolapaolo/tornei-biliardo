# routes/player/account.py
"""Account deletion route for player profiles."""

from flask import render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user, logout_user

from models.identita.eliminazione_service import EliminazioneService
from utils import player_only

from . import player_bp

# ============ ACCOUNT DELETION ============


@player_bp.route("/delete_account", methods=["GET", "POST"])
@login_required
@player_only
def delete_account():
    """Cancellazione account utente (self-service).
    I dati personali spariscono, le partite giocate restano senza il nome."""
    if request.method == "GET":
        return render_template("player/delete_account.html")

    password = request.form.get("password", "")
    confirmation = request.form.get("confirmation", "").strip()

    # Verifica password
    if not current_user.check_password(password):
        flash("Password errata!", "danger")
        return render_template("player/delete_account.html")

    # Verifica conferma
    if confirmation != "ELIMINA IL MIO ACCOUNT":
        flash("Conferma non corretta!", "warning")
        return render_template("player/delete_account.html")

    try:
        EliminazioneService.anonimizza(current_user.id)
        logout_user()  # Disconnette l'utente dopo la cancellazione
        flash(
            "Account eliminato. I tuoi dati restano anonimizzati nei registri.",
            "success",
        )
        return redirect(url_for("main.index"))
    except Exception:
        flash("Errore durante l'eliminazione dell'account.", "danger")
        raise
