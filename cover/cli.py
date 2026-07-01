import typer

from cover.commands.new import new
from cover.commands.doctor import doctor

app = typer.Typer(help="Cover production helper CLI")

app.command("new")(new)
app.command("doctor")(doctor)