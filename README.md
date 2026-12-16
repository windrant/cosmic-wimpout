# Cosmic Wimpout

Dice game for 2-7 human or computer players, in Python with pygame.

    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt
    .venv/bin/python main.py Alice     # names of human players, optional

Keys: Space rolls, B banks, N continues, 1-9 pick from a list of choices,
M turns the sound on or off.

- `engine.py`: the rules, with no pygame dependency
- `ai.py`: the computer players (cautious, balanced or reckless)
- `main.py`: the screens and animation
- `art.py`: dice, background and sparks, all drawn in code
- `sound.py`: sound effects, also generated in code
- `test_engine.py`: run with `python3 -m unittest`

## License

Copyright (C) 2026 Cosmic Wimpout contributors

This program is free software: you can redistribute it and/or modify it under
the terms of the GNU General Public License, version 3, as published by the Free
Software Foundation. It comes with no warranty. See [LICENSE](LICENSE) for details.

This license covers the code in this repository. Cosmic Wimpout itself, its name
and its dice symbols belong to their owners. This is an unofficial fan project.
