import typer

from cover.services.gui import serve_gui


def gui(
    port: int = typer.Option(8765, "--port", min=1024, max=65535, help="Local web server port"),
    no_browser: bool = typer.Option(False, "--no-browser", help="Do not open the browser automatically"),
) -> None:
    """Open the local Cover Tools control panel."""
    serve_gui(port=port, open_browser=not no_browser)
