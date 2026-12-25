import typer

from cover.commands.audio import analyze, prepare, validate
from cover.commands.doctor import doctor
from cover.commands.drums import drums, drums_check
from cover.commands.finish import finish
from cover.commands.gui import gui
from cover.commands.lyrics import lyrics
from cover.commands.new import new
from cover.commands.songs import reload, remove
from cover.commands.sounds import sounds
from cover.commands.uvr import uvr

app = typer.Typer(help="Cover production helper CLI")

app.command("analyze")(analyze)
app.command("doctor")(doctor)
app.command("drums")(drums)
app.command("drums-check")(drums_check)
app.command("new")(new)
app.command("finish")(finish)
app.command("gui")(gui)
app.command("lyrics")(lyrics)
app.command("prepare")(prepare)
app.command("reload")(reload)
app.command("remove")(remove)
app.command("sounds")(sounds)
app.command("uvr")(uvr)
app.command("validate")(validate)
