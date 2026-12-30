# Training and tests

Run these inside this folder, with `python3 FILE`. Each file says at its top what it takes. The training needs `pip install numpy jax optax`.

1. `jobs.py`, `lim_jobs.py` and `pr_jobs.py` write jobs to `runs/worker`. `worker.py` in the main folder plays them. A job of the kind `data` gives lessons: every position of many duels, and who won.
2. `td.py` smooths the lessons: a position counts for what the network thought later in the same duel, not only for who won.
3. `net8.py` trains the network that is released now. `net.py` trains the older, smaller one, which `td.py` can still read.
4. `vs.py A B SECONDS` measures one AI against another, for example `python3 vs.py net:../engine/rspk/true.net:trust=8 stock 60`. A result such as 57 +-6 means that the true share is probably between 51 and 63%.

`five_test.py`, `deck_test.py`, `rank_run.py` and `rank_fit.py` measure single groups of decks. `human42.json` holds how people did with 42 decks in tournaments, and `lim.json` the numbers of the Limitless decks in `engine/all.txt`.

`ENGINE=FOLDER` in front of a command uses another engine folder.
