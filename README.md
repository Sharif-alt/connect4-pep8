# Connect 4 (Flask) - PEP 8 refactor

Two game modes on one web page: **Player vs Bot** and **Player vs Player**.

## Run
Windows: double-click `run.bat`.

Or in a terminal, inside this folder:

    python -m pip install -r requirements.txt
    python connect4.py

The browser opens http://127.0.0.1:5050 by itself. Keep the terminal
open while you play. (`python main.py` works too.)

## Files
    connect4.py            refactored game (Board class, bot, routes)
    connect4_original.py   original code (board + bot + main merged)
    main.py, run.bat       shortcuts to start the game
    templates/, static/    web page (unchanged)
    REFLECTION.md          written reflection
