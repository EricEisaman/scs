from scs import *

from extensions.local_storage import get as ls_get
from extensions.local_storage import set as ls_set

#MODEL - initialize state for 2 shapes stored in variables
def onAppStart(app):
    app.rectX = 1050/2
    app.rectY = 700/2
    app.rectW = 500
    app.rectH = 200
    app.rectFill = 'red'
    app.angle = 0
    
    app.circleX = 1050/2
    app.circleY = 700/2
    app.circleR = 100

    app.score = 0
    app.high_score = ls_get("mre_game_high_score", 0)
    app.last_score = ls_get("mre_game_last_score", 0)

#CONTROLLER - automatic updates
def onStep(app):
    app.angle += 1

#CONTROLLER - interactive updates
def onMousePress(app, mouseX, mouseY):
    app.circleX = mouseX
    app.circleY = mouseY
    app.rectFill = 'orange' if app.rectFill == 'red' else 'red'
    app.score += 1
    if(mouseY < 100):
        ls_set("mre_game_last_score", app.score)
        app.last_score = app.score
        if app.score > app.high_score:
            app.high_score = app.score
            ls_set("mre_game_high_score", app.score)

#VIEW - only drawing, no state changes
def redrawAll(app):
    drawRect(app.rectX, app.rectY, app.rectW, app.rectH,
             fill=app.rectFill, align='center', rotateAngle=app.angle)
    drawCircle(app.circleX, app.circleY, app.circleR, fill='blue')
    drawLabel("CLICK NEAR THE TOP TO END THE GAME!", 400, 20, size=16, bold=True)
    drawLabel(f"High: {app.high_score}", 40, 20, size=16, bold=True)
    drawLabel(f"Last: {app.last_score}", 40, 44, size=16)
    drawLabel(f"Current: {app.score}", 40, 68, size=16)

def main():
    runApp(1050,700)
main()
