import typer

from cover.commands.new import new
from cover.commands.doctor import doctor
from cover.commands.finish import finish

app = typer.Typer(help="Cover production helper CLI")

app.command("new")(new)
app.command("doctor")(doctor)
app.command("finish")(finish)