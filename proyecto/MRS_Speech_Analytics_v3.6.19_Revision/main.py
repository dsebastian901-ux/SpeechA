"""
============================================================
MRS Speech Analytics Professional
Punto de entrada principal
============================================================
"""

from mrs_runtime import prepare_tk_environment, prepare_console
prepare_tk_environment()
prepare_console()

if __name__ == '__main__':
    from app.admin_entry import dispatch
    administrative_result = dispatch()
    if administrative_result is not None:
        raise SystemExit(administrative_result)

import customtkinter as ctk

from app.core.application import SpeechAnalyticsApplication
from app.services.settings_service import SettingsService


def main():
    """
    Inicia la aplicación.
    """

    # =========================================================
    # CARGAR CONFIGURACIÓN GUARDADA
    # =========================================================

    settings = SettingsService.load()

    appearance = settings.get(
        "appearance",
        "System",
    )

    ctk.set_appearance_mode(
        appearance
    )

    # =========================================================
    # INICIAR APLICACIÓN
    # =========================================================

    from app.ui.access_dialogs import authenticate_gui
    if not authenticate_gui():
        return
    app = SpeechAnalyticsApplication()

    app.run()


if __name__ == "__main__":
    main()
