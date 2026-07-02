import typer

from cover.commands.doctor import doctor
from cover.commands.finish import finish
from cover.commands.new import new
from cover.commands.uvr import uvr

app = typer.Typer(help="Cover production helper CLI")

app.command("doctor")(doctor)
app.command("new")(new)
app.command("finish")(finish)
app.command("uvr")(uvr)