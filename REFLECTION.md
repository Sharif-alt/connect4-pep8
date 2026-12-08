# Reflection - Aysun Seferli

I started with **6** flake8 issues and finished with **0**. The most common kind was **E501 (line too long)**.

My three most important changes were these. First, I replaced magic numbers and strings with named constants such as `ROWS`, `COLUMNS`, `WIN_LENGTH`, `WIN_SCORE` and `MODE_BOT`. Now a reader sees what a number means, and changing the board size needs one edit. Second, I removed repeated loops. `winner()` and `windows()` both walked the board in four directions, so I wrote one helper, `line_cells()`, that takes a direction as `(row_step, col_step)`. The win rule now lives in a single place. Third, I split the long `minimax` and `move` functions into small helpers like `search_moves()`, `is_better()`, `try_drop()` and `play_bot_turn()`. Each function has one job and a docstring, so I can read the code top to bottom.

The hardest PEP 8 rule was the 79-character limit, together with the 72-character limit for docstrings. Breaking lines inside brackets without making the code ugly takes practice, and sometimes the fix was a shorter name or an extra helper function.

If a classmate had to add "play again", the new structure would help. Game state is read and written in only two functions, `load_game()` and `save_game()`. Starting a new game is already one small route, `new_game()`, so "play again" is mostly a new button that calls it. No global variables would need hunting down.
